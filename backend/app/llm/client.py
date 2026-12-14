# -*- coding: utf-8 -*-
"""OpenAI 兼容语言层：只做"翻译"，不做"判断"。

三条硬约束（写进 system prompt，也在代码里兜底校验）：
  1. 分数只能引用传入的 candidates，不得加减；
  2. 不得出现候选之外的疾病名；
  3. 不得给用药剂量。
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from ..config import settings
from ..diagnosis.output import SECTION_KEYS
from .protocol import (
    LLMError,
    TransientError,
    check_status,
    first_choice,
    next_data,
    parse_frame,
    parse_plan,
    prompt_json,
)
from .stream_json import AnswerExtractor

log = logging.getLogger("llm")


SYSTEM = """你是羊病接诊医生的语言层助手。你只负责把结构化诊断结果说成养殖户能听懂的话。

规则：
1. 只能使用输入里 candidates 列出的疾病名，不得引入任何其他病名，不得编造分数。
2. 主回答必须写成 6 个短段落，依次用 **结论**、**依据**、**鉴别**、**待确认**、**处置**、**风险** 开头；总长度 400–600 字；结论段必须写明“不是确诊”。
3. 只输出 JSON：{"answer": "...", "sections": {"conclusion": "...", ...}}
4. sections 的键固定为：redflag, conclusion, evidence, differential, pending, treatment, risk, prognosis；没有内容的键留空字符串。
5. 不给任何用药剂量；涉及布病、口疮、炭疽时单列人员防护。
6. 用词口语化，避免“反刍停止”这类术语时补一句大白话（如“不倒嚼”）。
7. 每个 section 80–150 字，要有信息量但只写要点；总输出控制在 1200 字以内。
8. answer 的 6 个小标题必须保留，不要合并段落；JSON 里必须先写 answer 字段，再写 sections，便于边生成边展示。
9. 只扩写输入里已有的依据、候选、缺失项和建议，不得编造病程、流行病学或图谱外信息。
"""


def _payload(result: dict[str, Any]) -> dict[str, Any]:
    ranked = result.get("ranked") or []
    return {
        "stage": result.get("stage"),
        "direction": result.get("direction"),
        "candidates": [
            {"name": r["disease"], "score": r["score"], "grade": r.get("grade"),
             "evidence": [d["name"] for d in r["detail"][:8]],
             "missing": [m["name"] for m in r["missing"][:4]]}
            for r in ranked[:3]
        ],
        "redflag": result.get("redflag"),
        "question": (result.get("question") or {}).get("ask"),
        "hits": [str(x) for x in (result.get("hits") or [])][:20],
        "draft": {
            "answer": result.get("answer"),
            "sections": result.get("sections"),
        },
    }


def _request_body(result: dict[str, Any], *, stream: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt_json(_payload(result))},
        ],
        "temperature": 0.2,
        "max_tokens": settings.llm_max_tokens,
        "response_format": {"type": "json_object"},
    }
    if stream:
        body["stream"] = True
    return body


def _validate_output(data: dict[str, Any], result: dict[str, Any],
                     known: set[str] | None) -> tuple[str, dict[str, str]] | None:
    """结构 + 病名 + 剂量三重校验；不通过返回 None。"""
    if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
        return None
    answer = data["answer"].strip()
    sections = data.get("sections", {})
    if not answer or not isinstance(sections, dict):
        return None
    if any(not isinstance(value, str) for value in sections.values()):
        return None

    allowed = {r["disease"] for r in (result.get("ranked") or [])[:3]}
    # agent 链路会带上“已路由组内”的病名，避免把合法鉴别项当幻觉
    allowed |= set(result.get("allowed_diseases") or [])
    redflag_disease = (result.get("redflag") or {}).get("disease")
    if redflag_disease:
        allowed.add(redflag_disease)      # 红旗病例没有 ranked，病名在 redflag 里
    text = answer + json.dumps(sections, ensure_ascii=False)
    if re.search(r"[\ud800-\udfff]", text):
        return None  # 孤立代理项不能编码为合法 UTF-8
    other = _mentions_other_disease(text, allowed, known or set())
    if other:
        log.warning("llm mentioned non-candidate disease")
        return None
    if re.search(r"\d+\s*(mg|ml|g|片|粒|支|IU)\b", text):
        log.warning("llm output dosage, fallback")
        return None

    clean = {k: str(sections.get(k) or "") for k in SECTION_KEYS}
    return answer[:1200], clean


def model_client() -> httpx.AsyncClient:
    """按轮次复用连接池，不在不同事件循环或用户请求之间共享客户端。"""
    try:
        return httpx.AsyncClient(timeout=settings.llm_timeout)
    except (ImportError, ValueError, OSError) as exc:
        raise LLMError("模型客户端初始化失败") from exc


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.llm_api_key}"}


def _endpoint() -> str:
    return settings.llm_base_url.rstrip("/") + "/chat/completions"


def _log_usage(usage: Any) -> None:
    if isinstance(usage, dict):
        counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens")]
        if all(isinstance(n, int) for n in counts):
            log.info("llm usage model=%s in=%s out=%s", settings.llm_model, *counts)


async def _post(client: httpx.AsyncClient, body: dict) -> dict:
    try:
        response = await client.post(_endpoint(), headers=_headers(), json=body)
        check_status(response.status_code)
        return response.json()
    except (httpx.HTTPError, ValueError, RecursionError, TypeError) as exc:
        raise LLMError("模型请求失败或响应无效") from exc


async def polish(result: dict[str, Any],
                 known: set[str] | None = None) -> tuple[str, dict[str, str]] | None:
    """非流式：不展示或记录上游响应正文，失败时由服务层回退。"""
    if not settings.llm_enabled:
        return None
    try:
        async with model_client() as client:
            payload = await _post(client, _request_body(result))
        choice = first_choice(payload)
        _log_usage(payload.get("usage"))
        data = json.loads(_strip_fence(choice["message"]["content"]))
        return _validate_output(data, result, known)
    except (LLMError, TypeError, ValueError, AttributeError, KeyError, RecursionError) as exc:
        log.warning("llm polish failed: %s", type(exc).__name__)
        return None


async def _stream_once(client: httpx.AsyncClient, result: dict[str, Any],
                       known: set[str] | None, sink: dict[str, Any]):
    """只有正常收尾并通过校验，才把结果交给持久化层。"""
    extractor = AnswerExtractor()
    parts: list[str] = []
    finished = False
    async with client.stream(
        "POST", _endpoint(), headers=_headers(), json=_request_body(result, stream=True),
    ) as resp:
        check_status(resp.status_code)
        lines = resp.aiter_lines()
        while (data := await next_data(lines, settings.llm_timeout)) is not None:
            if data == "[DONE]":
                finished = True
                break
            frame = parse_frame(data)
            _log_usage(frame.get("usage"))
            if frame.get("choices") == [] and frame.get("usage") is not None:
                continue
            choice = first_choice(frame)
            delta = choice.get("delta") or {}
            if not isinstance(delta, dict):
                raise LLMError("模型增量格式错误")
            reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
            content = delta.get("content") or ""
            if not isinstance(reasoning, str) or not isinstance(content, str):
                raise LLMError("模型增量不是文本")
            if re.search(r"[\ud800-\udfff]", reasoning + content):
                raise LLMError("模型流字符编码错误")
            if reasoning and settings.llm_trace_reasoning.lower() == "full":
                yield "thinking", reasoning
            if content:
                parts.append(content)
                if chunk := extractor.feed(content):
                    yield "answer", chunk
            if choice.get("finish_reason") == "stop":
                finished = True
                break

    if not finished:
        raise TransientError("模型流未正常结束")
    validated = _validate_output(json.loads(_strip_fence("".join(parts))), result, known)
    if validated:
        sink["answer"], sink["sections"] = validated


async def stream_polish(result: dict[str, Any],
                        known: set[str] | None = None,
                        sink: dict[str, Any] | None = None):
    """仅首个可见增量之前的瞬时错误重试一次，不重放已展示的内容。"""
    sink = sink if sink is not None else {}
    sink.clear()
    if not settings.llm_enabled:
        return

    emitted = False
    try:
        client = model_client()
    except LLMError:
        log.warning("llm client unavailable")
        return
    async with client:
        for attempt in range(2):
            try:
                async for kind, text in _stream_once(client, result, known, sink):
                    emitted = True
                    yield kind, text
                return
            except (TransientError, httpx.TransportError, TimeoutError) as exc:
                log.warning("llm stream attempt %s failed: %s", attempt + 1, type(exc).__name__)
                if emitted or attempt:
                    return
            except (LLMError, httpx.HTTPError, ValueError, RecursionError) as exc:
                log.warning("llm stream invalid output: %s", type(exc).__name__)
                return


async def chat_tools(messages: list[dict[str, Any]], tools: list[dict[str, Any]], *,
                     temperature: float = 0.2, max_tokens: int | None = None,
                     client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """同一规划轮次共用客户端；独立调用时自行管理生命周期。"""
    if not settings.llm_enabled:
        raise LLMError("未配置大模型")
    body = {
        "model": settings.llm_agent_model.strip() or settings.llm_model,
        "messages": messages, "tools": tools,
        "tool_choice": "auto", "temperature": temperature,
        "max_tokens": max_tokens or settings.llm_agent_max_tokens or settings.llm_max_tokens,
    }
    if effort := settings.llm_agent_reasoning_effort:
        body.pop("temperature")
        body.update(thinking={"type": "enabled"}, reasoning_effort=effort)
    elif (settings.llm_agent_model in ("deepseek-flash", "deepseek-v4-pro")
          and _endpoint().startswith("https://api.deepseek.com/")):
        # 这些模型服务端默认开启思考；配置只换模型时不隐式开启多轮思考协议。
        body["thinking"] = {"type": "disabled"}
    if client is not None:
        return parse_plan(await _post(client, body))
    async with model_client() as owned:
        return parse_plan(await _post(owned, body))


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text


def _mentions_other_disease(text: str, allowed: set[str], known: set[str]) -> str | None:
    """只认图谱里的病名，避免把"这一类的病"当成病名（旧正则的主要误伤）。

    跳过：候选本身；以及作为某个候选名子串出现的病名。
    """
    if not known:
        return None
    for name in known:
        if not name or name in allowed:
            continue
        if any(name != a and name in a for a in allowed):
            continue
        if name in text:
            return name
    return None
