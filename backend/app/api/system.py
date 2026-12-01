# -*- coding: utf-8 -*-
"""系统路由。"""
from __future__ import annotations

from fastapi import APIRouter

from ..core.errors import ValidationFailed
from ..core.guards import CurrentUser, DbSession
from ..services import system_service

router = APIRouter(prefix="/v1", tags=["system"])


@router.get("/readyz")
def readyz(db: DbSession):
    return system_service.readyz(db)


@router.get("/skills")
def skills():
    return system_service.skills()


@router.post("/system/reset-test-data")
def reset_test_data(body: dict, user: CurrentUser, db: DbSession):
    """清空业务数据（会话/轮次/病历/处置/评价），保留用户、处方与图谱。"""
    if body.get("confirm") is not True:
        raise ValidationFailed("需要显式确认：body 传 {\"confirm\": true}")
    return system_service.clear_test_data(db, user)
