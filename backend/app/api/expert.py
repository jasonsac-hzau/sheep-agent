# -*- coding: utf-8 -*-
"""专家台路由：全部薄封装。"""
from __future__ import annotations

from fastapi import APIRouter, Query

from ..core.guards import DbSession, ExpertUser
from ..schemas import TreatmentIn, TreatmentUpdateIn
from ..services import expert_service as service

router = APIRouter(prefix="/v1/expert", tags=["expert"])


# ---------------- 处置 ----------------
@router.post("/treatment/create")
def create_treatment(body: TreatmentIn, user: ExpertUser, db: DbSession):
    return service.create_treatment(db, user, record_id=body.record_id,
                                    plan_content=body.plan_content,
                                    prescription_id=body.prescription_id)


@router.put("/treatment/update")
def update_treatment(body: TreatmentUpdateIn, user: ExpertUser, db: DbSession):
    return service.update_treatment(db, user, tid=body.id,
                                    fields=body.model_dump(exclude={"id"}, exclude_unset=True))


@router.put("/treatment/approve/{tid}")
def approve(tid: int, user: ExpertUser, db: DbSession):
    return service.audit(db, user, tid, approved=True)


@router.put("/treatment/reject/{tid}")
def reject(tid: int, user: ExpertUser, db: DbSession):
    return service.audit(db, user, tid, approved=False)


@router.delete("/treatment/batch-delete-rejected")
def batch_delete_rejected(user: ExpertUser, db: DbSession):
    return service.batch_delete_rejected(db, user)


@router.delete("/treatment/{tid}")
def delete_treatment(tid: int, user: ExpertUser, db: DbSession):
    return service.delete_treatment(db, user, tid)


# ---------------- 助手 / 反馈 / 统计 ----------------
@router.post("/chat")
async def chat(body: dict, user: ExpertUser, db: DbSession):
    return await service.chat(db, user, record_id=int(body.get("record_id") or 0),
                              message=str(body.get("message") or ""),
                              history=body.get("history") or [])


@router.get("/feedback")
def get_feedback(record_id: int, user: ExpertUser, db: DbSession):
    return service.feedback_of(db, record_id)


@router.post("/feedback")
def submit_feedback(body: dict, user: ExpertUser, db: DbSession):
    return service.submit_feedback(db, user, record_id=int(body.get("record_id") or 0),
                                   rating=body.get("rating"),
                                   accurate=body.get("accurate"),
                                   comment=str(body.get("comment") or ""))


@router.get("/trace/stats")
def trace_stats(user: ExpertUser, db: DbSession):
    return service.trace_stats(db, user)
