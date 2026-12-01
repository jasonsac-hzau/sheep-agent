# -*- coding: utf-8 -*-
"""问诊路由：SSE 帧格式在这里，业务在 diagnosis_service。"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.guards import CurrentUser, DbSession
from ..schemas import PredictIn
from ..services import diagnosis_service

router = APIRouter(prefix="/v1/predict", tags=["predict"])


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _trace_events(trace: list[dict]) -> AsyncIterator[str]:
    yield _sse({"type": "thinking_start"})
    yield _sse({"type": "thinking", "text": "读取图谱索引…"})
    for step in trace:
        yield _sse({"type": "step_start", "step": step["step"], "action": step["action"],
                    "reason": step["reason"], "source": step.get("source", "")})
        yield _sse({"type": "tool_call", "tool": step["action"]})
        yield _sse({"type": "tool_result", "tool": step["action"],
                    "summary": step.get("summary", "")})
        await asyncio.sleep(0)
    yield _sse({"type": "thinking", "text": "生成结论…"})
    yield _sse({"type": "thinking_end"})


async def _answer_events(answer: str) -> AsyncIterator[str]:
    yield _sse({"type": "answer_start"})
    for i in range(0, len(answer), 14):
        yield _sse({"type": "answer_delta", "text": answer[i:i + 14]})
        await asyncio.sleep(0.012)
    yield _sse({"type": "answer_end"})


@router.post("/")
async def predict(body: PredictIn, user: CurrentUser, db: DbSession):
    return await diagnosis_service.run_once(db, user, body.session_id, body.text)


@router.post("/stream")
async def predict_stream(body: PredictIn, user: CurrentUser, db: DbSession):
    execution = diagnosis_service.begin(db, user, body.session_id, body.text)

    async def gen() -> AsyncIterator[str]:
        async for chunk in _trace_events(execution.result["trace"]):
            yield chunk
        redflag = execution.result.get("redflag")
        if redflag:
            yield _sse({"type": "notice",
                        "text": f"⚠️ 命中烈性病风险：{redflag['disease']}，已切换应急处置流程"})
        payload = await diagnosis_service.complete(db, execution, body.text)
        async for chunk in _answer_events(payload["answer"]):
            yield chunk
        yield _sse({"type": "done", **payload})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.get("/history/{session_id}")
def history(session_id: int, user: CurrentUser, db: DbSession):
    from ..services import consultation_service
    data = consultation_service.detail(db, user, session_id)
    return {"items": [{"turn_no": t["turn_no"], "user_text": t["user_text"],
                       "ai_text": t["ai_text"]} for t in data["turns"]]}
