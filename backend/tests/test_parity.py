# -*- coding: utf-8 -*-
"""引擎回归：与参考实现一致性 + 且/或/组合性质断言。

运行：backend/.venv/Scripts/python.exe backend/tests/test_parity.py
"""
from __future__ import annotations

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from app.diagnosis.engine import KB  # noqa: E402

KB_DIR = os.path.join(os.path.dirname(ROOT), "sheep_d", "final_csv")
REF_PATH = os.path.join(os.path.dirname(ROOT), "sheep_d", "engine", "engine.py")

PASS = FAIL = 0


def ok(cond: bool, msg: str) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("  ✗", msg)


CASES = {
    "A1": "过食精料后4小时发病，瘤胃pH值降低，口腔干燥，反刍减慢",
    "A2": "不吃，腹泻带血，精神沉郁，体温升高",
    "A3": "羊不吃不倒嚼，拉稀带血，发烧",
    "A4": "反刍减慢，反刍停止",
    "A5": "呆立离群，顶物",
    "A6": "食欲废绝，瘤胃积食，瘤胃pH值降低",
    "A7": "皮肤瘙痒、脱毛、结痂",
    "A8": "羊羔拉稀，不吃奶，没精神",
    "A9": "嘴边起泡烂了，流口水，拐腿",
}


def parity(kb: KB) -> None:
    """只校验两个不变量：对齐结果一致、给定 hits 的计分一致。

    路由是产品逻辑（本项目有意用"分数×覆盖率"混合排序改进症状兜底），
    不作为与参考实现逐字一致的约束。
    """
    if not os.path.exists(REF_PATH):
        print("· 跳过参考实现比对（未找到 engine.py）")
        return
    spec = importlib.util.spec_from_file_location("ref_engine", REF_PATH)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    rkb = ref.KB()
    checked = 0
    for name, text in CASES.items():
        h1, _ = rkb.match(text)
        a = kb.align(text)
        ok(sorted(h1) == sorted(a.hits), f"{name} 对齐一致")
        # 给定同一 hits，逐组逐病比对分数与计分单元
        for g, diseases in kb.grp_dis.items():
            for d in diseases:
                mine = kb.score(g, d, a.hits)
                theirs = rkb.score(g, d, a.hits)
                if mine["score"] == theirs[0] and mine["units"] == theirs[1]:
                    checked += 1
                else:
                    ok(False, f"{name} {g}/{d} 计分不一致：{mine['score']} vs {theirs[0]}")
    print(f"· 参考实现比对：{len(CASES)} 条病例对齐，{checked} 个(组,病)计分一致")


def properties(kb: KB) -> None:
    or_cnt = and_cnt = combo_cnt = consumed = 0
    for (g, d), rels in kb.rels.items():
        or_rels = [r for r in rels if r["逻辑"].startswith("或")]
        for r in rels:
            factors = [x for x in r["因素节点ID"].split(";") if x]
            if not factors:
                continue
            w = float(r["组合权值"] or 0)
            if r["逻辑"].startswith("或"):
                s = kb.score(g, d, set(factors))
                or_cnt += 1
                if r["关系ID"] in s["units"]:
                    ok(s["units"].get(r["关系ID"]) == w,
                       f"或组 {r['关系ID']} 权值应为 {w}")
                else:
                    # 允许的唯一例外：因素已被同权或更高权的其它或组占用（一症状一或组）
                    competing = [
                        x for x in or_rels
                        if x["关系ID"] != r["关系ID"]
                        and float(x["组合权值"] or 0) >= w
                        and set(x["因素节点ID"].split(";")) & set(factors)
                    ]
                    covered: set[str] = set()
                    for x in competing:
                        covered |= set(x["因素节点ID"].split(";"))
                    ok(set(factors) <= covered,
                       f"或组 {r['关系ID']} 全因素命中却未计分且无同权以上组占用（{g}/{d}）")
                    consumed += 1
            else:
                s_all = kb.score(g, d, set(factors))
                and_cnt += 1
                ok(r["关系ID"] in s_all["units"],
                   f"且组 {r['关系ID']} 全中应计分（{g}/{d}）")
                if len(factors) > 1:
                    s_part = kb.score(g, d, set(factors[:-1]))
                    ok(r["关系ID"] not in s_part["units"],
                       f"且组 {r['关系ID']} 部分命中不应计分（{g}/{d}）")
    for cid, c in kb.combos.items():
        if c["own"].startswith("背景") or not c["groups"] or not c["cases"]:
            continue
        g, d = next(iter(c["cases"]))
        hits = {ids[0] for ids in c["groups"].values() if ids}
        if len(hits) != len(c["groups"]):
            continue
        s = kb.score(g, d, hits)
        combo_cnt += 1
        ok("C:" + cid in s["units"], f"组合 {cid} 并存组均命中应计分（{g}/{d}）")
        for nid in hits:
            ok("E:" + nid not in s["units"], f"组合 {cid} 成员边 {nid} 应被扣回")
        ok(s["units"]["C:" + cid] == c["w"], f"组合 {cid} 权值应为 {c['w']}")
    print(f"· 性质断言：或组 {or_cnt}、且组 {and_cnt}、组合 {combo_cnt}")


if __name__ == "__main__":
    kb = KB(KB_DIR)
    print("=" * 60)
    print("引擎回归")
    print("=" * 60)
    parity(kb)
    properties(kb)
    print("-" * 60)
    print(f"通过 {PASS}，失败 {FAIL}")
    sys.exit(1 if FAIL else 0)
