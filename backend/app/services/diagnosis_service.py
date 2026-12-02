# -*- coding: utf-8 -*-
"""诊断用例：一轮问诊的完整生命周期。

路由只负责 SSE 帧格式；这里的 begin / complete / stream_complete 才是业务。
"""
from __future__ import annotations

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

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
class TurnExecution:
    session: Consultation
    result: dict[str, Any]


def begin(db: Session, user: User, session_id: int, text: str) -> TurnExecution:
    """同步跑完图谱（毫秒级），把结果留在内存里等 SSE 逐条推。"""
    session = get_owned(db, user, session_id)
    slots = loads(session.slots_json, {}) or {}
    state = loads(session.state_json, {}) or pipeline.new_state()
    result = pipeline.run(get_kb(), text, slots, state, session.run_mode)
    session.state_json = dumps(result["state"])
    session.turn_count = int(result["state"].get("turn") or session.turn_count)
    session.stage = int(result["stage"])
    if session.status == "ended":
        session.status = "active"
    return TurnExecution(session=session, result=result)


def _persist(db: Session, session: Consultation, text: str, result: dict[str, Any],
             answer: str, sections: dict[str, str],
             status: ModelStatus, hint: str) -> dict[str, Any]:
    """落轮次并返回 done 载荷；流式与非流式共用。"""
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


async def complete(db: Session, execution: TurnExecution, text: str) -> dict[str, Any]:
    """非流式入口：等模型返回完整结果再落库。"""
    result = execution.result
    session = execution.session
    # 烈性病：话术必须逐字可控，禁止模型改写（实测会把"指向小反刍兽疫"弱化成"没有匹配"）
    polished = None if result.get("redflag") else await polish(
        result, known=set(get_kb().disease_groups))
    if polished:
        answer, sections = polished
        status, hint = ModelStatus.OK, ""
    elif result.get("redflag"):
        answer, sections = result["answer"], result["sections"]
        status, hint = ModelStatus.OK, ""
    else:
        answer, sections = result["answer"], result["sections"]
        status = ModelStatus.DEGRADED if settings.llm_enabled else ModelStatus.RULE
        hint = "模型超时或返回异常" if settings.llm_enabled else "未配置大模型"
    return _persist(db, session, text, result, answer, sections, status, hint)


async def stream_complete(db: Session, execution: TurnExecution,
                          text: str) -> AsyncIterator[dict[str, Any]]:
    """流式入口：先吐 answer 增量，最后吐 done 载荷。

    校验失败时已吐出的文本无法撤回，done 里的 answer 会被前端整体覆盖成模板。
    """
    result = execution.result
    session = execution.session

    # 红旗与未配置模型：模板话术直接分片，不走网络
    if result.get("redflag") or not settings.llm_enabled:
        answer = result["answer"] or ""
        for i in range(0, len(answer), 24):
            yield {"type": "delta", "text": answer[i:i + 24]}
        if result.get("redflag"):
            status, hint = ModelStatus.OK, ""
        else:
            status, hint = ModelStatus.RULE, "未配置大模型"
        yield {"type": "done", **_persist(db, session, text, result, answer,
                                          result["sections"], status, hint)}
        return

    sink: dict[str, Any] = {}
    started = time.perf_counter()
    async for kind, chunk in stream_polish(result, known=set(get_kb().disease_groups), sink=sink):
        yield {"type": "thinking" if kind == "thinking" else "delta", "text": chunk}
    cost = round((time.perf_counter() - started) * 1000)

    answer_ok = bool(sink.get("answer"))
    answer = sink["answer"] if answer_ok else result["answer"]
    sections = sink["sections"] if answer_ok else result["sections"]
    # 把模型调用也写进 trace，刷新后仍能看到这段耗时
    last_ts = result["trace"][-1]["ts_ms"] if result["trace"] else 0
    result["trace"].append({
        "step": len(result["trace"]) + 1, "action": "llm_polish",
        "reason": "把结构化结论转成养殖户能听懂的话",
        "summary": f"输出 {len(answer)} 字" if answer_ok else "回退模板",
        "source": "llm", "ts_ms": last_ts, "duration_ms": cost,
    })

    if answer_ok:
        payload = _persist(db, session, text, result, answer, sections, ModelStatus.OK, "")
    else:
        payload = _persist(db, session, text, result, answer, sections,
                           ModelStatus.DEGRADED, "模型超时或输出未通过校验")
    yield {"type": "done", **payload}


async def run_once(db: Session, user: User, session_id: int, text: str) -> dict[str, Any]:
    return await complete(db, begin(db, user, session_id, text), text)
