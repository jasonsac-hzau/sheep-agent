# -*- coding: utf-8 -*-
"""只解析模型供应商的协议；异常可供用户查看，不带上游原文。"""
from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any


class LLMError(RuntimeError):
    """不可重试的模型错误。"""


class TransientError(LLMError):
    """仅限首个可见增量之前重试的瞬时错误。"""


def prompt_json(payload: dict) -> str:
    """只去掉 JSON 结构分隔符周围的空格，保留原文和字段。"""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def check_status(status: int) -> None:
    if 200 <= status < 300:
        return
    # 不立即重放鉴权、参数或配额错误，尤其避免放大 429。
    error = TransientError if status in (408, 500, 502, 503, 504) else LLMError
    raise error(f"上游 HTTP {status}")


def first_choice(payload: Any, *, tools: bool = False) -> dict:
    if not isinstance(payload, dict) or payload.get("error"):
        raise LLMError("模型返回错误响应")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise LLMError("模型缺少有效输出")
    choice = choices[0]
    allowed = (None, "stop", "tool_calls") if tools else (None, "stop")
    if choice.get("finish_reason") not in allowed:
        raise LLMError("模型输出被截断或拦截")
    return choice


def parse_plan(payload: Any) -> dict:
    choice = first_choice(payload, tools=True)
    msg = choice.get("message")
    if not isinstance(msg, dict):
        raise LLMError("模型缺少规划消息")
    calls = msg.get("tool_calls")
    if calls is None:
        calls = []
    if not isinstance(calls, list):
        raise LLMError("模型工具调用格式错误")
    for call in calls:
        fn = call.get("function") if isinstance(call, dict) else None
        if not isinstance(fn, dict) or not isinstance(fn.get("name"), str):
            raise LLMError("模型工具名称格式错误")
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
    if not isinstance(content, str) or not isinstance(reasoning, str):
        raise LLMError("模型规划文本格式错误")
    if re.search(r"[\ud800-\udfff]", content + reasoning + json.dumps(calls, ensure_ascii=False)):
        raise LLMError("模型规划字符编码错误")
    return {
        "content": content, "tool_calls": calls, "reasoning": reasoning,
        "usage": payload["usage"] if isinstance(payload.get("usage"), dict) else {},
        "finish_reason": choice.get("finish_reason"),
    }


async def next_data(lines: AsyncIterator[str], timeout: float) -> str | None:
    """按有效数据帧计时，注释心跳不能无限延长空闲时限。"""
    async with asyncio.timeout(timeout):
        async for line in lines:
            if line.startswith("data:") and (data := line[5:].strip()):
                return data
    return None


def parse_frame(data: str) -> dict:
    try:
        frame = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise LLMError("模型流数据格式错误") from exc
    if not isinstance(frame, dict) or frame.get("error"):
        raise LLMError("模型流返回错误响应")
    return frame
