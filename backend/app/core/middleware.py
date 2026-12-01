# -*- coding: utf-8 -*-
"""ASGI 中间件：请求上下文、访问日志、限流。

用纯 ASGI 而不是 BaseHTTPMiddleware，避免 SSE 流被缓冲。
"""
from __future__ import annotations

import json
import time
from collections import defaultdict, deque

from starlette.datastructures import MutableHeaders

from .context import new_request_id, request_id_var, user_id_var
from .logging import log_event

EXCLUDED_PATHS = ("/v1/readyz", "/healthz", "/docs", "/redoc", "/openapi.json")


class RequestContextMiddleware:
    """注入 X-Request-ID，记录访问日志与耗时；异常也保证 request_id 不丢。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        incoming = headers.get(b"x-request-id", b"").decode() or ""
        rid = incoming[:64] or new_request_id()
        token = request_id_var.set(rid)
        utoken = user_id_var.set(None)
        start = time.perf_counter()
        status = {"code": 500}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                MutableHeaders(scope=message).append("X-Request-ID", rid)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            cost = (time.perf_counter() - start) * 1000
            if scope["path"] not in EXCLUDED_PATHS:
                log_event("http_access",
                          method=scope.get("method", ""), path=scope.get("path", ""),
                          status=status["code"], cost_ms=round(cost, 1),
                          client=(scope.get("client") or ("-", 0))[0])
            user_id_var.reset(utoken)
            request_id_var.reset(token)


class RateLimitMiddleware:
    """进程内滑动窗口限流。单机够用；多实例时替换为 Redis 实现（接口不变）。"""

    def __init__(self, app, rpm: int = 240, window: float = 60.0):
        self.app = app
        self.rpm = rpm
        self.window = window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in EXCLUDED_PATHS:
            await self.app(scope, receive, send)
            return

        ip = (scope.get("client") or ("-", 0))[0]
        now = time.monotonic()
        bucket = self.hits[ip]
        while bucket and bucket[0] < now - self.window:
            bucket.popleft()

        if len(bucket) >= self.rpm:
            retry = max(1, int(self.window - (now - bucket[0])))
            body = json.dumps({
                "code": "rate_limited", "message": "请求过于频繁，请稍后再试",
                "request_id": request_id_var.get(),
            }, ensure_ascii=False).encode()
            await send({"type": "http.response.start", "status": 429,
                        "headers": [(b"content-type", b"application/json; charset=utf-8"),
                                    (b"retry-after", str(retry).encode())]})
            await send({"type": "http.response.body", "body": body})
            return

        bucket.append(now)
        await self.app(scope, receive, send)
