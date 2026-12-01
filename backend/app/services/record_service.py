# -*- coding: utf-8 -*-
"""病历用例：保存、检索、详情。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from ..core.errors import NotFound, ValidationFailed
from ..infra.storage import save_upload
from ..models import Record, User
from ..repositories import catalog_repo as repo
from ..serializers import dumps, loads, record_item, treatment_item


async def save(db: Session, user: User, *, diagnosis_no: str, sheep_id: str, reporter: str,
               symptoms_text: str, diagnosis: str, treatment: str, prevention: str,
               symptoms: str, session_id: int, agent_mode: str, confidence: str,
               files: list) -> dict:
    media = []
    for f in files or []:
        try:
            media.append(await save_upload(f))
        except ValueError as exc:
            raise ValidationFailed(str(exc)) from exc

    record = Record(
        diagnosis_no=diagnosis_no or f"DX{datetime.now():%Y%m%d%H%M%S}",
        session_id=session_id or None, sheep_id=sheep_id, reporter_name=reporter,
        user_symptoms_text=symptoms_text, ai_summary_diagnosis=diagnosis,
        ai_summary_treatment=treatment, ai_summary_prevention=prevention,
        symptoms_json=symptoms or "[]", media_json=dumps(media),
        agent_mode=agent_mode, confidence=confidence, created_by=user.id,
    )
    repo.record_add(db, record)
    db.commit()
    return {"ok": True, "id": record.id, "diagnosisNo": record.diagnosis_no}


def search(db: Session, *, keyword: str, limit: int, feedback: str) -> list[dict]:
    rows = repo.record_search(db, keyword=keyword, limit=limit)
    ids = [r.id for r in rows]
    treated = repo.treatment_counts(db, ids)
    ratings = repo.ratings(db)
    items = []
    for r in rows:
        rating = ratings.get(r.id)
        if feedback == "rated" and rating is None:
            continue
        if feedback == "unrated" and rating is not None:
            continue
        items.append({
            "id": r.id, "sheepId": r.sheep_id, "diagnosisNo": r.diagnosis_no,
            "aiSummaryDiagnosis": r.ai_summary_diagnosis,
            "createdAt": record_item(r)["createdAt"],
            "treatmentCount": 1 if r.id in treated else 0,
            "agentMode": r.agent_mode, "rating": rating,
        })
    return items


def detail(db: Session, record_id: int) -> dict:
    record = repo.record_by_id(db, record_id)
    if not record:
        raise NotFound("病历不存在")
    names = repo.prescription_names(db)
    symptoms = loads(record.symptoms_json, [])
    media = loads(record.media_json, [])
    return {
        "record": record_item(record),
        "symptoms": [{"id": i, "name": s if isinstance(s, str) else str(s), "severity": ""}
                     for i, s in enumerate(symptoms)],
        "medias": [{"id": i, "filePath": m.get("filePath", ""),
                    "fileType": m.get("fileType", ""),
                    "originalName": m.get("originalName", "")}
                   for i, m in enumerate(media)],
        "treatments": [treatment_item(t, names.get(t.prescription_id or 0, ""))
                       for t in repo.treatments_of(db, record.id)],
    }
