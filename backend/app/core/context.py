# -*- coding: utf-8 -*-
"""请求上下文：request_id / 当前用户 / 起始时间。

用 contextvar 而不是把 request 一路透传，避免 service 层依赖 HTTP 框架。
"""
from __future__ import annotations

import uuid
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
user_id_var: ContextVar[int | None] = ContextVar("user_id", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def get_request_id() -> str:
    return request_id_var.get()


def set_request_id(rid: str) -> None:
    request_id_var.set(rid)


def set_user_id(uid: int | None) -> None:
    user_id_var.set(uid)


def get_user_id() -> int | None:
    return user_id_var.get()
