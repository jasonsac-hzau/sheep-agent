# -*- coding: utf-8 -*-
"""追问选择：在候选池内找"最能分开它们"的那一个表现。

打分公式（docs/智能体接入方案.md 第六节）：
    score(s) = Σ_{d∈候选} w(d,s) × (1 − 组内df(s)/|池|)

工程上加两项约束：
  1. 平衡度：优先选能把候选池"对半分"的表现（k 与 K−k 接近），否则问了也砍不掉候选；
  2. 可问性：优先有口语别名的节点，避免问出"瘤胃蠕动音是否减弱"这种养殖户答不上的话。
"""
from __future__ import annotations

from typing import Any

from .engine import KB

# 问不出来的表现：需要器械或剖检
UNASKABLE_PARTS = ("病理", "剖检")
UNASKABLE_WORDS = ("pH", "听诊", "叩诊", "镜检", "活检", "培养", "涂片")

MAX_QUESTIONS = 3

# 生僻术语 → 养殖户说法
PHRASE_OVERRIDE = {
    "S0202": "舌头发紫",     # 五官-舌｜蓝色（蓝色绀）
}


def _ask_text(kb: KB, nid: str) -> str | None:
    if nid in PHRASE_OVERRIDE:
        return PHRASE_OVERRIDE[nid]
    r = kb.nodes.get(nid, {})
    alias = (r.get("口语别名") or "").strip()
    if alias:
        cand = [a.strip() for a in alias.replace("；", "/").replace("、", "/").split("/") if a.strip()]
        cand = [a for a in cand if 2 <= len(a) <= 8 and "℃" not in a]
        if cand:
            return min(cand, key=len)
    short = kb.short_name(nid)
    # 两字以内的性质名（"蓝色""肿胀"）问出来没头没尾，直接弃用
    return short if len(short) >= 3 else None


def _askable(kb: KB, nid: str) -> bool:
    r = kb.nodes.get(nid, {})
    if r.get("节点类型") != "症状":
        return False
    name = kb.disp(nid)
    if any(p in name for p in UNASKABLE_PARTS):
        return False
    if any(w in name for w in UNASKABLE_WORDS):
        return False
    return _ask_text(kb, nid) is not None


def build(kb: KB, pool: list[str], hits: set[str], ranked: list[dict[str, Any]],
          limit: int = MAX_QUESTIONS) -> list[dict[str, Any]]:
    """返回最多 limit 个追问，第 1 个是建议立刻问的。"""
    cands = ranked[:5]
    if not cands:
        return []
    # 只有一个候选：没有"区分"可言，改为补它的高权缺失项，提高覆盖率
    if len(cands) == 1:
        single = cands[0]
        for m in single.get("missing", []):
            text = _ask_text(kb, m["node"])
            if not text:
                continue
            after = kb.score(single["group"], single["disease"], hits | {m["node"]})["score"]
            return [{
                "node_id": m["node"], "node_name": kb.disp(m["node"]), "text": text,
                "ask": f"有没有{text}？", "options": ["有", "没有", "不确定"],
                "why": f"确认这一条能把{single['disease']}的证据补到 {after:g} 分",
                "if_yes": [{"disease": single["disease"], "disease_id": single["disease_id"],
                            "before": single["score"], "after": after,
                            "delta": round(after - single["score"], 1)}],
                "if_no_weaker": [], "value": 0.0,
            }]
        return []
    pool_size = max(len(pool), 1)
    cand_keys = [(c["group"], c["disease"]) for c in cands]

    # 候选集内每个节点的 出现病数 / 平均权值
    df: dict[str, int] = {}
    wsum: dict[str, float] = {}
    for g, d in cand_keys:
        seen = set()
        for e in kb.edges[(g, d)]:
            if e["边类型"] not in ("症状", "指标"):
                continue
            nid = e["节点ID"]
            if nid in seen:
                continue
            seen.add(nid)
            df[nid] = df.get(nid, 0) + 1
            wsum[nid] = wsum.get(nid, 0.0) + float(e["权值"] or 0)

    K = len(cands)
    scored: list[tuple[float, str]] = []
    for nid in df:
        if nid in hits or not _askable(kb, nid):
            continue
        k = df[nid]
        if k == 0 or k == K:
            continue                      # 全有或全无，问了不区分
        balance = (k * (K - k)) / (K * K)  # 越接近对半越大
        avg_w = wsum[nid] / k
        specificity = 1 - df[nid] / pool_size
        # 权值开方压一压：避免"权重 35 但极罕见"的节点把常见问题挤掉
        value = (avg_w ** 0.6) * (0.4 + balance) * (0.5 + specificity)
        if (kb.nodes.get(nid, {}).get("口语别名") or "").strip():
            value *= 1.15
        scored.append((value, nid))
    scored.sort(reverse=True)

    out: list[dict[str, Any]] = []
    used_forms: set[str] = set()
    for value, nid in scored:
        if len(out) >= limit:
            break
        text = _ask_text(kb, nid)
        if not text or text in used_forms:
            continue
        used_forms.add(text)

        yes_delta = []
        for c in cands:
            before = c["score"]
            after = kb.score(c["group"], c["disease"], hits | {nid})["score"]
            if after != before:
                yes_delta.append({
                    "disease": c["disease"], "disease_id": c["disease_id"],
                    "before": before, "after": after, "delta": round(after - before, 1),
                })
        yes_delta.sort(key=lambda x: -x["delta"])
        lacks = [c["disease"] for c in cands if df.get(nid, 0) and
                 all(e["节点ID"] != nid for e in kb.edges[(c["group"], c["disease"])])]

        out.append({
            "node_id": nid,
            "node_name": kb.disp(nid),
            "text": text,
            "ask": f"有没有{text}？",
            "options": ["有", "没有", "不确定"],
            "why": f"{df[nid]}/{K} 个候选病会出现这个表现，答是或否都能缩小范围",
            "if_yes": yes_delta,
            "if_no_weaker": lacks[:3],
            "value": round(value, 2),
        })
    return out


def complexity(kb: KB, slots: dict[str, Any], hits: set[str], text: str) -> str:
    """两档复杂度，不额外发 LLM 请求（docs: 并入 parse_case）。"""
    systems = set()
    for nid in hits:
        part = (kb.nodes.get(nid, {}) or {}).get("标准部位", "")
        if part:
            systems.add(part.split("-")[0])
    onset = int(slots.get("onset_count") or 0)
    if onset >= 3 or any(k in (text or "") for k in ("死亡", "死了", "猝死")):
        return "complex"
    if len(systems) >= 2:
        return "complex"
    if len(hits) >= 6:
        return "complex"
    return "simple"


def budget(complexity_level: str, run_mode: str = "C") -> int:
    base = 1 if complexity_level == "simple" else 3
    if run_mode == "B":          # 疑难病例：多给 2 轮，但上限仍是 5
        base = min(base + 2, 5)
    elif run_mode == "A":        # 工作流：严格按 SOP，不多问
        base = min(base, 2)
    return base
