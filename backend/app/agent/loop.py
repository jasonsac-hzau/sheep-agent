# -*- coding: utf-8 -*-
"""多轮工具循环：解析 → 整合 → 决策，一步一事件地推给 SSE。

与 harness 的差别：本项目输出是结构化的八段结论，所以工具只负责取事实与分数，
最后一句话仍交给 stream_polish 流式生成（红旗例外，固定话术）。
"""
from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext
from typing import Any

from ..config import settings
from ..diagnosis import pipeline
from ..llm.client import LLMError, chat_tools, model_client
from ..llm.protocol import prompt_json
from .prompts import SYSTEM_AGENT
from .schemas import TOOL_SPECS
from .tools import ToolContext, execute

TOOL_REASON = {
    "align_symptoms": "把原话对齐到图谱节点",
    "search_nodes": "在词典里找不到，改用模糊检索",
    "confirm_findings": "把确认的表现写入病例",
    "get_state": "汇总当前病例状态",
    "check_red_flags": "排查烈性病",
    "list_groups": "路由到候选疾病组",
    "score_candidates": "按图谱权值计分",
    "suggest_questions": "挑信息增益最高的追问",
    "submit_turn": "提交本轮分级",
}

Push = Callable[..., int]


def shape_reasoning(text: str) -> str:
    """按配置裁剪规划推理：summary 取首行，full 保留原文，off 丢弃。"""
    mode = (settings.llm_trace_reasoning or "full").lower()
    text = (text or "").strip()
    if mode == "off" or not text:
        return ""
    if mode == "full":
        return text
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return first[:80]


def _case_message(ctx: ToolContext, text: str) -> str:
    names = lambda xs: "、".join(xs) if xs else "无"  # noqa: E731
    return (
        f"本轮用户输入：{text}\n\n"
        f"病例状态：\n"
        f"- 第 {ctx.state.get('turn', 0)} 轮，模式 {ctx.run_mode}\n"
        f"- 已确认：{names([ctx.kb.disp(n) for n in sorted(ctx.hits)])}\n"
        f"- 已否认：{names([ctx.kb.disp(n) for n in (ctx.state.get('negated') or [])])}\n"
        f"- 未识别残片：{names(ctx.state.get('unmatched') or [])}\n"
        f"- 已问过：{names([ctx.kb.disp(n) for n in (ctx.state.get('asked') or [])])}\n"
        f"- 表单信息：{prompt_json(ctx.slots) if ctx.slots else '无'}\n\n"
        f"请从解析开始，按需调用工具，最后用 submit_turn 收尾。"
    )


def _init_turn(ctx: ToolContext, text: str) -> None:
    """把本轮原文并入状态，轮次 +1；首轮把表单命中的节点补进去。"""
    if text:
        texts = list(ctx.state.get("texts") or [])
        texts.append(text)
        ctx.state["texts"] = texts
        ctx.texts = texts
    ctx.state["turn"] = int(ctx.state.get("turn") or 0) + 1
    if ctx.state["turn"] == 1:
        for nid in pipeline.slot_hits(ctx.slots):
            hits = ctx.state.setdefault("hits", [])
            if nid not in hits:
                hits.append(nid)


def _assemble(ctx: ToolContext, trace: list[dict]) -> dict[str, Any]:
    sub = ctx.submitted or {}
    stage = int(sub.get("stage", 0))
    qid = sub.get("question_node_id") or ""
    question = next((q for q in ctx.questions if q["node_id"] == qid), None)

    if ctx.redflag:
        result = {
            "stage": 2, "redflag": ctx.redflag, "ranked": [], "pool": [], "direction": "",
            "threshold": pipeline.THRESHOLD, "advice": ctx.redflag["actions"][:3],
            "question": None, "hits": sorted(ctx.hits),
            "negated": ctx.state.get("negated") or [],
            "unmatched": ctx.state.get("unmatched") or [], "forced": True,
        }
    else:
        forced = bool(stage == 2 and ctx.ranked and ctx.ranked[0]["score"] < pipeline.THRESHOLD)
        if forced:
            ctx.ranked[0]["grade"] = "low"
        result = {
            "stage": stage, "redflag": None, "ranked": ctx.ranked,
            "pool": list(ctx.state.get("pool") or []),
            "direction": sub.get("direction", ""), "threshold": pipeline.THRESHOLD,
            "advice": ["依据不足，结论仅供参考；建议补充表现或送检"] if forced else [],
            "question": question, "hits": sorted(ctx.hits),
            "negated": ctx.state.get("negated") or [],
            "unmatched": ctx.state.get("unmatched") or [], "forced": forced,
        }
    # 润色阶段允许提到“已路由组内”的病（它们是引擎打过分、只是没进前三的鉴别项）
    groups = ctx.groups or list(ctx.state.get("pool") or [])
    allowed: list[str] = []
    for g in groups:
        if g in ctx.kb.grp_dis:
            allowed.extend(ctx.kb.grp_dis[g])
    result["allowed_diseases"] = sorted(set(allowed))[:40]
    result["agent"] = {"steps": len(trace), "reason": sub.get("reason", "")}
    return pipeline.finalize_result(result, ctx.state, trace)


async def _exec_tools(calls: list[dict], ctx: ToolContext, messages: list[dict],
                      trace: list[dict], push: Push) -> AsyncIterator[dict]:
    """顺序执行一批工具调用：逐个产出事件，并把结果回灌给模型。"""
    for call in calls:
        fn = call.get("function") or {}
        name = fn.get("name") or ""
        raw = fn.get("arguments")
        step = push(name, TOOL_REASON.get(name, "调用工具"), "", "tool")
        yield {"type": "step_start", "step": step, "action": name,
               "reason": TOOL_REASON.get(name, "调用工具"), "source": "tool",
               "ts_ms": trace[-1]["ts_ms"]}
        yield {"type": "tool_call", "tool": name, "args": str(raw)[:160]}
        t0 = time.perf_counter()
        ok, payload = execute(name, raw, ctx)
        dur = time.perf_counter() - t0
        summary = payload.get("_summary") or payload.get("error") or ""
        trace[-1].update({"summary": summary, "duration_ms": round(dur * 1000, 2),
                          "status": "ok" if ok else "error"})
        yield {"type": "tool_result", "tool": name, "summary": summary, "ok": ok}
        yield {"type": "step_end", "step": step, "duration_ms": round(dur * 1000, 2)}
        if ctx.submitted:
            return  # 同批次中提交后的工具不能再次修改已定稿的状态
        body = {k: v for k, v in payload.items() if k != "_summary"}
        messages.append({"role": "tool", "tool_call_id": call.get("id", ""),
                         "content": prompt_json(body)})


async def agent_stream(ctx: ToolContext, text: str) -> AsyncIterator[dict]:
    """跑一轮工具循环；事件边走边推，最终结果写在 ctx.result。"""
    try:
        async with model_client() if settings.llm_enabled else nullcontext() as client:
            async for event in _plan(ctx, text, client):
                yield event
    except LLMError as exc:
        ctx.error = str(exc)


async def _plan(ctx: ToolContext, text: str, client) -> AsyncIterator[dict]:
    started = time.perf_counter()
    trace: list[dict] = []
    step_no = 0
    _init_turn(ctx, text)

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_AGENT},
        {"role": "user", "content": _case_message(ctx, text)},
    ]
    nudged = False

    def push(action: str, reason: str, summary: str, source: str,
             duration: float = 0.0, **extra) -> int:
        nonlocal step_no
        step_no += 1
        trace.append({"step": step_no, "action": action, "reason": reason,
                      "summary": summary, "source": source,
                      "ts_ms": round((time.perf_counter() - started) * 1000, 2),
                      "duration_ms": round(duration, 2), **extra})
        return step_no

    for _ in range(max(1, settings.llm_agent_max_steps)):
        step = push("llm_plan", "读状态，决定下一步调用哪个工具", "规划中", "llm")
        yield {"type": "step_start", "step": step, "action": "llm_plan",
               "reason": "读状态，决定下一步调用哪个工具", "source": "llm",
               "ts_ms": trace[-1]["ts_ms"]}
        t0 = time.perf_counter()
        try:
            resp = await chat_tools(messages, TOOL_SPECS, client=client)
        except LLMError as exc:
            cost = (time.perf_counter() - t0) * 1000
            trace[-1].update({"summary": f"模型调用失败：{exc}", "status": "error",
                              "duration_ms": round(cost, 2)})
            yield {"type": "step_end", "step": step, "duration_ms": round(cost, 2)}
            ctx.error = str(exc)
            return
        cost = (time.perf_counter() - t0) * 1000
        calls = resp["tool_calls"]
        usage = resp.get("usage") or {}
        raw_reasoning = resp.get("reasoning") or ""
        thinking_mode = bool(settings.llm_agent_reasoning_effort)
        # DeepSeek 要求在本轮工具调用历史中回送原字段；不进入 SSE、日志或数据库。
        previous = {"reasoning_content": raw_reasoning} if thinking_mode else {}
        thought = "" if thinking_mode else shape_reasoning(raw_reasoning)
        if thought:
            trace[-1]["reasoning"] = thought
            yield {"type": "step_thinking", "step": step, "text": thought}

        if not calls:
            trace[-1].update({
                "summary": "未调用工具，已提示" if not nudged else "连续不调用工具",
                "status": "ok" if not nudged else "error",
                "duration_ms": round(cost, 2),
            })
            yield {"type": "step_end", "step": step, "duration_ms": round(cost, 2)}
            if nudged:
                ctx.error = "模型未调用工具"
                return
            nudged = True
            messages.append({"role": "assistant", "content": resp.get("content") or "", **previous})
            messages.append({"role": "user",
                             "content": "必须调用工具完成本轮；收尾请调用 submit_turn。"})
            continue

        tokens = usage.get("total_tokens")
        trace[-1].update({
            "summary": f"决定调用 {len(calls)} 个工具"
                       + (f"（in {usage.get('prompt_tokens')} / out {usage.get('completion_tokens')}）"
                          if usage else ""),
            "duration_ms": round(cost, 2), "tokens": tokens,
        })
        yield {"type": "step_end", "step": step, "duration_ms": round(cost, 2)}

        messages.append({"role": "assistant", "content": resp.get("content") or "",
                         "tool_calls": calls, **previous})
        async for event in _exec_tools(calls, ctx, messages, trace, push):
            yield event
        if ctx.submitted:
            break

    if not ctx.submitted:
        ctx.error = ctx.error or f"超过 {settings.llm_agent_max_steps} 步仍未收尾"
        trace.append({"step": step_no + 1, "action": "finalize", "reason": "循环终止",
                      "summary": ctx.error, "source": "rule",
                      "ts_ms": round((time.perf_counter() - started) * 1000, 2),
                      "duration_ms": 0, "status": "error"})
        return

    ctx.result = _assemble(ctx, trace)
    ctx.state["unmatched"] = ctx.result.get("unmatched") or []
