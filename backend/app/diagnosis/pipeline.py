# -*- coding: utf-8 -*-
"""诊断状态机：parse → red_flag → resolve/route → score → decide → finalize。

decide 是规则判定，不是模型感觉（docs/LLM智能体项目方案.md 第三节）：
  够（top1−top2≥8 或覆盖率≥0.7 或 ≥5 个表现且分差≥5）→ 出结论
  不够且轮次 < 预算 → 问 1 个问题
  轮次用尽 → 强制出 top3，标低把握
"""
from __future__ import annotations

import time
from typing import Any

from . import discriminate, output, redflags
from .engine import KB

THRESHOLD = 15.0          # 池内最高分低于此值视为证据不足
FAST_MARGIN = 8.0         # top1 - top2
FAST_COVER = 0.7
MAX_TURNS = 3

# 表单字段 → 节点（页面上是下拉选项，语义确定，直接落节点）
SLOT_NODES = {
    "appetite": {"下降": "S0496", "废绝": "S0497"},
    "spirit": {"沉郁": "S0002", "兴奋": "S0003"},
    "feces_type": {"腹泻": "S0426", "干硬": "S0433", "带血": "S0428"},
    "rumen_motility": {"减弱": "S0397", "消失": "S0399"},
}

YES_WORDS = {"有", "是", "对", "嗯", "会", "yes", "y", "有的", "有这个"}
NO_WORDS = {"没有", "无", "没", "否", "不是", "不会", "no", "n", "没看到"}
UNSURE_WORDS = {"不确定", "不知道", "好像有", "可能", "说不好", "不清楚"}


def new_state() -> dict[str, Any]:
    return {"hits": [], "negated": [], "soft": [], "pool": [], "turn": 0,
            "asked": [], "texts": [], "unmatched": [], "last_question": None,
            "excluded": [], "diseases": []}


def slot_hits(slots: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for field, mapping in SLOT_NODES.items():
        v = slots.get(field)
        if v in mapping:
            out.add(mapping[v])
    return out


def _apply_answer(state: dict[str, Any], text: str) -> bool:
    """上一轮问了某个表现，本轮是"有/没有/不确定"这种短回答。"""
    q = state.get("last_question")
    if not q:
        return False
    t = (text or "").strip().rstrip("。！!，,")
    if len(t) > 8:
        return False
    nid = q.get("node_id")
    if not nid:
        return False
    if t in YES_WORDS:
        if nid not in state["hits"]:
            state["hits"].append(nid)
        state["negated"] = [x for x in state["negated"] if x != nid]
    elif t in NO_WORDS:
        if nid not in state["negated"]:
            state["negated"].append(nid)
        state["hits"] = [x for x in state["hits"] if x != nid]
    elif t in UNSURE_WORDS:
        if nid not in state["soft"]:
            state["soft"].append(nid)
    else:
        return False
    return True


def _merge(state: dict[str, Any], hits: set[str], negated: set[str]) -> None:
    neg = set(state["negated"])
    state["negated"] = sorted(neg | negated)
    cur = set(state["hits"]) | hits
    state["hits"] = sorted(cur - (neg | negated))


def _merge_excluded(state: dict[str, Any], align) -> None:
    """病名排除以本轮说法为准（"再次声明口蹄疫排除"要能接上前一轮）。"""
    ex = set(state.get("excluded") or [])
    for m in align.diseases:
        if m["excluded"]:
            ex.add(m["name"])
        else:
            ex.discard(m["name"])
    state["excluded"] = sorted(ex)
    if align.diseases:
        state["diseases"] = align.diseases


def _enough(ranked: list[dict[str, Any]], hits: set[str], pool: list[str]) -> bool:
    if not ranked:
        return False
    top = ranked[0]
    if top["score"] < THRESHOLD:
        return False
    if len(pool) == 1:
        return True
    margin = top["score"] - (ranked[1]["score"] if len(ranked) > 1 else 0)
    if margin >= FAST_MARGIN:
        return True
    if top.get("cover", 0) >= FAST_COVER:
        return True
    return len(hits) >= 5 and margin >= 5


def finalize_result(result: dict[str, Any], state: dict, trace: list) -> dict[str, Any]:
    """供 agent 复用的统一收尾：八段、主回答、impression、trace。"""
    return _finish(result, state, trace)


def grade_candidates(ranked: list[dict]) -> list[dict]:
    """按相对分差给候选打把握度；首位用 score/margin/cover，其余最高"中"。"""
    for i, r in enumerate(ranked):
        if i == 0:
            margin = r["score"] - (ranked[1]["score"] if len(ranked) > 1 else 0)
            r["grade"] = output.grade_of(r["score"], margin, r.get("cover", 0))
        else:
            top_score = ranked[0]["score"] or 1
            r["grade"] = "medium" if (r["score"] >= THRESHOLD and
                                      r["score"] >= top_score * 0.7) else "low"
    return ranked


def _decide(kb: KB, pool: list[str], hits: set[str], ranked: list[dict],
            state: dict, run_mode: str, full_text: str, slots: dict,
            add) -> tuple[int, dict | None, bool, str]:
    """规则判定：够就出结论，不够且还有轮次就问一个，轮次用尽强制出结论。"""
    enough = _enough(ranked, hits, pool)
    cx = discriminate.complexity(kb, slots, hits, full_text)
    budget = min(discriminate.budget(cx, run_mode), MAX_TURNS)
    turn = int(state["turn"])
    question = None

    if not ranked:
        stage = 0
    elif enough:
        stage = 2
    else:
        # 低于阈值时不硬给"结论级"：压到候选级，并允许比预算多问一轮
        low = ranked[0]["score"] < THRESHOLD
        can_ask = turn < budget or (low and turn < budget + 1)
        if can_ask:
            stage = 1
            cand = [q for q in discriminate.build(kb, pool, hits, ranked)
                    if q["node_id"] not in state["asked"]]
            if cand:
                question = cand[0]
                state["asked"].append(question["node_id"])
                state["last_question"] = question
            elif not low:
                stage = 2
        else:
            stage = 2 if not low else 1

    add("decide", "阈值判定：分差/覆盖率/轮次",
        f"stage={stage}，轮次 {turn}/{budget}，复杂度 {cx}", source="rule")
    forced = stage == 2 and not enough
    if question:
        add("discriminate", "信息增益选最能分开候选的表现", question["ask"], source="rule")
    return stage, question, forced, cx


def _redflag_result(rf, hits: set[str], state: dict, trace: list, add) -> dict[str, Any]:
    """红旗命中：不走打分，直接给应急处置。"""
    result = {
        "stage": 2,
        "redflag": {"rule_id": rf.rule_id, "disease": rf.disease, "level": rf.level,
                    "reason": rf.reason, "actions": rf.actions, "protect": rf.protect},
        "ranked": [], "pool": [], "direction": "", "threshold": THRESHOLD,
        "advice": rf.actions[:3], "question": None,
        "hits": sorted(hits), "negated": state["negated"], "unmatched": state["unmatched"],
        "excluded": state.get("excluded") or [], "forced": True,
    }
    add("finalize", "红旗优先，不走打分", rf.disease)
    return _finish(result, state, trace)


def _finish(result: dict[str, Any], state: dict, trace: list) -> dict[str, Any]:
    """统一补齐八段式、主回答、impression 与 trace。"""
    result["sections"] = output.build_sections(result)
    result["answer"] = output.build_answer(result)
    result["impression"] = output.build_impression(result)
    result["trace"] = trace
    result["state"] = state
    return result


def run_rules(kb: KB, text: str, slots: dict[str, Any], state: dict[str, Any] | None = None,
              run_mode: str = "C") -> dict[str, Any]:
    state = state or new_state()
    text = (text or "").strip()
    trace: list[dict[str, Any]] = []
    step = 0

    started = time.perf_counter()

    def add(action: str, reason: str, summary: str = "", source: str = "", **extra):
        nonlocal step
        step += 1
        trace.append({"step": step, "action": action, "reason": reason,
                      "summary": summary, "source": source,
                      "ts_ms": round((time.perf_counter() - started) * 1000, 2), **extra})

    # 1) 解析
    answered = _apply_answer(state, text)
    if text:
        state["texts"].append(text)
    state["turn"] = int(state.get("turn") or 0) + 1

    align = kb.align(text)
    _merge(state, align.hits, align.negated)
    _merge_excluded(state, align)
    if state["turn"] == 1:
        _merge(state, slot_hits(slots), set())
    add("parse_case", "抽取表现、否定、病名排除与数值",
        f"命中 {len(align.hits)} 项，否定 {len(align.negated)} 项，"
        f"排除病 {len(align.excluded)} 个，残片 {len(align.unmatched)} 条",
        source="text" if not answered else "answer")
    state["unmatched"] = sorted(set(state["unmatched"]) | set(align.unmatched))[:10]

    hits = set(state["hits"])
    full_text = " ".join(state["texts"])

    # 2) 红旗（先于一切）
    rf = redflags.check(text=full_text, slots=slots, hits=hits,
                        node_names=[kb.disp(h) for h in hits],
                        excluded=set(state["excluded"]))
    add("check_red_flags", "烈性病确定性规则，命中即终止诊断",
        f"命中 {rf.rule_id} {rf.disease}" if rf.hit else "未命中", source="rule")
    if rf.hit:
        return _redflag_result(rf, hits, state, trace, add)

    # 3) 路由 + 定池
    if state["pool"]:
        groups, how = state["pool"], "沿用首轮定池"
    else:
        groups, how = kb.route_groups(full_text, hits)
        if groups:
            state["pool"] = kb.pool_of_group(groups[0])
    pool = list(state["pool"])
    direction = ""
    if pool:
        g0 = pool[0]
        direction = kb.group_phrase.get(g0, g0)
        if len(pool) > 1:
            direction += f"（{len(pool)} 组）"
    add("resolve_route", "说法/主诉/症状 → 组 → 疾病池",
        f"{how}；池 {pool[:4]}" if pool else "未定位到组", source="graph")

    # 4) 计分
    ranked = grade_candidates(kb.rank(pool, hits, topn=5)) if pool else []
    if state["excluded"]:                # 用户明确排除的病不再进候选
        ex = set(state["excluded"])
        ranked = [r for r in ranked if r["disease"] not in ex]
    add("score", "池内四类单元累加（边/或/且/组合）",
        f"{len(ranked)} 个候选，首位 {ranked[0]['disease']} {ranked[0]['score']:g} 分" if ranked
        else "池内无命中", source="graph")

    # 5) 判定
    stage, question, forced, cx = _decide(kb, pool, hits, ranked, state, run_mode,
                                          full_text, slots, add)

    result = {
        "stage": stage,
        "redflag": None,
        "ranked": ranked,
        "pool": pool,
        "direction": direction,
        "threshold": THRESHOLD,
        "advice": [],
        "question": question,
        "hits": sorted(hits),
        "negated": state["negated"],
        "unmatched": state["unmatched"],
        "excluded": state["excluded"],
        "forced": forced,
        "complexity": cx,
    }
    if forced and ranked:
        ranked[0]["grade"] = "low"
        result["advice"] = ["依据不足，结论仅供参考；建议补充表现或送检"]
    add("finalize", "出结论并落 trace", f"stage={stage}，候选 {len(ranked)}", source="template")
    return _finish(result, state, trace)


# 兼容旧调用（回归测试与兜底链路仍用 run）
run = run_rules
