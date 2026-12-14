# -*- coding: utf-8 -*-
"""Agent 工具实现：全部是现有引擎能力的薄封装，不引入新算法。

设计要点：
  - 分数、分级、追问增益只能来自引擎（KB / discriminate），模型无法传入；
  - 写操作只有 confirm_findings 一个，且节点 ID 必须存在于图谱；
  - 任何非法调用都返回 {"ok": false, "error": ...}，由模型自行纠正。
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from ..diagnosis import discriminate, pipeline, redflags
from ..diagnosis.engine import KB
from .schemas import ARGS_MODEL

STOP_CHARS = set("的了是在有很又还就都也把被让给对从到和与或而且但如果不没这那些什么怎么起来感觉像")
# 功能词二元组不参与匹配，否则“站不起来”会和“摸起来很硬”撞车
STOP_GRAMS = {"起来", "下来", "上去", "出来", "回来", "过来", "的话",
              "这样", "那样", "感觉", "好像", "有点", "一些"}
PART_SPLIT = re.compile(r"[-/]")


class ToolError(Exception):
    """工具层可预期错误：回灌给模型，不计入系统故障。"""


@dataclass
class ToolContext:
    kb: KB
    slots: dict[str, Any]
    state: dict[str, Any]
    texts: list[str]
    run_mode: str = "C"

    ranked: list[dict[str, Any]] = field(default_factory=list)
    questions: list[dict[str, Any]] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    redflag: dict[str, Any] | None = None
    submitted: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str = ""
    char_df: Counter = field(default_factory=Counter)

    def __post_init__(self) -> None:
        for row in self.kb.nodes.values():
            if row.get("节点类型") not in ("症状", "指标"):
                continue
            hay = f'{row.get("显示名", "")}{row.get("标准性质", "")}{row.get("口语别名", "")}'
            for ch in set(hay):
                self.char_df[ch] += 1

    @property
    def hits(self) -> set[str]:
        return set(self.state.get("hits") or [])

    @property
    def full_text(self) -> str:
        return " ".join(t for t in self.texts if t)


# ---------------------------------------------------------------- 解析
def _align(ctx: ToolContext, args: dict) -> dict:
    res = ctx.kb.align(args["text"])
    merged = sorted(set(ctx.state.get("unmatched") or []) | set(res.unmatched))[:10]
    ctx.state["unmatched"] = merged
    return {
        "matched": [{"id": nid, "name": ctx.kb.disp(nid), "short": ctx.kb.short_name(nid)}
                    for nid in sorted(res.hits)],
        "negated": [{"id": nid, "name": ctx.kb.disp(nid)} for nid in sorted(res.negated)],
        "unmatched": res.unmatched,
        "_summary": f"命中 {len(res.hits)} 项，否定 {len(res.negated)} 项，残片 {len(res.unmatched)} 条",
    }


def _char_weight(ctx: ToolContext, ch: str) -> int:
    df = ctx.char_df.get(ch, 0)
    if df == 0:
        return 0
    if df <= 12:
        return 3
    if df <= 40:
        return 1
    return 0


def _search(ctx: ToolContext, args: dict) -> dict:
    query = (args.get("query") or "").strip()
    if not query:
        raise ToolError("query 不能为空")
    limit = int(args.get("limit") or 8)
    grams = {query[i:i + 2] for i in range(max(1, len(query) - 1))} - STOP_GRAMS
    chars = {c for c in query if c not in STOP_CHARS and not c.isspace()}

    scored: list[tuple[int, str]] = []
    for nid, row in ctx.kb.nodes.items():
        if row.get("节点类型") not in ("症状", "指标"):
            continue
        hay = f'{row.get("显示名", "")}|{row.get("标准性质", "")}|{row.get("口语别名", "")}'
        score = sum(5 for g in grams if g in hay)
        score += sum(_char_weight(ctx, c) for c in chars if c in hay)
        for seg in PART_SPLIT.split(row.get("标准部位", "") or ""):
            if seg and seg in query:
                score += 4
        if score >= 3:
            scored.append((score, nid))

    scored.sort(key=lambda x: (-x[0], -int(ctx.kb.nodes[x[1]].get("df覆盖疾病数") or 0), x[1]))
    out = []
    for score, nid in scored[:limit]:
        info = ctx.kb.node_display(nid)
        out.append({"id": nid, "name": info["name"], "short": info["short"],
                    "part": info["part"], "alias": info["alias"], "match": score})
    if not out:
        return {"nodes": [], "_summary": f"「{query}」在图谱里没有相近节点"}
    return {"nodes": out,
            "_summary": f"「{query}」→ {out[0]['name']}（{out[0]['match']} 分，共 {len(out)} 个）"}


def _confirm(ctx: ToolContext, args: dict) -> dict:
    hits: set[str] = set(ctx.state.get("hits") or [])
    negated: set[str] = set(ctx.state.get("negated") or [])
    ignored: list[str] = []

    def known(nid: str) -> bool:
        row = ctx.kb.nodes.get(nid)
        if not row or row.get("节点类型") not in ("症状", "指标"):
            ignored.append(nid)
            return False
        return True

    add = [n for n in (args.get("add") or []) if known(n)]
    neg = [n for n in (args.get("negate") or []) if known(n)]
    drop = set(args.get("remove") or [])
    for nid in add:
        hits.add(nid)
        negated.discard(nid)
    for nid in neg:
        negated.add(nid)
        hits.discard(nid)
    hits -= drop
    negated -= drop

    ctx.state["hits"] = sorted(hits)
    ctx.state["negated"] = sorted(negated)
    return {"hits": [ctx.kb.disp(n) for n in sorted(hits)],
            "negated": [ctx.kb.disp(n) for n in sorted(negated)],
            "ignored": ignored,
            "_summary": f"新增 {len(add)} 项，否定 {len(neg)} 项，撤销 {len(drop)} 项"}


# ---------------------------------------------------------------- 整合
def _state(ctx: ToolContext, args: dict) -> dict:
    return {
        "turn": ctx.state.get("turn", 0),
        "hits": [ctx.kb.disp(n) for n in sorted(ctx.hits)],
        "negated": [ctx.kb.disp(n) for n in sorted(ctx.state.get("negated") or [])],
        "unmatched": ctx.state.get("unmatched", []),
        "excluded_diseases": ctx.state.get("excluded") or [],
        "asked": [ctx.kb.disp(n) for n in (ctx.state.get("asked") or [])],
        "pool_size": len(ctx.state.get("pool") or []),
        "groups": ctx.groups,
        "scored": [r["disease"] for r in ctx.ranked[:5]],
        "redflag": ctx.redflag,
        "_summary": f"轮次 {ctx.state.get('turn', 0)}，命中 {len(ctx.hits)} 项",
    }


def _redflag(ctx: ToolContext, args: dict) -> dict:
    rf = redflags.check(text=ctx.full_text, slots=ctx.slots, hits=ctx.hits,
                        node_names=[ctx.kb.disp(n) for n in ctx.hits],
                        excluded=set(ctx.state.get("excluded") or []))
    if rf.hit:
        ctx.redflag = {"rule_id": rf.rule_id, "disease": rf.disease, "level": rf.level,
                       "reason": rf.reason, "actions": rf.actions, "protect": rf.protect}
        return {"hit": True, "disease": rf.disease, "reason": rf.reason,
                "actions": rf.actions, "protect": rf.protect,
                "_summary": f"命中 {rf.rule_id} {rf.disease}"}
    return {"hit": False, "_summary": "未命中烈性病规则"}


# ---------------------------------------------------------------- 决策
def _groups(ctx: ToolContext, args: dict) -> dict:
    groups, how = ctx.kb.route_groups(ctx.full_text, ctx.hits)
    ctx.groups = groups
    if groups and not ctx.state.get("pool"):
        ctx.state["pool"] = ctx.kb.pool_of_group(groups[0])
    return {"groups": [{"name": g, "diseases": len(ctx.kb.grp_dis.get(g, []))} for g in groups],
            "how": how,
            "_summary": f"{len(groups)} 个组：" + "、".join(groups[:3])}


def _score(ctx: ToolContext, args: dict) -> dict:
    group = (args.get("group") or "").strip()
    if group and group not in ctx.kb.grp_dis:
        raise ToolError(f"组「{group}」不存在，请先调 list_groups")
    if not ctx.hits:
        raise ToolError("还没有确认任何表现，先调 confirm_findings")
    top_n = int(args.get("top_n") or 5)
    groups = [group] if group else (ctx.groups or ctx.kb.route_groups(ctx.full_text, ctx.hits)[0])
    if not groups:
        groups = list(ctx.kb.grp_dis)[:3]
    ctx.groups = groups if not ctx.groups else ctx.groups
    fresh = ctx.kb.rank(groups, ctx.hits, top_n)

    if not fresh and group:
        others = [g for g in (ctx.groups or []) if g != group] or list(ctx.kb.grp_dis)[:3]
        alt = ctx.kb.rank(others, ctx.hits, top_n)
        hint = "、".join(f"{r['disease']}({r['score']:g})" for r in alt[:3]) or "换一组或先补表现"
        return {"group": group, "candidates": [], "hint": f"「{group}」组内没有命中，可改试：{hint}",
                "_summary": f"「{group}」无匹配"}

    merged = {r["disease"]: r for r in ctx.ranked}
    for r in fresh:
        if r["disease"] not in merged or r["score"] > merged[r["disease"]]["score"]:
            merged[r["disease"]] = r
    ctx.ranked = pipeline.grade_candidates(sorted(merged.values(), key=lambda r: -r["score"])[:8])
    ctx.state["pool"] = ctx.state.get("pool") or ctx.kb.pool_of_group(groups[0])

    return {
        "group": group or "、".join(groups[:3]),
        "candidates": [{
            "disease": r["disease"], "disease_id": r["disease_id"], "score": r["score"],
            "grade": r.get("grade"), "cover": round(float(r.get("cover") or 0), 2),
            "evidence": [d["name"] for d in r["detail"][:6]],
            "missing": [m["name"] for m in r["missing"][:3]],
        } for r in fresh],
        "_summary": "、".join(f"{r['disease']} {r['score']:g}" for r in fresh[:3]) or "无候选",
    }


def _questions(ctx: ToolContext, args: dict) -> dict:
    if not ctx.ranked:
        raise ToolError("还没有打分结果，先调 score_candidates")
    k = int(args.get("k") or 3)
    pool = list(ctx.state.get("pool") or [r["disease_id"] for r in ctx.ranked])
    asked = set(ctx.state.get("asked") or [])
    built = [q for q in discriminate.build(ctx.kb, pool, ctx.hits, ctx.ranked, limit=k + 2)
             if q["node_id"] not in asked][:k]
    ctx.questions = built
    if not built:
        return {"questions": [], "_summary": "没有可问的鉴别问题"}
    return {
        "questions": [{"node_id": q["node_id"], "ask": q["ask"], "why": q.get("why", ""),
                       "gain": q.get("value", 0)} for q in built],
        "_summary": f"{built[0]['ask']}（共 {len(built)} 个）",
    }


def _submit(ctx: ToolContext, args: dict) -> dict:
    stage = int(args["stage"])
    if stage not in (0, 1, 2):
        raise ToolError("stage 只能是 0 / 1 / 2")

    qid = (args.get("question_node_id") or "").strip()
    valid_ids = [q["node_id"] for q in ctx.questions]

    if ctx.redflag:
        ctx.submitted = {"stage": 2, "direction": "", "question_node_id": "",
                         "reason": "烈性病规则命中"}
        return {"accepted": True, "stage": 2, "forced": True,
                "_summary": f"红旗强制收尾：{ctx.redflag['disease']}"}

    if stage == 1:
        asked = list(ctx.state.get("asked") or [])
        if len(asked) >= pipeline.MAX_TURNS:
            raise ToolError(f"已问满 {pipeline.MAX_TURNS} 轮，不能再追问；"
                            "请给 stage=2 出结论，或 stage=0 说明信息不足")
        if valid_ids and not qid:
            raise ToolError("stage=1 必须给 question_node_id，取值来自 suggest_questions")
        if qid and qid not in valid_ids:
            raise ToolError(f"question_node_id {qid} 不在候选问题里，可选：{valid_ids}")
        # 没有任何可问项时允许无追问的候选级，避免「分数不够又不能问」的死锁
    if stage == 2:
        if not ctx.ranked:
            raise ToolError("stage=2 需要先调用 score_candidates 取得分数")
        if ctx.ranked[0]["score"] < pipeline.THRESHOLD:
            raise ToolError(f"首位仅 {ctx.ranked[0]['score']:g} 分，低于阈值 {pipeline.THRESHOLD}，"
                            "请补问一个关键表现或降为 stage=1")

    if stage == 1 and qid:
        asked = list(ctx.state.get("asked") or [])
        if qid not in asked:
            asked.append(qid)
        ctx.state["asked"] = asked
        ctx.state["last_question"] = next((q for q in ctx.questions if q["node_id"] == qid), None)

    ctx.submitted = {"stage": stage, "direction": args.get("direction", "").strip(),
                     "question_node_id": qid, "reason": args.get("reason", "").strip()}
    label = {0: "信息不足", 1: "候选级", 2: "结论级"}[stage]
    return {"accepted": True, "stage": stage, "_summary": f"stage={stage} {label}"}


IMPL = {
    "align_symptoms": _align,
    "search_nodes": _search,
    "confirm_findings": _confirm,
    "get_state": _state,
    "check_red_flags": _redflag,
    "list_groups": _groups,
    "score_candidates": _score,
    "suggest_questions": _questions,
    "submit_turn": _submit,
}


def execute(name: str, raw_args: str | dict | None, ctx: ToolContext) -> tuple[bool, dict]:
    """执行一个工具调用；返回 (是否成功, 结果)。失败信息会回灌给模型。"""
    impl = IMPL.get(name)
    if impl is None:
        return False, {"ok": False, "error": f"未知工具 {name}，可用：{', '.join(IMPL)}"}
    model = ARGS_MODEL[name]
    try:
        if isinstance(raw_args, str):
            import json
            raw = json.loads(raw_args) if raw_args.strip() else {}
        else:
            raw = raw_args or {}
        args = model.model_validate(raw).model_dump()
    except ValidationError as exc:
        detail = "; ".join(f"{e['loc'][0] if e['loc'] else '?'}: {e['msg']}" for e in exc.errors()[:3])
        return False, {"ok": False, "error": f"参数不合法（{detail}）"}
    except Exception as exc:  # JSON 解析失败
        return False, {"ok": False, "error": f"arguments 不是合法 JSON：{exc}"}

    try:
        payload = impl(ctx, args)
    except ToolError as exc:
        return False, {"ok": False, "error": str(exc)}
    return True, {**payload, "ok": True}
