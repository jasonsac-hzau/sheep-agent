# -*- coding: utf-8 -*-
"""会话与轮次的数据访问。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Consultation, Turn


def by_id(db: Session, session_id: int) -> Consultation | None:
    return db.get(Consultation, session_id)


def by_no(db: Session, session_no: str) -> Consultation | None:
    return db.scalar(select(Consultation).where(Consultation.session_no == session_no))


def add(db: Session, session: Consultation) -> Consultation:
    db.add(session)
    db.flush()
    return session


def page(db: Session, *, user_id: int | None, keyword: str, status: str,
         offset: int, limit: int) -> tuple[list[Consultation], int]:
    stmt = select(Consultation)
    if user_id is not None:
        stmt = stmt.where(Consultation.user_id == user_id)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(Consultation.sheep_id.like(like),
                              Consultation.session_no.like(like)))
    if status:
        stmt = stmt.where(Consultation.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Consultation.id.desc())
                      .offset(offset).limit(limit)).all()
    return list(rows), int(total)


def turns(db: Session, session_id: int) -> list[Turn]:
    return list(db.scalars(select(Turn).where(Turn.session_id == session_id)
                           .order_by(Turn.turn_no)).all())


def last_turn(db: Session, session_id: int) -> Turn | None:
    return db.scalar(select(Turn).where(Turn.session_id == session_id)
                     .order_by(Turn.turn_no.desc()).limit(1))


def add_turn(db: Session, turn: Turn) -> Turn:
    db.add(turn)
    db.flush()
    return turn


def mark_ended(db: Session, session: Consultation) -> None:
    session.status = "ended"
    session.ended_at = datetime.now(UTC).replace(tzinfo=None)
