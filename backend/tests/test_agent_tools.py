# -*- coding: utf-8 -*-
"""工具层契约测试：不联网，只验参数校验、副作用边界与返回结构。

运行：backend/.venv/Scripts/python.exe backend/tests/test_agent_tools.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent.tools import ToolContext, execute  # noqa: E402
from app.config import settings  # noqa: E402
from app.diagnosis import pipeline  # noqa: E402
from app.diagnosis.engine import KB  # noqa: E402

PASS = 0


def ok(cond: bool, msg: str) -> None:
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("  ✓", msg)


def call(ctx: ToolContext, name: str, args: dict | str | None = None):
    return execute(name, args, ctx)


def main() -> int:
    kb = KB(settings.kb_dir)
    text = "不吃草两天了，瘤胃摸起来很硬"
    ctx = ToolContext(kb=kb, slots={}, state=pipeline.new_state(), texts=[text])

    print("\n[解析]")
    good, res = call(ctx, "align_symptoms", {"text": text})
    ok(good and "matched" in res, "align_symptoms 返回 matched")
    ok(any("食欲" in m["name"] for m in res["matched"]), "能命中「不吃草」")
    ok(any("瘤胃摸起来很硬" in u for u in res["unmatched"]), "残片里保留未识别的整段")

    fragment = next(u for u in res["unmatched"] if "硬" in u)
    good, res = call(ctx, "search_nodes", {"query": fragment})
    ok(good and res["nodes"], "search_nodes 能召回节点")
    ok(res["nodes"][0]["id"] == "S0423",
       f"残片「{fragment}」首位应为 S0423，实际 {res['nodes'][0]['id']}")

    before = len(ctx.hits)
    good, res = call(ctx, "confirm_findings", {"add": ["S0423", "NOT_EXIST"]})
    ok(good and len(ctx.hits) == before + 1, "只写入存在的节点")
    ok(res["ignored"] == ["NOT_EXIST"], "非法节点被忽略并回传")

    good, res = call(ctx, "confirm_findings", {"remove": ["S0423"]})
    ok(good and "S0423" not in ctx.hits, "remove 能撤销")
    call(ctx, "confirm_findings", {"add": ["S0423"]})

    print("\n[整合]")
    good, res = call(ctx, "get_state")
    ok(good and res["turn"] == 0 and res["hits"], "get_state 反映当前状态")

    good, res = call(ctx, "check_red_flags")
    ok(good and res["hit"] is False, "普通病例不误报红旗")

    good, res = call(ctx, "list_groups")
    ok(good and res["groups"], "list_groups 能给出候选组")

    print("\n[决策]")
    groups = [g["name"] for g in res["groups"]]
    good, res = call(ctx, "score_candidates", {"top_n": 5})
    ok(good and res["candidates"], "留空 group 时跨组打分")
    ok(all("score" in c for c in res["candidates"]), "候选带分数")
    ok(ctx.ranked and ctx.ranked[0]["score"] > 0, "分数写入上下文")
    ok(ctx.ranked[0].get("grade") in ("high", "medium", "low"), "候选带把握度")

    bad, res = call(ctx, "score_candidates", {"group": "不存在的组"})
    ok(not bad and "不存在" in res["error"], "非法组名被拒绝")

    good, res = call(ctx, "score_candidates", {"group": groups[0], "top_n": 3})
    ok(good and ("hint" in res or res["candidates"]), "指定组无命中时给出改试提示")

    ok(ctx.ranked[0]["score"] >= pipeline.THRESHOLD, "本位病例已到阈值（追问应来自多候选场景）")

    ctx3 = ToolContext(kb=kb, slots={}, state=pipeline.new_state(),
                       texts=["羊羔拉稀两天了，不吃奶，没精神"])
    _, ali = call(ctx3, "align_symptoms", {"text": ctx3.texts[0]})
    call(ctx3, "confirm_findings", {"add": [m["id"] for m in ali["matched"]]})
    call(ctx3, "list_groups", {})
    call(ctx3, "score_candidates", {"top_n": 5})
    good, res = call(ctx3, "suggest_questions", {"k": 3})
    ok(good and res["questions"], "多候选场景能给出追问")
    qid = res["questions"][0]["node_id"]
    ok(qid not in (ctx3.state.get("asked") or []), "追问未被问过")
    ctx.state["asked"] = []
    ctx.questions = ctx3.questions

    print("\n[收尾校验]")
    bad, res = call(ctx, "submit_turn", {"stage": 1, "question_node_id": "S9999"})
    ok(not bad and "不在候选问题里" in res["error"], "stage=1 非法问题 ID 被拒绝")

    low = ctx.ranked[0]["score"] < pipeline.THRESHOLD
    bad, res = call(ctx, "submit_turn", {"stage": 2, "direction": "测试"})
    ok((not bad) == low, "stage=2 阈值校验与引擎一致")

    good, res = call(ctx, "submit_turn", {"stage": 1, "direction": "瘤胃内容物停滞类",
                                          "question_node_id": qid})
    ok(good and ctx.submitted["stage"] == 1, "合法 stage=1 被接受")
    ok(qid in ctx.state["asked"], "追问记入 asked")

    print("\n[容错]")
    bad, res = call(ctx, "no_such_tool", {})
    ok(not bad and "未知工具" in res["error"], "未知工具回错误")
    bad, res = call(ctx, "score_candidates", "{bad json")
    ok(not bad and "JSON" in res["error"], "坏 JSON 回错误")
    bad, res = call(ctx, "score_candidates", {"group": groups[0], "top_n": 99})
    ok(not bad and "参数不合法" in res["error"], "越界参数被 Pydantic 拦住")

    print("\n[红旗强制]")
    ctx2 = ToolContext(kb=kb, slots={}, state=pipeline.new_state(),
                       texts=["羊瘟，一群十几只发病，死了三只"])
    call(ctx2, "check_red_flags")
    good, res = call(ctx2, "submit_turn", {"stage": 1, "question_node_id": "S0423"})
    ok(good and res["stage"] == 2 and res.get("forced"), "红旗命中时强制 stage=2")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
