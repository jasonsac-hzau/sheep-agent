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

log = logging.getLogger("llm")

SYSTEM = """你是羊病接诊医生的语言层助手。你只负责把结构化诊断结果说成养殖户能听懂的话。

规则：
1. 只能使用输入里 candidates 列出的疾病名，不得引入任何其他病名，不得编造分数。
2. 主回答不超过 3 句话。结论必须写明"不是确诊"。
3. 只输出 JSON：{"answer": "...", "sections": {"conclusion": "...", ...}}
4. sections 的键固定为：redflag, conclusion, evidence, differential, pending, treatment, risk, prognosis；没有内容的键留空字符串。
5. 不给任何用药剂量；涉及布病、口疮、炭疽时单列人员防护。
6. 用词口语化，避免"反刍停止"这类术语时补一句大白话（如"不倒嚼"）。
7. 每个 section 不超过 60 字，只写要点不展开；总输出控制在 500 字以内。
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


async def polish(result: dict[str, Any],
                 known: set[str] | None = None) -> tuple[str, dict[str, str]] | None:
    """返回 (answer, sections)；任何失败都返回 None，由调用方走模板。

    known：图谱内的全部病名，用于判断模型是否提到了候选之外的病。
    """
    if not settings.llm_enabled:
        return None
    body = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(_payload(result), ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "max_tokens": settings.llm_max_tokens,
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=body,
            )
        if resp.status_code >= 400:
            log.warning("llm http %s: %s", resp.status_code, resp.text[:200])
            return None
        body_json = resp.json()
        choice = body_json["choices"][0]
        if choice.get("finish_reason") == "length":
            log.warning("llm truncated at max_tokens=%s", settings.llm_max_tokens)
            return None
        content = choice["message"]["content"]
        data = json.loads(_strip_fence(content))
    except Exception as exc:  # 超时、网络、解析
        log.warning("llm failed: %s", exc)
        return None

    answer = str(data.get("answer") or "").strip()
    sections = data.get("sections") or {}
    if not answer or not isinstance(sections, dict):
        return None

    # 兜底校验：sections + answer 里不得出现候选之外的已知病名
    allowed = {r["disease"] for r in (result.get("ranked") or [])[:3]}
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

    usage = body_json.get("usage") or {}
    log.info("llm ok model=%s in=%s out=%s", settings.llm_model,
             usage.get("prompt_tokens"), usage.get("completion_tokens"))
    clean = {k: str(sections.get(k) or "") for k in SECTION_KEYS}
    return answer[:600], clean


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
