# -*- coding: utf-8 -*-
"""统一错误码与异常体系。

约定：
  - 业务异常一律继承 AppError，携带稳定 code + http_status；
  - 路由层禁止抛 HTTPException，只在 service 层抛领域异常；
  - 响应体统一为 {code, message, request_id, details?}，2xx 仍返回原始业务数据。
"""
from __future__ import annotations

from typing import Any


class AppError(Exception):
    code = "internal_error"
    http_status = 500
    message = "服务内部错误"

    def __init__(self, message: str | None = None, *,
                 details: Any = None, code: str | None = None,
                 http_status: int | None = None):
        self.message = message or self.message
        self.details = details
        if code:
            self.code = code
        if http_status:
            self.http_status = http_status
        super().__init__(self.message)


class ValidationFailed(AppError):
    code = "validation_failed"
    http_status = 422
    message = "请求参数不合法"


class Unauthorized(AppError):
    code = "unauthorized"
    http_status = 401
    message = "未登录或登录已过期"


class Forbidden(AppError):
    code = "forbidden"
    http_status = 403
    message = "无权访问该资源"


class NotFound(AppError):
    code = "not_found"
    http_status = 404
    message = "资源不存在"


class Conflict(AppError):
    code = "conflict"
    http_status = 409
    message = "资源冲突"


class RateLimited(AppError):
    code = "rate_limited"
    http_status = 429
    message = "请求过于频繁，请稍后再试"


class UpstreamError(AppError):
    code = "upstream_error"
    http_status = 502
    message = "上游服务不可用"


class ServiceUnavailable(AppError):
    code = "service_unavailable"
    http_status = 503
    message = "服务暂不可用"


# HTTP 状态 → 稳定 code（兜底 Starlette 抛出的 HTTPException）
STATUS_CODE_MAP = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_failed",
    429: "rate_limited",
    500: "internal_error",
    502: "upstream_error",
    503: "service_unavailable",
}
