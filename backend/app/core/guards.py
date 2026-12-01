# -*- coding: utf-8 -*-
"""鉴权与授权守卫。

三条纪律：
  1. 路由层不手写 role/owner 判断，一律走本模块；
  2. 资源归属校验用 ensure_owner，禁止在各处复制 `x.user_id != user.id`；
  3. 守卫失败抛领域异常，由全局 handler 统一转成 {code, message, request_id}。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import User
from ..security import decode_token
from .context import set_user_id
from .enums import Role
from .errors import Forbidden, Unauthorized

bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def _resolve(cred: HTTPAuthorizationCredentials | None, db: Session) -> User | None:
    if cred is None:
        return None
    payload = decode_token(cred.credentials)
    if not payload:
        return None
    user = db.get(User, int(payload["sub"]))
    if user:
        set_user_id(user.id)
    return user


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    user = _resolve(cred, db)
    if not user:
        raise Unauthorized()
    return user


def optional_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    return _resolve(cred, db)


def require_expert(user: User = Depends(current_user)) -> User:
    """专家级入口：测试期 open_stage=true 时登录即可，上线后按角色收敛。"""
    if settings.open_stage:
        return user
    if user.role not in (Role.EXPERT, Role.ADMIN):
        raise Forbidden("需要兽医或管理员权限")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
ExpertUser = Annotated[User, Depends(require_expert)]


def is_privileged(user: User) -> bool:
    return user.role in (Role.EXPERT, Role.ADMIN)


def ensure_owner(user: User, owner_id: int | None, resource: str = "资源") -> None:
    """非特权用户只能访问自己的资源。"""
    if owner_id is None or is_privileged(user):
        return
    if owner_id != user.id:
        raise Forbidden(f"无权访问该{resource}")
