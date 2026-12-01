# -*- coding: utf-8 -*-
"""认证用例。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.enums import Role
from ..core.errors import Conflict, Unauthorized, ValidationFailed
from ..models import User
from ..repositories import user_repo
from ..security import create_token, hash_password, verify_password


def _payload(user: User) -> dict:
    return {
        "token": create_token(user.id, user.username, user.role),
        "user": {"id": user.id, "username": user.username,
                 "display_name": user.display_name or user.username, "role": user.role},
    }


def register(db: Session, username: str, password: str,
             display_name: str | None = None) -> dict:
    if user_repo.by_username(db, username):
        raise Conflict("用户名已存在")
    is_first = not user_repo.exists_any(db)
    user = User(
        username=username,
        password_hash=hash_password(password),
        display_name=display_name or username,
        role=Role.ADMIN if (is_first or username == "admin") else Role.USER,
    )
    user_repo.add(db, user)
    db.commit()
    return _payload(user)


def login(db: Session, username: str, password: str) -> dict:
    user = user_repo.by_username(db, username)
    if not user or not verify_password(password, user.password_hash):
        raise Unauthorized("用户名或密码错误")
    return _payload(user)


def change_password(db: Session, user: User, old: str, new: str) -> None:
    if not verify_password(old, user.password_hash):
        raise ValidationFailed("原密码错误")
    user.password_hash = hash_password(new)
    db.commit()
