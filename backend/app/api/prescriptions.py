# -*- coding: utf-8 -*-
"""处方库路由。"""
from __future__ import annotations

from fastapi import APIRouter

from ..core.guards import DbSession, ExpertUser
from ..schemas import PrescriptionIn
from ..services import prescription_service as service

router = APIRouter(prefix="/v1/expert/prescriptions", tags=["prescriptions"])


@router.get("")
def list_prescriptions(user: ExpertUser, db: DbSession, keyword: str = ""):
    return service.list_all(db, keyword)


@router.post("")
def create(body: PrescriptionIn, user: ExpertUser, db: DbSession):
    return service.create(db, user, body.model_dump())


@router.put("/{pid}")
def update(pid: int, body: PrescriptionIn, user: ExpertUser, db: DbSession):
    return service.update(db, user, pid, body.model_dump())


@router.delete("/{pid}")
def remove(pid: int, user: ExpertUser, db: DbSession):
    return service.delete(db, user, pid)
