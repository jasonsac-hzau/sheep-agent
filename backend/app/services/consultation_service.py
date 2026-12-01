# -*- coding: utf-8 -*-
"""会话用例：建档、列表、详情、结束、报告、轨迹。"""
from __future__ import annotations

import json
import random
from datetime import datetime

from sqlalchemy.orm import Session

from ..core.enums import Role
from ..core.errors import NotFound
from ..core.guards import ensure_owner
from ..core.response import PageParam, page_of
from ..models import Consultation, User
from ..repositories import consultation_repo as repo
from ..serializers import loads, session_summary, turn_item


def _new_session_no(db: Session) -> str:
    for _ in range(10):
        no = f"S{datetime.now():%Y%m%d}{random.randint(1000, 9999)}"
        if not repo.by_no(db, no):
            return no
    return f"S{datetime.now():%Y%m%d%H%M%S}"


def get_owned(db: Session, user: User, session_id: int) -> Consultation:
    session = repo.by_id(db, session_id)
    if not session:
        raise NotFound("会话不存在")
    ensure_owner(user, session.user_id, "会话")
    return session


def create(db: Session, user: User, *, sheep_id: str, reporter_name: str,
           run_mode: str, slots: dict) -> dict:
    session = Consultation(
        session_no=_new_session_no(db), user_id=user.id,
        sheep_id=sheep_id or "", reporter_name=reporter_name or user.display_name,
        run_mode=run_mode, slots_json=json.dumps(slots or {}, ensure_ascii=False),
        state_json="{}",
    )
    repo.add(db, session)
    db.commit()
    return {"id": session.id, "session_no": session.session_no, "run_mode": session.run_mode,
            "slots": loads(session.slots_json, {}), "sheep_id": session.sheep_id}


def list_page(db: Session, user: User, param: PageParam, *,
              keyword: str = "", status: str = "") -> dict:
    owner_id = None if user.role in (Role.EXPERT, Role.ADMIN) else user.id
    rows, total = repo.page(db, user_id=owner_id, keyword=keyword, status=status,
                            offset=param.offset, limit=param.limit)
    return page_of([session_summary(c) for c in rows], total, param)


def detail(db: Session, user: User, session_id: int) -> dict:
    session = get_owned(db, user, session_id)
    return {"session": session_summary(session),
            "turns": [turn_item(t) for t in repo.turns(db, session.id)]}


def end(db: Session, user: User, session_id: int, reason: str = "") -> dict:
    session = get_owned(db, user, session_id)
    repo.mark_ended(db, session)
    db.commit()
    return {"ok": True, "reason": reason}


def report(db: Session, user: User, session_id: int) -> dict:
    session = get_owned(db, user, session_id)
    turn = repo.last_turn(db, session.id)
    if not turn:
        return {"ready": False, "text": "", "sections": {}, "disclaimer": ""}
    impression = loads(turn.impression_json, None) or {}
    return {
        "ready": session.stage >= 2,
        "text": turn.ai_text,
        "sections": loads(turn.sections_json, {}),
        "disclaimer": impression.get("disclaimer", ""),
    }


def trace(db: Session, user: User, session_id: int) -> dict:
    session = get_owned(db, user, session_id)
    turn = repo.last_turn(db, session.id)
    return {"steps": loads(turn.trace_json, []) if turn else []}
