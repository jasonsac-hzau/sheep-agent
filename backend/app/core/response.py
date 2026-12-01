# -*- coding: utf-8 -*-
"""统一响应与分页。

2xx：直接返回业务数据（沿用前端既有契约，不套 envelope）。
非 2xx：{code, message, request_id, details?}。
分页：{items, total, page, size}；列表型老接口（/v1/expert/search）按契约例外返回数组。
"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field

T = TypeVar("T")

MAX_PAGE_SIZE = 100


class Page(BaseModel, Generic[T]):
    items: list[T] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    size: int = 20


class PageParam:
    """分页依赖：?page=1&size=20"""

    def __init__(self,
                 page: int = Query(1, ge=1, le=10_000),
                 size: int = Query(20, ge=1, le=MAX_PAGE_SIZE)):
        self.page = page
        self.size = size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size

    @property
    def limit(self) -> int:
        return self.size


def page_of(items: list[Any], total: int, param: PageParam) -> dict[str, Any]:
    return {"items": items, "total": total, "page": param.page, "size": param.size}


def error_body(code: str, message: str, request_id: str,
               details: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message, "request_id": request_id}
    if details is not None:
        body["details"] = details
    return body
