# -*- coding: utf-8 -*-
"""全局异常处理：把任何异常收敛成统一错误体。

顺序很重要：AppError → 参数校验 → Starlette HTTPException → 兜底 500。
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .context import get_request_id
from .errors import STATUS_CODE_MAP, AppError
from .logging import log_event
from .response import error_body

log = logging.getLogger("app.error")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        body = error_body(exc.code, exc.message, get_request_id(), exc.details)
        if exc.http_status >= 500:
            log_event("app_error", level=logging.ERROR, code=exc.code, message=exc.message)
        return JSONResponse(status_code=exc.http_status, content=body)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(x) for x in e.get("loc", [])[1:]), "message": e.get("msg", "")}
            for e in exc.errors()
        ]
        body = error_body("validation_failed", "请求参数不合法", get_request_id(), details)
        return JSONResponse(status_code=422, content=body)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = STATUS_CODE_MAP.get(exc.status_code, "http_error")
        message = str(exc.detail) if exc.detail else "请求失败"
        return JSONResponse(status_code=exc.status_code,
                            content=error_body(code, message, get_request_id()))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled exception")
        body = error_body("internal_error", "服务内部错误", get_request_id())
        return JSONResponse(status_code=500, content=body)
