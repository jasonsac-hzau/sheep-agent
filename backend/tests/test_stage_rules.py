# -*- coding: utf-8 -*-
"""分级回归：低分不得判成"结论级"，典型病例仍能收敛到结论级。

运行：backend/.venv/Scripts/python.exe backend/tests/test_stage_rules.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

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


def main() -> int:
    kb = KB(settings.kb_dir)

    # 1) 单个弱症状：分数低于阈值，只能候选级，且第一轮应追问
    r1 = pipeline.run(kb, "就是不吃草", {})
    ok(r1["stage"] == 1, f"低分首轮为候选级（实际 {r1['stage']}）")
    ok(r1["ranked"] and r1["ranked"][0]["score"] < pipeline.THRESHOLD,
       "首位分数低于阈值")
    ok(r1["question"] is not None, "低分首轮仍会追问")

    # 2) 追问后仍无新增信息：保持候选级，不硬升结论级
    r2 = pipeline.run(kb, "没有别的了", {}, r1["state"])
    ok(r2["stage"] == 1, f"信息仍不足时保持候选级（实际 {r2['stage']}）")

    # 3) 典型病例：多轮后可到结论级
    t1 = pipeline.run(kb, "羊羔拉稀两天了，不吃奶，没精神", {})
    t2 = pipeline.run(kb, "有，舌头有点发紫", {}, t1["state"])
    t3 = pipeline.run(kb, "还在拉，越来越瘦", {}, t2["state"])
    ok(t1["stage"] <= 1, "典型病例首轮不越过候选级")
    ok(t3["stage"] == 2, f"三轮后可出结论级（实际 {t3['stage']}）")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
