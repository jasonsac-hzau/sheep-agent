# -*- coding: utf-8 -*-
"""循环执行器测试：用脚本化假模型覆盖工具调用的正确与错误路径（不联网）。

运行：backend/.venv/Scripts/python.exe backend/tests/test_agent_loop.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent import loop as loop_mod  # noqa: E402
from app.agent.tools import ToolContext  # noqa: E402
from app.config import settings  # noqa: E402
from app.diagnosis import pipeline  # noqa: E402
from app.diagnosis.engine import KB  # noqa: E402

PASS = 0
KB_ = KB(settings.kb_dir)


def ok(cond: bool, msg: str) -> None:
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("  ✓", msg)


def _call(name: str, **args):
    return {"name": name, "args": args}


def _resolve(args: dict, messages: list) -> dict:
    """@first_question：从最近一条 suggest_questions 的工具返回里取第一个 node_id。"""
    out = dict(args)
    for key, value in out.items():
        if value != "@first_question":
            continue
        for msg in reversed(messages):
            if msg.get("role") != "tool":
                continue
            try:
                data = __import__("json").loads(msg.get("content") or "{}")
            except Exception:
                continue
            qs = data.get("questions") or []
            if qs:
                out[key] = qs[0]["node_id"]
                break
    return out


def make_fake(script: list):
    """script 元素：dict(tool=..., args=...) 或 list[dict] 或 str（纯文本回复）。"""
    queue = list(script)
    state = {"i": 0}

    async def fake(messages, tools, **kw):
        idx = state["i"]
        state["i"] += 1
        if idx >= len(queue):
            raise AssertionError("脚本已用尽，模型被调用了太多次")
        item = queue[idx]
        if isinstance(item, str):
            return {"content": item, "tool_calls": [], "usage": {}, "finish_reason": "stop"}
        calls = item if isinstance(item, list) else [item]
        calls = [dict(c, args=_resolve(c.get("args") or {}, messages)) for c in calls]
        out = []
        for n, c in enumerate(calls):
            out.append({"id": f"call_{idx}_{n}", "type": "function",
                        "function": {"name": c["name"],
                                     "arguments": __import__("json").dumps(c["args"], ensure_ascii=False)}})
        return {"content": "", "tool_calls": out, "usage": {"total_tokens": 100},
                "reasoning": f"第 {idx + 1} 步：先看状态再决定",
                "finish_reason": "tool_calls"}

    return fake


async def run(script: list, text: str, state: dict | None = None, slots: dict | None = None):
    ctx = ToolContext(kb=KB_, slots=slots or {}, state=state or pipeline.new_state(), texts=[])
    loop_mod.chat_tools = make_fake(script)
    events = []
    async for ev in loop_mod.agent_stream(ctx, text):
        events.append(ev)
    return ctx, events


def main() -> int:
    print("\n[正常流程]")

    async def case_normal():
        ctx, ev = await run([
            _call("align_symptoms", text="羊羔拉稀两天了，不吃奶，没精神"),
            [{"name": "confirm_findings", "args": {"add": ["S0426"]}},
             {"name": "list_groups", "args": {}}],
            _call("score_candidates", top_n=5),
            _call("suggest_questions", k=3),
            _call("submit_turn", stage=1, direction="羔羊腹泻类",
                  question_node_id="@first_question"),
        ], "羊羔拉稀两天了，不吃奶，没精神")
        return ctx, ev

    ctx, events = asyncio.run(case_normal())
    ok(ctx.result is not None, "正常流程产出 result")
    ok(ctx.result["stage"] == 1, "stage=1 被接受")
    ok(ctx.result["question"] is not None, "追问随结果返回")
    ok(ctx.result["question"]["node_id"] in ctx.state["asked"], "追问记入 asked")
    ok(ctx.result["impression"]["stage"] == 1, "impression 已生成")
    ok(len(ctx.result["trace"]) >= 6, f"trace 记录完整（{len(ctx.result['trace'])} 步）")
    ok(any(e["type"] == "tool_call" for e in events), "SSE 有 tool_call")
    ok(any(e["type"] == "step_end" for e in events), "SSE 有 step_end")
    thinks = [e for e in events if e["type"] == "step_thinking"]
    ok(bool(thinks) and thinks[0]["text"], "SSE 有 step_thinking 且带文本")
    ok(any(s.get("reasoning") for s in ctx.result["trace"]), "推理写入 trace")

    print("\n[工具报错后自愈]")

    async def case_retry():
        return await run([
            _call("no_such_tool", x=1),
            _call("align_symptoms", text="不吃草两天了"),
            _call("confirm_findings", add=["S0497"]),
            _call("score_candidates", top_n=3),
            _call("submit_turn", stage=2, direction="食欲废绝待查"),
            _call("suggest_questions", k=2),
            _call("submit_turn", stage=1, direction="食欲废绝待查",
                  question_node_id="@first_question"),
        ], "不吃草两天了")

    ctx, events = asyncio.run(case_retry())
    ok(any(e.get("type") == "tool_result" and e.get("ok") is False for e in events), "未知工具返回错误")
    ok(ctx.result is not None, "报错后仍能收尾")
    ok(ctx.result["stage"] == 1 and ctx.result["ranked"][0]["score"] < pipeline.THRESHOLD,
       "低分时不硬给结论级")

    print("\n[参数错误]")

    async def case_badargs():
        return await run([
            _call("align_symptoms", text="拉稀"),
            _call("confirm_findings", add=["S0426"]),
            _call("score_candidates", top_n=99),
            _call("score_candidates", top_n=3),
            _call("submit_turn", stage=0, direction="信息不足"),
        ], "拉稀")

    ctx, _ = asyncio.run(case_badargs())
    ok(ctx.result is not None and ctx.result["stage"] == 0, "参数越界被拦住后模型改参数成功")

    print("\n[不调工具]")

    async def case_text_only():
        s = settings.llm_agent_max_steps
        settings.llm_agent_max_steps = 4
        try:
            return await run(["我直接回答吧", "还是不调", "就是不调"], "羊不舒服")
        finally:
            settings.llm_agent_max_steps = s

    ctx, _ = asyncio.run(case_text_only())
    ok(ctx.result is None and "未调用工具" in ctx.error, "连续不调工具则放弃并置错误")

    print("\n[stage 校验]")

    async def case_bad_stage():
        return await run([
            _call("align_symptoms", text="不吃草两天了"),
            _call("confirm_findings", add=["S0497"]),
            _call("score_candidates", top_n=3),
            _call("suggest_questions", k=2),
            _call("submit_turn", stage=1, question_node_id="S9999"),
            _call("submit_turn", stage=1, question_node_id="@first_question",
                  direction="待定"),
        ], "羊羔拉稀两天了，不吃奶，没精神")

    ctx, _ = asyncio.run(case_bad_stage())
    ok(ctx.result is not None and ctx.result["stage"] == 1, "非法追问 ID 被拒后能改对")

    print("\n[熔断]")

    async def case_overflow():
        s = settings.llm_agent_max_steps
        settings.llm_agent_max_steps = 3
        try:
            return await run([_call("get_state")] * 5, "羊不舒服")
        finally:
            settings.llm_agent_max_steps = s

    ctx, _ = asyncio.run(case_overflow())
    ok(ctx.result is None and "仍未收尾" in ctx.error, "超过步数上限终止")

    print("\n[红旗强制]")

    async def case_redflag():
        return await run([
            _call("align_symptoms", text="羊瘟，一群十几只发病，死了三只"),
            _call("confirm_findings", add=["S0497"]),
            _call("check_red_flags"),
            _call("submit_turn", stage=1, question_node_id="S0202"),
        ], "羊瘟，一群十几只发病，死了三只")

    ctx, _ = asyncio.run(case_redflag())
    ok(ctx.result["redflag"] is not None, "红旗写入结果")
    ok(ctx.result["stage"] == 2 and ctx.result["ranked"] == [], "红旗强制结论级且不打分")
    ok("12316" in ctx.result["answer"], "主回答走固定应急话术")
    ok("图谱内没有" not in ctx.result["sections"]["conclusion"], "红旗八段不再误写“图谱内没有”")

    print("\n[KI-008 回归：瘤胃摸起来很硬]")

    async def case_ki008():
        return await run([
            _call("align_symptoms", text="不吃草两天了，瘤胃摸起来很硬"),
            _call("search_nodes", query="瘤胃摸起来很硬"),
            _call("confirm_findings", add=["S0423"]),
            _call("list_groups"),
            _call("score_candidates", top_n=5),
            _call("submit_turn", stage=2, direction="瘤胃内容物停滞类"),
        ], "不吃草两天了，瘤胃摸起来很硬")

    ctx, _ = asyncio.run(case_ki008())
    ok(ctx.result["stage"] == 2, "能收敛到结论级")
    ok(ctx.result["ranked"][0]["disease"] == "瘤胃积食", f"首位={ctx.result['ranked'][0]['disease']}")
    ok("精神差" not in ctx.result["answer"], "不再误判为精神差方向")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
