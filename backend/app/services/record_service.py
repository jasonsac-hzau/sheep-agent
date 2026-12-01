# -*- coding: utf-8 -*-
"""病历用例：保存（含幂等）、检索、详情。"""
from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import Conflict, NotFound, ValidationFailed
from ..infra.storage import delete_upload, save_upload
from ..models import Record, User
from ..repositories import catalog_repo as repo
from ..serializers import dumps, loads, record_item, treatment_item

# 参与幂等指纹的业务字段；diagnosisId 由前端每次点击重新生成，故意排除
_IDEM_FIELDS = ("sheep_id", "reporter", "symptoms_text", "diagnosis", "treatment",
                "prevention", "symptoms", "session_id", "agent_mode", "confidence")


def _request_hash(payload: dict, files: list) -> str:
    """同一份提交必须得到同一个指纹；文件只取名称与大小，避免读流。"""
    digest = hashlib.sha256()
    for key in _IDEM_FIELDS:
        digest.update(f"{key}={payload.get(key)};".encode())
    for f in files:
        digest.update(f"file={getattr(f, 'filename', '')}:{getattr(f, 'size', '')};".encode())
    return digest.hexdigest()


def _replay(record: Record, request_hash: str) -> dict:
    if record.request_hash and record.request_hash != request_hash:
        raise Conflict("幂等键已用于另一份内容，请重新发起保存")
    return {"ok": True, "id": record.id, "diagnosisNo": record.diagnosis_no,
            "idempotent": True}


async def save(db: Session, user: User, *, diagnosis_no: str, sheep_id: str, reporter: str,
               symptoms_text: str, diagnosis: str, treatment: str, prevention: str,
               symptoms: str, session_id: int, agent_mode: str, confidence: str,
               files: list, idempotency_key: str | None = None) -> dict:
    key = (idempotency_key or "").strip()[:64] or None
    payload = {
        "sheep_id": sheep_id, "reporter": reporter, "symptoms_text": symptoms_text,
        "diagnosis": diagnosis, "treatment": treatment, "prevention": prevention,
        "symptoms": symptoms, "session_id": session_id, "agent_mode": agent_mode,
        "confidence": confidence,
    }
    request_hash = _request_hash(payload, files or [])

    # 先查：常见重试直接回放，不重复落盘
    if key:
        existing = repo.record_by_idempotency(db, user.id, key)
        if existing:
            return _replay(existing, request_hash)

    media: list[dict] = []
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
        idempotency_key=key, request_hash=request_hash if key else None,
    )
    repo.record_add(db, record)
    try:
        db.commit()
    except IntegrityError:
        # 并发下唯一索引兜底：另一个请求已抢先落库
        db.rollback()
        for m in media:
            delete_upload(m.get("filePath", ""))
        existing = repo.record_by_idempotency(db, user.id, key) if key else None
        if existing:
            return _replay(existing, request_hash)
        raise Conflict("保存冲突，请重试") from None

    return {"ok": True, "id": record.id, "diagnosisNo": record.diagnosis_no,
            "idempotent": False}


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
