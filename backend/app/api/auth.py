# -*- coding: utf-8 -*-
"""认证路由：只做 HTTP 入参出参转换。"""
from __future__ import annotations

from fastapi import APIRouter

from ..core.guards import CurrentUser, DbSession
from ..schemas import LoginIn, PasswordIn, RegisterIn
from ..services import auth_service

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/register")
def register(body: RegisterIn, db: DbSession):
    return auth_service.register(db, body.username, body.password, body.display_name)


@router.post("/login")
def login(body: LoginIn, db: DbSession):
    return auth_service.login(db, body.username, body.password)


@router.get("/me")
def me(user: CurrentUser):
    return {"id": user.id, "username": user.username,
            "display_name": user.display_name or user.username, "role": user.role}


@router.put("/password")
def change_password(body: PasswordIn, user: CurrentUser, db: DbSession):
    auth_service.change_password(db, user, body.old_password, body.new_password)
    return {"ok": True}
