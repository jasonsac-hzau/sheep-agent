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
from .stream_json import AnswerExtractor

log = logging.getLogger("llm")


class LLMError(RuntimeError):
    """模型调用失败（网络、HTTP 错误、未配置）。由上层决定是否兜底。"""

SYSTEM = """你是羊病接诊医生的语言层助手。你只负责把结构化诊断结果说成养殖户能听懂的话。

规则：
1. 只能使用输入里 candidates 列出的疾病名，不得引入任何其他病名，不得编造分数。
2. 主回答不超过 3 句话。结论必须写明"不是确诊"。
3. 只输出 JSON：{"answer": "...", "sections": {"conclusion": "...", ...}}
4. sections 的键固定为：redflag, conclusion, evidence, differential, pending, treatment, risk, prognosis；没有内容的键留空字符串。
5. 不给任何用药剂量；涉及布病、口疮、炭疽时单列人员防护。
6. 用词口语化，避免"反刍停止"这类术语时补一句大白话（如"不倒嚼"）。
7. 每个 section 不超过 60 字，只写要点不展开；总输出控制在 500 字以内。
8. JSON 里必须先写 answer 字段，再写 sections，便于边生成边展示。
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
            {"role": "user", "content": json.dumps(_payload(result), ensure_ascii=False)},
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
    answer = str(data.get("answer") or "").strip()
    sections = data.get("sections") or {}
    if not answer or not isinstance(sections, dict):
        return None

    allowed = {r["disease"] for r in (result.get("ranked") or [])[:3]}
    # agent 链路会带上“已路由组内”的病名，避免把合法鉴别项当幻觉
    allowed |= set(result.get("allowed_diseases") or [])
    redflag_disease = (result.get("redflag") or {}).get("disease")
    if redflag_disease:
        allowed.add(redflag_disease)      # 红旗病例没有 ranked，病名在 redflag 里
    text = answer + json.dumps(sections, ensure_ascii=False)
    other = _mentions_other_disease(text, allowed, known or set())
    if other:
        log.warning("llm mentioned non-candidate disease: %s", other)
        return None
    if re.search(r"\d+\s*(mg|ml|g|片|粒|支|IU)\b", text):
        log.warning("llm output dosage, fallback")
        return None

    clean = {k: str(sections.get(k) or "") for k in SECTION_KEYS}
    return answer[:600], clean


async def polish(result: dict[str, Any],
                 known: set[str] | None = None) -> tuple[str, dict[str, str]] | None:
    """非流式：返回 (answer, sections)；任何失败都返回 None，由调用方走模板。"""
    if not settings.llm_enabled:
        return None
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=_request_body(result),
            )
        if resp.status_code >= 400:
            log.warning("llm http %s: %s", resp.status_code, resp.text[:200])
            return None
        body_json = resp.json()
        choice = body_json["choices"][0]
        if choice.get("finish_reason") == "length":
            log.warning("llm truncated at max_tokens=%s", settings.llm_max_tokens)
            return None
        data = json.loads(_strip_fence(choice["message"]["content"]))
    except Exception as exc:  # 超时、网络、解析
        log.warning("llm failed: %s", exc)
        return None

    validated = _validate_output(data, result, known)
    if not validated:
        return None
    usage = body_json.get("usage") or {}
    log.info("llm ok model=%s in=%s out=%s", settings.llm_model,
             usage.get("prompt_tokens"), usage.get("completion_tokens"))
    return validated


async def _stream_once(result: dict[str, Any], known: set[str] | None,
                        sink: dict[str, Any]):
    """单次流式请求：产出 answer 增量，结束时把校验结果写入 sink。"""
    extractor = AnswerExtractor()
    parts: list[str] = []
    finish_reason: str | None = None
    usage: dict[str, Any] = {}

    async with httpx.AsyncClient(timeout=settings.llm_timeout) as client, client.stream(
        "POST",
        settings.llm_base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        json=_request_body(result, stream=True),
    ) as resp:
        if resp.status_code >= 400:
            raw = await resp.aread()
            log.warning("llm stream http %s: %s", resp.status_code, raw[:200])
            return
        async for line in resp.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                log.warning("llm stream malformed frame: %s", data[:80])
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            choice = (obj.get("choices") or [{}])[0]
            finish_reason = choice.get("finish_reason") or finish_reason
            delta = choice.get("delta") or {}
            # 推理模型会先流 reasoning_content，单独作为思考事件推给前端
            reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
            if reasoning:
                yield "thinking", reasoning
            content = delta.get("content") or ""
            if not content:
                continue
            parts.append(content)
            chunk = extractor.feed(content)
            if chunk:
                yield "answer", chunk

    if finish_reason in ("length", "content_filter"):
        log.warning("llm stream stopped: %s", finish_reason)
        return
    try:
        data = json.loads(_strip_fence("".join(parts)))
    except Exception:
        log.warning("llm stream returned invalid json")
        return

    validated = _validate_output(data, result, known)
    if not validated:
        return
    sink["answer"], sink["sections"] = validated
    log.info("llm stream ok model=%s in=%s out=%s", settings.llm_model,
             usage.get("prompt_tokens"), usage.get("completion_tokens"))


async def stream_polish(result: dict[str, Any],
                        known: set[str] | None = None,
                        sink: dict[str, Any] | None = None):
    """流式：边收边产出 answer 增量；结束后把校验结果写进 sink。

    与 harness 的 retry boundary 一致：**首个可见字符输出前**失败可安全重试一次，
    已吐字则不再重试（否则前端会看到重复文本）。
    """
    sink = sink if sink is not None else {}
    sink.clear()
    if not settings.llm_enabled:
        return

    for attempt in range(2):
        emitted = False
        try:
            async for kind, text in _stream_once(result, known, sink):
                emitted = True
                yield kind, text
        except Exception as exc:  # 超时、断流
            log.warning("llm stream attempt %s failed: %s", attempt + 1, exc)

        if sink.get("answer"):
            return
        if emitted:
            return           # 已展示部分文本，重试会导致重复
        if attempt == 0:
            log.info("llm stream retry before first token")


async def chat_tools(messages: list[dict[str, Any]], tools: list[dict[str, Any]], *,
                     temperature: float = 0.2,
                     max_tokens: int | None = None) -> dict[str, Any]:
    """OpenAI tools 协议调用（非流式）。返回 content / tool_calls / usage / finish_reason。"""
    if not settings.llm_enabled:
        raise LLMError("未配置大模型")
    body = {
        "model": settings.llm_model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": temperature,
        "max_tokens": max_tokens or settings.llm_max_tokens,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=body,
            )
    except Exception as exc:  # 网络、超时
        raise LLMError(f"请求失败：{exc}") from exc
    if resp.status_code >= 400:
        raise LLMError(f"HTTP {resp.status_code}：{resp.text[:160]}")
    data = resp.json()
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    return {
        "content": msg.get("content") or "",
        "tool_calls": msg.get("tool_calls") or [],
        # 规划阶段的思考：deepseek-flash 每次工具调用都会带 reasoning_content
        "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
        "usage": data.get("usage") or {},
        "finish_reason": choice.get("finish_reason"),
    }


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
