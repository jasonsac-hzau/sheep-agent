# -*- coding: utf-8 -*-
"""诊断用例：一轮问诊的完整生命周期。

路由只负责 SSE 帧格式；这里的 begin/complete 才是业务。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from ..config import settings
from ..core.enums import ModelStatus
from ..diagnosis import pipeline
from ..llm.client import polish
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


async def complete(db: Session, execution: TurnExecution, text: str) -> dict[str, Any]:
    """LLM 润色（可选）→ 落轮次 → 返回 done 载荷。"""
    result = execution.result
    session = execution.session
    # 烈性病：话术必须逐字可控，禁止模型改写（实测会把"指向小反刍兽疫"弱化成"没有匹配"）
    polished = None if result.get("redflag") else await polish(
        result, known=set(get_kb().disease_groups))
    if polished:
        answer, sections = polished
        model_status, hint = ModelStatus.OK, ""
    elif result.get("redflag"):
        answer, sections = result["answer"], result["sections"]
        model_status, hint = ModelStatus.OK, ""
    else:
        answer, sections = result["answer"], result["sections"]
        model_status = ModelStatus.DEGRADED if settings.llm_enabled else ModelStatus.RULE
        hint = "模型超时或返回异常" if settings.llm_enabled else "未配置大模型"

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
        "model_status": model_status.value,
        "model_hint": hint,
        "redflag": result.get("redflag"),
        "stage": result["stage"],
    }


async def run_once(db: Session, user: User, session_id: int, text: str) -> dict[str, Any]:
    return await complete(db, begin(db, user, session_id, text), text)
