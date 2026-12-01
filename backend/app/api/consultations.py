# -*- coding: utf-8 -*-
"""会话路由：参数校验 + 调用用例，不含业务逻辑。"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..core.guards import CurrentUser, DbSession
from ..core.response import PageParam
from ..schemas import ConsultationIn
from ..services import consultation_service as service

router = APIRouter(prefix="/v1/consultations", tags=["consultations"])


@router.post("")
def create(body: ConsultationIn, user: CurrentUser, db: DbSession):
    return service.create(db, user, sheep_id=body.sheep_id,
                          reporter_name=body.reporter_name,
                          run_mode=body.run_mode, slots=body.slots)


@router.get("")
def list_sessions(user: CurrentUser, db: DbSession,
                  page: Annotated[PageParam, Depends()],
                  keyword: str = "", status: str = Query("", alias="status")):
    return service.list_page(db, user, page, keyword=keyword, status=status)


@router.get("/{session_id}")
def detail(session_id: int, user: CurrentUser, db: DbSession):
    return service.detail(db, user, session_id)


@router.post("/{session_id}/end")
def end(session_id: int, user: CurrentUser, db: DbSession, body: dict | None = None):
    return service.end(db, user, session_id, str((body or {}).get("reason", "")))


@router.get("/{session_id}/report")
def report(session_id: int, user: CurrentUser, db: DbSession):
    return service.report(db, user, session_id)


@router.get("/{session_id}/trace")
def trace(session_id: int, user: CurrentUser, db: DbSession):
    return service.trace(db, user, session_id)
