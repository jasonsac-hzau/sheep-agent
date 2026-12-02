# -*- coding: utf-8 -*-
"""大模型输出守卫：只拦"候选之外的已知病名"，不误伤日常说法。

运行：backend/.venv/Scripts/python.exe backend/tests/test_llm_guard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.llm.client import _mentions_other_disease  # noqa: E402

PASS = 0


def ok(got, want, msg: str) -> None:
    global PASS
    if got != want:
        raise AssertionError(f"{msg}：期望 {want!r}，实际 {got!r}")
    PASS += 1
    print("  ✓", msg)


def main() -> int:
    known = {"球虫病", "羊沙门氏菌病", "羔羊痢疾", "羊痘", "羊快疫", "瘤胃酸中毒"}
    allowed = {"球虫病", "羊沙门氏菌病", "羔羊痢疾"}

    ok(_mentions_other_disease("更像羔羊这一类的病，能对上的有球虫病", allowed, known),
       None, "“这一类的病”不算病名")
    ok(_mentions_other_disease("球虫病、羊沙门氏菌病和羔羊痢疾都可能", allowed, known),
       None, "只提候选不拦截")
    ok(_mentions_other_disease("也可能是羊痘", allowed, known), "羊痘", "提到候选外的已知病名要拦")
    ok(_mentions_other_disease("注意羊快疫的风险", allowed, known), "羊快疫", "短病名同样能识别")
    ok(_mentions_other_disease("表现为腹泻、精神沉郁", allowed, known), None, "纯症状描述不拦截")
    ok(_mentions_other_disease("羊痘", allowed, set()), None, "无图谱病名时不做词表校验")
    ok(_mentions_other_disease("沙门氏菌病", allowed, {"沙门氏菌病"}), None,
       "作为候选名子串的病名跳过")
    # agent 链路把“已路由组内”的病名一并放行（它们是引擎打过分、没进前三的鉴别项）
    relaxed = allowed | {"瘤胃酸中毒"}
    ok(_mentions_other_disease("还需排除瘤胃酸中毒", relaxed, known), None,
       "组内鉴别病名不拦截")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
