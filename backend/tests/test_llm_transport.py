"""离线模型链路回归：真实路由与持久化、虚构数据、内存 SQLite、MockTransport。"""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import loop  # noqa: E402
from app.api import predict  # noqa: E402
from app.core.guards import current_user  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.llm import client  # noqa: E402
from app.llm.protocol import next_data  # noqa: E402
from app.llm.stream_json import AnswerExtractor  # noqa: E402
from app.models import Consultation, Turn, User  # noqa: E402
from app.services import diagnosis_service as service  # noqa: E402

VALUE = json.dumps({"answer": "测试🐑", "sections": {}})
DONE = "data: [DONE]\r\n\r\n"


def rule(*_args):
    return {"answer": "模板", "sections": {}, "impression": {}, "state": {"turn": 1},
            "trace": [], "stage": 0}


def frame(content="", *, reason=None, thinking=""):
    delta = {"content": content, "reasoning_content": thinking}
    data = {"choices": [{"delta": delta, "finish_reason": reason}]}
    return f"data: {json.dumps(data)}\r\n\r\n"


def plan(*tools):
    calls = [{"id": str(i), "type": "function", "function": {
        "name": tool, "arguments": '{"stage":0}' if tool == "submit_turn" else "{}",
    }} for i, tool in enumerate(tools)]
    return httpx.Response(200, json={"choices": [{"message": {"tool_calls": calls},
                                                 "finish_reason": "tool_calls"}]})


class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = self.enterContext(Session(engine, expire_on_commit=False))
        user = User(id=1, username="test", role="user", password_hash="")
        self.db.add_all([user, Consultation(id=1, session_no="S1", user_id=1)])
        self.db.commit()
        app = FastAPI()
        app.include_router(predict.router)
        app.dependency_overrides[current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: self.db
        self.api = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        ))
        self.settings = SimpleNamespace(
            llm_enabled=True, llm_agent=True, llm_base_url="https://offline.invalid",
            llm_model="fake", llm_timeout=1, llm_max_tokens=128, llm_agent_max_steps=4,
            llm_api_key="", llm_trace_reasoning="off",
            llm_agent_model="", llm_agent_reasoning_effort="", llm_agent_max_tokens=None,
        )
        for module in (client, loop, service):
            self.enterContext(patch.object(module, "settings", self.settings))
        self.enterContext(patch.object(service.pipeline, "run_rules", side_effect=rule))
        kb = SimpleNamespace(nodes={}, disease_groups={})
        self.enterContext(patch.object(service, "get_kb", return_value=kb))
        self.enterContext(patch.object(loop, "_assemble", side_effect=rule))

        self.calls = []
        self.request_bodies = []
        self.queue = []
        real_client = httpx.AsyncClient

        def provider(request):
            body = json.loads(request.content)
            self.request_bodies.append(body)
            self.calls.append("plan" if "tools" in body else "polish")
            return self.queue.pop(0) if self.queue else httpx.Response(401, text="private-body")

        def factory(**options):
            return real_client(transport=httpx.MockTransport(provider), **options)

        self.clients = self.enterContext(patch.object(httpx, "AsyncClient", side_effect=factory))

    async def test_reasoning_profile_is_planner_only_and_does_not_expose_trace(self):
        self.settings.llm_agent_model = 'deepseek-v4-pro'
        self.settings.llm_agent_reasoning_effort = 'high'
        self.settings.llm_agent_max_tokens = 4096
        self.settings.llm_trace_reasoning = 'full'
        mock_trace = 'MOCK-PRIVATE-REASONING'
        first = plan('get_state').json()
        first['choices'][0]['message']['reasoning_content'] = mock_trace
        self.queue = [httpx.Response(200, json=first), plan('submit_turn'), httpx.Response(401)]
        response = await self.api.post('/v1/predict/stream', json={'session_id': 1, 'text': 'fixture'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.calls, ['plan', 'plan', 'polish'])
        self.assertEqual(self.request_bodies[0]['model'], 'deepseek-v4-pro')
        self.assertEqual(self.request_bodies[0]['thinking'], {'type': 'enabled'})
        self.assertEqual(self.request_bodies[0]['reasoning_effort'], 'high')
        self.assertEqual(self.request_bodies[0]['max_tokens'], 4096)
        self.assertNotIn('temperature', self.request_bodies[0])
        previous = self.request_bodies[1]['messages'][-2]
        self.assertEqual(previous['role'], 'assistant')
        self.assertEqual(previous['reasoning_content'], mock_trace)
        self.assertEqual(self.request_bodies[2]['model'], 'fake')
        self.assertNotIn('thinking', self.request_bodies[2])
        self.assertNotIn(mock_trace, response.text)
        self.assertNotIn(mock_trace, json.dumps(self.request_bodies[2]))

    async def run_turn(self, stream=True):
        path = "/v1/predict/stream" if stream else "/v1/predict/"
        response = await self.api.post(path, json={"session_id": 1, "text": "input"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private-body", response.text)
        if not stream:
            return response.json()
        self.events = [json.loads(line[5:]) for line in response.text.splitlines()
                       if line.startswith("data:")]
        types = [e["type"] for e in self.events]
        self.assertEqual(types.count("done"), 1)
        self.assertEqual(types[-1], "done")
        self.assertLess(types.index("answer_start"), types.index("answer_end"))
        return self.events[-1]

    async def test_planner_failure_calls_provider_once_per_turn(self):
        for stream in (True, False):
            self.calls.clear()
            result = await self.run_turn(stream)
            self.assertEqual(self.calls, ["plan"])
            self.assertEqual((result["answer"], result["model_status"]), ("模板", "degraded"))
        rows = self.db.scalars(select(Turn)).all()
        self.assertEqual([(r.user_text, r.ai_text) for r in rows], [("input", "模板")] * 2)
        self.assertTrue(all("private-body" not in r.trace_json for r in rows))

    async def test_planner_pool_and_submit_boundary(self):
        self.queue = [plan("get_state"), plan("submit_turn", "get_state"),
                      httpx.Response(200, text=frame(VALUE) + DONE)]
        result = await self.run_turn()
        self.assertEqual(self.calls, ["plan", "plan", "polish"])
        self.assertEqual(self.clients.call_count, 2)  # 一份规划客户端，一份润色客户端
        tools = [e["tool"] for e in self.events if e["type"] == "tool_call"]
        self.assertEqual(tools, ["get_state", "submit_turn", "llm_polish"])
        self.assertEqual(result["answer"], "测试🐑")

    async def test_malformed_or_truncated_plan_falls_back(self):
        for body in ([], {"choices": []}, {"choices": [{"finish_reason": "length"}]},
                     {"choices": [{"message": {"tool_calls": [None]}}]}):
            self.queue = [httpx.Response(200, json=body)]
            self.calls.clear()
            self.assertEqual((await self.run_turn())["model_status"], "degraded")
            self.assertEqual(self.calls, ["plan"])

    async def test_permanent_polish_errors_are_not_retried(self):
        self.settings.llm_agent = False
        for status in (400, 401, 403, 429):
            self.calls.clear()
            self.queue = [httpx.Response(status, text="private-body")]
            with self.assertLogs("llm", level="WARNING") as logs:
                result = await self.run_turn()
            self.assertNotIn("private-body", str(logs.output))
            self.assertEqual(self.calls, ["polish"])
            self.assertEqual(result["model_status"], "degraded")

    async def test_transient_failure_retries_before_first_token_only(self):
        self.settings.llm_agent = False
        self.queue = [httpx.Response(503), httpx.Response(200, text=frame(VALUE, reason="stop"))]
        with self.assertLogs("llm", level="WARNING"):
            result = await self.run_turn()
        self.assertEqual(self.calls, ["polish", "polish"])
        self.assertEqual(self.clients.call_count, 1)
        self.assertEqual(result["answer"], "测试🐑")
        self.assertEqual(self.db.scalar(select(Turn.user_text)), "input")

    async def test_premature_eof_never_commits_partial_output(self):
        self.settings.llm_agent = False
        self.queue = [httpx.Response(200, text=frame(VALUE))]
        with self.assertLogs("llm", level="WARNING"):
            result = await self.run_turn()
        self.assertEqual(self.calls, ["polish"])
        self.assertEqual(result["model_status"], "degraded")
        self.assertEqual(self.db.scalar(select(Turn.ai_text)), "模板")

    async def test_truncated_filtered_and_malformed_results(self):
        self.settings.llm_agent = False
        for data in ("data: invalid\n\n", frame(VALUE, reason="length"),
                     frame(VALUE, reason="content_filter"), frame('{"answer": [1]}')):
            self.queue = [httpx.Response(200, text=data + DONE)]
            self.calls.clear()
            self.assertEqual((await self.run_turn())["model_status"], "degraded")
            self.assertEqual(self.calls, ["polish"])

    def test_compact_prompt_keeps_all_fields_and_spaces_inside_text(self):
        draft = rule()
        draft["answer"] = "keep both spaces  intact"
        draft["hits"] = [f"example {i}" for i in range(20)]
        expected = client._payload(draft)
        original = json.dumps(expected, ensure_ascii=False)
        compact = client._request_body(draft)["messages"][1]["content"]
        self.assertEqual(json.loads(compact), expected)
        self.assertLess(len(compact.encode()), len(original.encode()))

    async def test_trace_off_and_chunked_unicode(self):
        self.settings.llm_agent = False
        data = ": keepalive\r\n\r\n" + frame(thinking="hidden") + "".join(map(frame, VALUE))
        self.queue = [httpx.Response(200, text=data + DONE)]
        result = await self.run_turn()
        self.assertNotIn("thinking_delta", [e["type"] for e in self.events])
        text = "".join(e["text"] for e in self.events if e["type"] == "answer_delta")
        self.assertEqual(text, "测试🐑")
        self.assertEqual(result["answer"], text)

    async def test_missing_model_skips_provider(self):
        self.settings.llm_enabled = False
        self.assertEqual((await self.run_turn())["model_status"], "rule")
        self.assertEqual(self.calls, [])

    async def test_comment_heartbeat_has_idle_deadline(self):
        async def lines():
            yield ": heartbeat"
            await asyncio.Event().wait()

        with self.assertRaises(TimeoutError):
            await next_data(lines(), 0.01)

    def test_extractor_releases_buffer_and_handles_all_splits(self):
        for i in range(len(VALUE) + 1):
            ext = AnswerExtractor()
            self.assertEqual(ext.feed(VALUE[:i]) + ext.feed(VALUE[i:]), "测试🐑")
            self.assertTrue(ext.done)
            self.assertEqual(ext.feed("x" * 100_000), "")
            self.assertEqual(ext._buf, "")


if __name__ == "__main__":
    unittest.main()
