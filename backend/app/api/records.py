# -*- coding: utf-8 -*-
"""病历路由：multipart 解析后交给用例。"""
from __future__ import annotations

from fastapi import APIRouter, File, Form, Header, Query, UploadFile

from ..core.guards import CurrentUser, DbSession, ExpertUser
from ..schemas import RecordIn
from ..services import record_service

router = APIRouter(prefix="/v1", tags=["records"])


@router.post("/save_full_record/")
def save_full_record(
    user: CurrentUser, db: DbSession,
    diagnosisId: str = Form(""), sheepId: str = Form(""), reporter: str = Form(""),
    userSymptoms: str = Form(""), aiSummaryDiagnosis: str = Form(""),
    aiSummaryTreatment: str = Form(""), aiSummaryPrevention: str = Form(""),
    symptoms: str = Form("[]"), sessionId: int = Form(0, ge=0, le=2**63 - 1),
    agentMode: str = Form("C"), confidence: str = Form(""),
    files: list[UploadFile] | None = File(None),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=64),
):
    form = RecordIn(
        diagnosis_no=diagnosisId, sheep_id=sheepId, reporter=reporter,
        symptoms_text=userSymptoms, diagnosis=aiSummaryDiagnosis,
        treatment=aiSummaryTreatment, prevention=aiSummaryPrevention,
        symptoms=symptoms, session_id=sessionId,
        agent_mode=agentMode, confidence=confidence,
    )
    return record_service.save(db, user, form, files or [], idempotency_key)


@router.get("/expert/search")
def search(user: ExpertUser, db: DbSession, keyword: str = "",
           limit: int = Query(50, ge=1, le=200), feedback: str = ""):
    return record_service.search(db, keyword=keyword, limit=limit, feedback=feedback)


@router.get("/expert/detail/{record_id}")
def detail(record_id: int, user: ExpertUser, db: DbSession):
    return record_service.detail(db, record_id)
