# -*- coding: utf-8 -*-
"""系统路由。"""
from __future__ import annotations

from fastapi import APIRouter

from ..core.guards import DbSession
from ..services import system_service

router = APIRouter(prefix="/v1", tags=["system"])


@router.get("/readyz")
def readyz(db: DbSession):
    return system_service.readyz(db)


@router.get("/skills")
def skills():
    return system_service.skills()
