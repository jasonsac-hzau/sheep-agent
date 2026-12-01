# -*- coding: utf-8 -*-
"""处方库用例。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.errors import NotFound
from ..models import Prescription, User
from ..repositories import catalog_repo as repo
from ..serializers import prescription_item


def list_all(db: Session, keyword: str = "") -> list[dict]:
    return [prescription_item(p) for p in repo.prescription_list(db, keyword)]


def create(db: Session, user: User, data: dict) -> dict:
    p = Prescription(**data)
    repo.prescription_add(db, p)
    db.commit()
    return {"id": p.id, "name": p.name}


def update(db: Session, user: User, pid: int, data: dict) -> dict:
    p = repo.prescription_by_id(db, pid)
    if not p:
        raise NotFound("处方不存在")
    for key, value in data.items():
        setattr(p, key, value)
    db.commit()
    return {"ok": True, "id": p.id}


def delete(db: Session, user: User, pid: int) -> dict:
    p = repo.prescription_by_id(db, pid)
    if not p:
        raise NotFound("处方不存在")
    repo.prescription_delete(db, p)
    db.commit()
    return {"ok": True}
