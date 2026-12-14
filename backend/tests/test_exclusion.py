# -*- coding: utf-8 -*-
"""病名排除回归：说"排除/不考虑"的病不能被当阳性报红旗或进候选。

对应缺陷：
  1. 用户说"排除口蹄疫"，DIRECT 词表命中病名即报 RF03（不看否定）
  2. "排除 A、B、C"这种并列只识别第一个；整句还会落进"未识别残片"

运行：backend/.venv/Scripts/python.exe backend/tests/test_exclusion.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.diagnosis import pipeline, redflags  # noqa: E402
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

    print("[红旗：病名否定识别]")
    for text, expect in [
        ("排除口蹄疫", False),
        ("不考虑口蹄疫", False),
        ("没有口蹄疫", False),
        ("口蹄疫排除", False),
        ("再次声明口蹄疫排除", False),
        ("羊快疫、羊肠毒血症、口蹄疫都排除", False),
        ("不排除口蹄疫", True),          # 双重否定 = 仍在怀疑
        ("不能排除口蹄疫", True),
        ("口蹄疫", True),
        ("非常像口蹄疫", True),
        ("口蹄疫排除，但另一只羊疑似口蹄疫", True),
        ("不是口蹄疫，是羊痘", True),
    ]:
        rf = redflags.check(text=text)
        ok(rf.hit is expect, f"「{text}」红旗={rf.hit}（期望 {expect}）")

    print("[对齐：并列排除要全识别]")
    a = kb.align("羊快疫、羊肠毒血症、口蹄疫都排除")
    ok(a.excluded == {"羊快疫", "羊肠毒血症", "口蹄疫"},
       f"并列排除全部识别（实际 {sorted(a.excluded)}）")
    ok(a.unmatched == [], f"整句不再是残片（实际 {a.unmatched}）")
    a = kb.align("排除羊肠毒血症（15分）、狂犬病（10分）、有机磷中毒")
    ok({"羊肠毒血症", "狂犬病", "有机磷中毒"} <= a.excluded,
       f"括号括注不影响并列排除（实际 {sorted(a.excluded)}）")
    a = kb.align("口蹄疫排除、羊痘疑似")
    ok(a.excluded == {"口蹄疫"}, f"疑似项不继承排除（实际 {sorted(a.excluded)}）")

    print("[会话：跨轮排除生效且不误伤]")
    st = pipeline.new_state()
    r = pipeline.run(kb, "排除口蹄疫", {}, st)
    ok(r["redflag"] is None, "首次说排除后不报红旗")
    ok("口蹄疫" in r["excluded"], "排除病写入状态")
    r = pipeline.run(kb, "再次声明口蹄疫排除", {}, r["state"])
    ok(r["redflag"] is None, "再次声明排除仍不报红旗")
    r = pipeline.run(kb, "口蹄疫排除，嘴里有水疱、蹄部有烂斑、流涎", {}, r["state"])
    ok(r["redflag"] is not None and r["redflag"]["disease"] == "口蹄疫",
       "三联征齐全时仍报红旗（证据优先，不静默压制）")
    ok("复核" in r["redflag"]["reason"], "理由里点明与用户排除的冲突")

    st = pipeline.new_state()
    r = pipeline.run(kb, "排除口蹄疫", {}, st)
    r = pipeline.run(kb, "现在怀疑口蹄疫了", {}, r["state"])
    ok(r["redflag"] is not None, "重新怀疑后红旗恢复")

    print(f"通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as e:
        print("❌", e)
        sys.exit(1)
