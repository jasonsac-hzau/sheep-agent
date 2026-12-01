# -*- coding: utf-8 -*-
"""专家台用例：处置审核、AI 追问、反馈、轨迹统计。"""
from __future__ import annotations

import httpx
from sqlalchemy.orm import Session

from ..config import settings
from ..core.enums import AuditStatus
from ..core.errors import NotFound
from ..models import Feedback, Treatment, User
from ..repositories import catalog_repo as repo
from ..runtime import get_kb


def _treatment_or_404(db: Session, tid: int) -> Treatment:
    t = repo.treatment_by_id(db, tid)
    if not t:
        raise NotFound("处置记录不存在")
    return t


def create_treatment(db: Session, user: User, *, record_id: int, plan_content: str,
                     prescription_id: int | None) -> dict:
    record = repo.record_by_id(db, record_id)
    if not record:
        raise NotFound("病历不存在")

    content, source = plan_content or "", "manual"
    if prescription_id:
        prescription = repo.prescription_by_id(db, prescription_id)
        if prescription:
            content = content or prescription.content
            source = "prescription"
    if not content:
        content = record.ai_summary_treatment or ""
    treatment = Treatment(record_id=record.id, plan_content=content,
                          prescription_id=prescription_id, created_by=user.id)
    repo.treatment_add(db, treatment)
    db.commit()
    return {"id": treatment.id, "record_id": treatment.record_id,
            "audit_status": treatment.audit_status, "status": treatment.status,
            "prefilled": bool(content),
            "content_source": source if content else "empty",
            "plan_content": treatment.plan_content}


def update_treatment(db: Session, user: User, *, tid: int, fields: dict) -> dict:
    treatment = _treatment_or_404(db, tid)
    for key in ("plan_content", "prescription_id", "treatment_status", "next_treatment_date"):
        if key in fields:            # 显式传 null 表示清空，不能当成"未提供"
            setattr(treatment, key, fields[key])
    db.commit()
    return {"ok": True, "id": treatment.id}


def audit(db: Session, user: User, tid: int, approved: bool) -> dict:
    treatment = _treatment_or_404(db, tid)
    status = AuditStatus.APPROVED if approved else AuditStatus.REJECTED
    treatment.audit_status = status
    treatment.status = status
    db.commit()
    return {"ok": True, "audit_status": status.value}


def delete_treatment(db: Session, user: User, tid: int) -> dict:
    treatment = _treatment_or_404(db, tid)
    repo.treatment_delete(db, treatment)
    db.commit()
    return {"ok": True}


def batch_delete_rejected(db: Session, user: User) -> dict:
    rows = repo.treatments_rejected(db)
    for t in rows:
        repo.treatment_delete(db, t)
    db.commit()
    return {"deleted": len(rows)}


def feedback_of(db: Session, record_id: int) -> dict | None:
    f = repo.feedback_of(db, record_id)
    if not f:
        return None
    return {"rating": f.rating, "comment": f.comment, "accurate": f.accurate}


def submit_feedback(db: Session, user: User, *, record_id: int, rating: float | None,
                    accurate: int | None, comment: str) -> dict:
    repo.feedback_add(db, Feedback(record_id=record_id, rating=rating,
                                   accurate=accurate, comment=comment, created_by=user.id))
    db.commit()
    return {"ok": True}


def _graph_context(disease: str) -> str:
    kb = get_kb()
    for (group, name), items in kb.background.items():
        if name == disease:
            top = sorted(items, key=lambda x: -x[1])[:6]
            if top:
                return f"{group}：背景/病理 " + "、".join(n for n, _ in top)
            break
    return ""


async def chat(db: Session, user: User, *, record_id: int, message: str,
               history: list | None = None) -> dict:
    record = repo.record_by_id(db, record_id) if record_id else None
    context = ""
    if record:
        context = (f"病历 {record.diagnosis_no}｜羊号 {record.sheep_id}\n"
                   f"症状：{record.user_symptoms_text}\n"
                   f"AI 结论：{record.ai_summary_diagnosis}\n"
                   f"处置：{record.ai_summary_treatment}\n"
                   f"{_graph_context(record.ai_summary_diagnosis)}")
    if settings.llm_enabled and message:
        reply = await _ask_llm(context, message, history or [])
        if reply:
            return {"reply": reply}
    if not record:
        return {"reply": "没有关联病历。请先在病历详情页打开一条记录再提问。"}
    return {"reply": f"当前为规则模式。该病例判为「{record.ai_summary_diagnosis or '未定'}」。"
                     f"{_graph_context(record.ai_summary_diagnosis)}\n"
                     f"如需更细的鉴别，请补充体温、病程与群体发病情况。"}


async def _ask_llm(context: str, message: str, history: list) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": settings.llm_model,
                    "messages": [
                        {"role": "system", "content":
                         "你是羊病临床助手，回答兽医的追问。只依据给定病历与图谱背景，"
                         "不编造病名，不给用药剂量。不超过 5 句话。"},
                        *history[-6:],
                        {"role": "user", "content": f"{context}\n\n问题：{message}"},
                    ],
                    "temperature": 0.3, "max_tokens": 500,
                },
            )
        if resp.status_code >= 400:
            return None
        return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def trace_stats(db: Session, user: User) -> dict:
    data = repo.trace_counters(db)
    sessions, turns = data["sessions"], data["turns"]
    return {
        "sessions": sessions, "turns": turns,
        "avg_turns": round(turns / sessions, 2) if sessions else 0,
        "stage_distribution": data["stages"],
        "redflag_turns": data["redflags"],
        "top_diagnoses": [{"disease": d, "count": n} for d, n in data["top"]],
        "llm_enabled": settings.llm_enabled,
    }
