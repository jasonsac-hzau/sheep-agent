# -*- coding: utf-8 -*-
"""病历、处置、处方、反馈的数据访问。"""
from __future__ import annotations

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ..models import Feedback, Prescription, Record, Treatment


# ---------------- 病历 ----------------
def record_by_id(db: Session, record_id: int) -> Record | None:
    return db.get(Record, record_id)


def record_add(db: Session, record: Record) -> Record:
    db.add(record)
    db.flush()
    return record


def record_search(db: Session, *, keyword: str, limit: int) -> list[Record]:
    stmt = select(Record)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(Record.sheep_id.like(like), Record.diagnosis_no.like(like),
                              Record.ai_summary_diagnosis.like(like),
                              Record.user_symptoms_text.like(like)))
    return list(db.scalars(stmt.order_by(Record.id.desc()).limit(limit)).all())


def treatment_counts(db: Session, record_ids: list[int]) -> set[int]:
    if not record_ids:
        return set()
    rows = db.scalars(select(Treatment.record_id)
                      .where(Treatment.record_id.in_(record_ids))).all()
    return set(rows)


def ratings(db: Session) -> dict[int, float | None]:
    return {f.record_id: f.rating for f in db.scalars(select(Feedback)).all()}


# ---------------- 处置 ----------------
def treatment_by_id(db: Session, tid: int) -> Treatment | None:
    return db.get(Treatment, tid)


def treatments_of(db: Session, record_id: int) -> list[Treatment]:
    return list(db.scalars(select(Treatment).where(Treatment.record_id == record_id)).all())


def treatment_add(db: Session, t: Treatment) -> Treatment:
    db.add(t)
    db.flush()
    return t


def treatment_delete(db: Session, treatment: Treatment) -> None:
    db.delete(treatment)


def treatments_rejected(db: Session) -> list[Treatment]:
    return list(db.scalars(select(Treatment)
                           .where(Treatment.audit_status == "rejected")).all())


# ---------------- 处方 ----------------
def prescription_by_id(db: Session, pid: int) -> Prescription | None:
    return db.get(Prescription, pid)


def prescription_list(db: Session, keyword: str) -> list[Prescription]:
    stmt = select(Prescription)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(Prescription.name.like(like), Prescription.content.like(like),
                              Prescription.category_big.like(like)))
    return list(db.scalars(stmt.order_by(Prescription.id.desc())).all())


def prescription_names(db: Session) -> dict[int, str]:
    return {p.id: p.name for p in db.scalars(select(Prescription)).all()}


def prescription_delete(db: Session, p: Prescription) -> None:
    db.delete(p)


def prescription_add(db: Session, p: Prescription) -> Prescription:
    db.add(p)
    db.flush()
    return p


# ---------------- 反馈 ----------------
def feedback_add(db: Session, f: Feedback) -> Feedback:
    db.add(f)
    db.flush()
    return f


def feedback_of(db: Session, record_id: int) -> Feedback | None:
    return db.scalar(select(Feedback).where(Feedback.record_id == record_id)
                     .order_by(Feedback.id.desc()).limit(1))


# ---------------- 统计 ----------------
def counters(db: Session) -> dict[str, int]:
    total = db.scalar(select(func.count()).select_from(Record)) or 0
    return {"records": int(total)}


# ---------------- 轨迹统计 ----------------
def trace_counters(db: Session) -> dict:
    from ..models import Consultation, Turn

    sessions = db.scalar(select(func.count(Consultation.id))) or 0
    turns = db.scalar(select(func.count(Turn.id))) or 0
    stages = {s: db.scalar(select(func.count(Consultation.id))
                           .where(Consultation.stage == s)) or 0 for s in (0, 1, 2)}
    top = db.execute(
        select(Record.ai_summary_diagnosis, func.count(Record.id).label("n"))
        .where(Record.ai_summary_diagnosis != "")
        .group_by(Record.ai_summary_diagnosis)
        .order_by(func.count(Record.id).desc()).limit(10)
    ).all()
    impressions = db.scalars(select(Turn.impression_json)).all()
    import json
    redflags = 0
    for raw in impressions:
        try:
            if (json.loads(raw or "{}") or {}).get("redflag"):
                redflags += 1
        except Exception:
            continue
    return {"sessions": sessions, "turns": turns, "stages": stages,
            "redflags": redflags, "top": [(d, n) for d, n in top]}


# ---------------- 幂等 ----------------
def record_by_idempotency(db: Session, user_id: int, key: str) -> Record | None:
    return db.scalar(select(Record).where(Record.created_by == user_id,
                                          Record.idempotency_key == key))


# ---------------- 测试数据清理 ----------------
def clear_business_data(db: Session) -> tuple[dict[str, int], list[str]]:
    """清空业务数据（保留用户、处方库、图谱）。返回删除计数与待删附件路径。"""
    import json

    from ..models import Consultation, Feedback, Record, Treatment, Turn

    media_paths: list[str] = []
    for r in db.scalars(select(Record)).all():
        try:
            for m in json.loads(r.media_json or "[]"):
                if m.get("filePath"):
                    media_paths.append(m["filePath"])
        except Exception:
            continue

    counts: dict[str, int] = {}
    for model in (Feedback, Treatment, Turn, Record, Consultation):
        result = db.execute(delete(model))
        counts[model.__tablename__] = int(result.rowcount or 0)
    db.commit()
    return counts, media_paths
