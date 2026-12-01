# -*- coding: utf-8 -*-
"""结构化日志：单行 JSON，字段固定，便于采集与检索。

必须字段：ts / level / event / request_id；业务字段通过 kwargs 附加。
禁止打印病历原文、口令、Token。
"""
from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any

from .context import get_request_id, get_user_id


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "level": record.levelname,
            "event": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or get_request_id(),
            "logger": record.name,
        }
        uid = getattr(record, "user_id", None) or get_user_id()
        if uid:
            payload["user_id"] = uid
        for key, value in getattr(record, "extra_fields", {}).items():
            payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    logging.getLogger("uvicorn.access").disabled = True   # 访问日志由中间件统一打
    logging.getLogger("httpx").setLevel(logging.WARNING)


def log_event(event: str, *, level: int = logging.INFO, **fields: Any) -> None:
    logging.getLogger("app").log(level, event, extra={"extra_fields": fields})
