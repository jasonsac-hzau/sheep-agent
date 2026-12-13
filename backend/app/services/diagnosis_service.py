# -*- coding: utf-8 -*-
"""诊断用例：一轮问诊的完整生命周期。

两条路径共用同一套结果结构与持久化：
  - agent：模型调度工具（解析 → 整合 → 决策），失败自动回退；
  - rules：原状态机，作为兜底与 LLM_AGENT=off 的默认路径。
路由只负责 SSE 帧格式，这里只产出业务事件。
"""
from __future__ import annotations

import copy
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from ..agent.loop import agent_stream
from ..agent.tools import ToolContext
from ..config import settings
from ..core.enums import ModelStatus
from ..diagnosis import pipeline
from ..llm.client import polish, stream_polish
from ..models import Consultation, Turn, User
from ..repositories import consultation_repo as repo
from ..runtime import get_kb
from ..serializers import dumps, loads
from .consultation_service import get_owned


@dataclass
class TurnPlan:
    session: Consultation
    text: str
    slots: dict[str, Any]
    state: dict[str, Any]
    rule_result: dict[str, Any]
    use_agent: bool
    fallback_reason: str = ""


def prepare(db: Session, user: User, session_id: int, text: str) -> TurnPlan:
    """先跑一遍规则引擎（毫秒级）：既是红旗门禁，也是模型失败时的兜底结果。"""
    session = get_owned(db, user, session_id)
    slots = loads(session.slots_json, {}) or {}
    state = loads(session.state_json, {}) or pipeline.new_state()
    rule_result = pipeline.run_rules(get_kb(), text, slots, copy.deepcopy(state), session.run_mode)
    if session.status == "ended":
        session.status = "active"
    use_agent = bool(settings.llm_agent and settings.llm_enabled
                     and not rule_result.get("redflag"))
    return TurnPlan(session=session, text=text, slots=slots, state=state,
                    rule_result=rule_result, use_agent=use_agent)


def new_context(plan: TurnPlan) -> ToolContext:
    return ToolContext(kb=get_kb(), slots=plan.slots, state=plan.state, texts=[],
                       run_mode=plan.session.run_mode)


def fallback(plan: TurnPlan, reason: str) -> dict[str, Any]:
    """模型侧失败：沿用规则结果，并在 trace 里留痕，前端可见。"""
    plan.fallback_reason = reason[:120] or "模型调度未完成"
    result = plan.rule_result
    result["trace"].append({
        "step": len(result["trace"]) + 1, "action": "agent_fallback", "reason": "模型调度未完成",
        "summary": reason[:120], "source": "rule", "ts_ms": 0, "duration_ms": 0,
        "status": "error",
    })
    return result


def template_status(plan: TurnPlan, result: dict) -> tuple[ModelStatus, str] | None:
    """两种传输方式共用同一门禁；规划失败时本轮不再向故障供应商发润色请求。"""
    if result.get("redflag"):
        return ModelStatus.OK, ""
    if plan.fallback_reason:
        return ModelStatus.DEGRADED, plan.fallback_reason
    if not settings.llm_enabled:
        return ModelStatus.RULE, "未配置大模型"
    return None


def _sync(session: Consultation, result: dict[str, Any]) -> None:
    session.state_json = dumps(result["state"])
    session.turn_count = int(result["state"].get("turn") or session.turn_count)
    session.stage = int(result.get("stage") or 0)


def _persist(db: Session, session: Consultation, text: str, result: dict[str, Any],
             answer: str, sections: dict[str, str],
             status: ModelStatus, hint: str) -> dict[str, Any]:
    """落轮次并返回 done 载荷；流式与非流式共用。"""
    _sync(session, result)
    repo.add_turn(db, Turn(
        session_id=session.id, turn_no=session.turn_count, user_text=text, ai_text=answer,
        sections_json=dumps(sections), impression_json=dumps(result["impression"]),
        trace_json=dumps(result["trace"]),
    ))
    db.commit()
    return {
        "answer": answer,
        "impression": result["impression"],
        "sections": sections,
        "model_status": status.value,
        "model_hint": hint,
        "redflag": result.get("redflag"),
        "stage": result["stage"],
    }


def _record_llm_step(result: dict[str, Any], cost_ms: float, ok: bool, length: int) -> None:
    last_ts = result["trace"][-1]["ts_ms"] if result["trace"] else 0
    result["trace"].append({
        "step": len(result["trace"]) + 1, "action": "llm_polish",
        "reason": "把结构化结论转成养殖户能听懂的话",
        "summary": f"输出 {length} 字" if ok else "回退模板",
        "source": "llm", "ts_ms": last_ts, "duration_ms": cost_ms,
    })


async def stream_answer(db: Session, plan: TurnPlan,
                        result: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
    """answer_start 之后：先吐增量，最后吐 done。校验失败时 done 会整体覆盖。"""
    session = plan.session
    text = plan.text

    if template := template_status(plan, result):
        answer = result["answer"] or ""
        for i in range(0, len(answer), 24):
            yield {"type": "delta", "text": answer[i:i + 24]}
        status, hint = template
        yield {"type": "done", **_persist(db, session, text, result, answer,
                                          result["sections"], status, hint)}
        return

    sink: dict[str, Any] = {}
    started = time.perf_counter()
    async for kind, chunk in stream_polish(result, known=set(get_kb().disease_groups), sink=sink):
        yield {"type": "thinking" if kind == "thinking" else "delta", "text": chunk}
    cost = round((time.perf_counter() - started) * 1000)

    ok = bool(sink.get("answer"))
    answer = sink["answer"] if ok else result["answer"]
    sections = sink["sections"] if ok else result["sections"]
    _record_llm_step(result, cost, ok, len(answer))

    if ok:
        payload = _persist(db, session, text, result, answer, sections, ModelStatus.OK, "")
    else:
        payload = _persist(db, session, text, result, answer, sections,
                           ModelStatus.DEGRADED, "模型超时或输出未通过校验")
    yield {"type": "done", **payload}


async def answer_once(db: Session, plan: TurnPlan, result: dict[str, Any]) -> dict[str, Any]:
    """非流式：红旗与无模型直接落库，其余等模型完整返回。"""
    session, text = plan.session, plan.text
    if template := template_status(plan, result):
        status, hint = template
        return _persist(db, session, text, result, result["answer"], result["sections"],
                        status, hint)

    started = time.perf_counter()
    polished = await polish(result, known=set(get_kb().disease_groups))
    cost = round((time.perf_counter() - started) * 1000)
    if polished:
        answer, sections = polished
        _record_llm_step(result, cost, True, len(answer))
        return _persist(db, session, text, result, answer, sections, ModelStatus.OK, "")
    _record_llm_step(result, cost, False, len(result["answer"]))
    return _persist(db, session, text, result, result["answer"], result["sections"],
                    ModelStatus.DEGRADED, "模型超时或输出未通过校验")


async def drain_agent(plan: TurnPlan) -> dict[str, Any]:
    """跑完整个工具循环（丢弃事件用），失败回退规则。"""
    ctx = new_context(plan)
    async for _ in agent_stream(ctx, plan.text):
        pass
    if ctx.result:
        return ctx.result
    return fallback(plan, ctx.error or "模型未给出结论")


async def run_once(db: Session, user: User, session_id: int, text: str) -> dict[str, Any]:
    plan = prepare(db, user, session_id, text)
    result = await drain_agent(plan) if plan.use_agent else plan.rule_result
    return await answer_once(db, plan, result)
