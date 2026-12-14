# -*- coding: utf-8 -*-
"""病历用例：保存（含幂等）、检索、详情。"""
from __future__ import annotations

import hashlib
from contextlib import ExitStack
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import Conflict, NotFound
from ..infra.storage import delete_upload, save_upload, upload_digest
from ..models import Record, User
from ..repositories import catalog_repo as repo
from ..schemas import RecordIn
from ..serializers import dumps, record_item, record_summary, treatment_item
from .consultation_service import get_owned


def _request_hash(form: RecordIn, files: list) -> str:
    # 客户端重试会重新生成 diagnosisId。结构化编码避免用户文本中的分隔符产生歧义。
    payload = form.model_dump(exclude={"diagnosis_no"})
    payload["files"] = [(f.filename, upload_digest(f)) for f in files]
    return hashlib.sha256(dumps(payload).encode()).hexdigest()


def _legacy_hash(form: RecordIn, files: list) -> str:
    """兼容升级前已落库的幂等键；旧指纹只含附件名和大小。"""
    digest = hashlib.sha256()
    for key, value in form.model_dump(exclude={"diagnosis_no"}).items():
        digest.update(f"{key}={value};".encode())
    for f in files:
        digest.update(f"file={f.filename}:{f.size};".encode())
    return digest.hexdigest()


def _replay(record: Record, request_hash: str, form: RecordIn, files: list) -> dict:
    if record.request_hash and record.request_hash != request_hash and (
        record.request_hash != _legacy_hash(form, files)
    ):
        raise Conflict("幂等键已用于另一份内容，请重新发起保存")
    return {"ok": True, "id": record.id, "diagnosisNo": record.diagnosis_no,
            "idempotent": True}


def save(db: Session, user: User, form: RecordIn, files: list,
         idempotency_key: str | None = None) -> dict:
    if form.session_id:
        get_owned(db, user, form.session_id)
    key = (idempotency_key or "").strip() or None
    user_id = user.id
    request_hash = _request_hash(form, files) if key else ""
    if key:
        existing = repo.record_by_idempotency(db, user_id, key)
        if existing:
            return _replay(existing, request_hash, form, files)

    record = Record(
        diagnosis_no=form.diagnosis_no or f"DX{datetime.now():%Y%m%d%H%M%S}",
        session_id=form.session_id or None, sheep_id=form.sheep_id, reporter_name=form.reporter,
        user_symptoms_text=form.symptoms_text, ai_summary_diagnosis=form.diagnosis,
        ai_summary_treatment=form.treatment, ai_summary_prevention=form.prevention,
        symptoms_json=form.symptoms or "[]", agent_mode=form.agent_mode,
        confidence=form.confidence, created_by=user_id,
        idempotency_key=key, request_hash=request_hash or None,
    )
    try:
        # 事务边界覆盖所有附件、flush 和 commit；失败只补偿本次新建的文件。
        with ExitStack() as cleanup:
            cleanup.callback(db.rollback)
            media = []
            for file in files:
                item = save_upload(file)
                cleanup.callback(delete_upload, item["filePath"])
                media.append(item)
            record.media_json = dumps(media)
            repo.record_add(db, record)
            db.commit()
            cleanup.pop_all()
    except IntegrityError:
        # 预查未命中、并发写入先提交时，唯一索引可能在 flush 就抛异常。
        existing = repo.record_by_idempotency(db, user_id, key) if key else None
        if existing:
            return _replay(existing, request_hash, form, files)
        raise Conflict("保存冲突，请重试") from None

    return {"ok": True, "id": record.id, "diagnosisNo": record.diagnosis_no,
            "idempotent": False}


def search(db: Session, *, keyword: str, limit: int, feedback: str) -> list[dict]:
    rows = repo.record_search(db, keyword=keyword, limit=limit, feedback=feedback)
    return [record_summary(row) for row in rows]


def detail(db: Session, record_id: int) -> dict:
    record = repo.record_by_id(db, record_id)
    if not record:
        raise NotFound("病历不存在")
    data = record_item(record)
    return {
        "record": data,
        "symptoms": [{"id": i, "name": str(s), "severity": ""}
                     for i, s in enumerate(data["symptoms"])],
        "medias": [{"id": i, "filePath": m.get("filePath", ""),
                    "fileType": m.get("fileType", ""),
                    "originalName": m.get("originalName", "")}
                   for i, m in enumerate(data["media"])],
        "treatments": [treatment_item(t, name or "")
                       for t, name in repo.treatments_of(db, record.id)],
    }
