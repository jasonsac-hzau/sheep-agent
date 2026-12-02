# -*- coding: utf-8 -*-
"""流式 JSON 提取器回归：任意切分点都必须还原出同一段文本。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.llm.stream_json import AnswerExtractor  # noqa: E402

PASS = 0
FULL = '{"answer":"瘤胃酸中毒\\n建议隔离，别喂精料","sections":{"conclusion":"x"}}'
WANT = "瘤胃酸中毒\n建议隔离，别喂精料"


def ok(cond: bool, msg: str) -> None:
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("  ✓", msg)


def collect(chunks: list[str]) -> tuple[str, bool]:
    ext = AnswerExtractor()
    out = "".join(ext.feed(c) for c in chunks)
    return out, ext.done


def main() -> int:
    ok(collect([FULL])[0] == WANT, "整段一次喂入")

    # 逐字符喂，覆盖 key、转义、结束引号所有边界
    got, done = collect(list(FULL))
    ok(got == WANT, "逐字符喂入结果一致")
    ok(done, "遇到结束引号后标记完成")

    # 在 \n 的中间切开
    idx = FULL.index("\\n")
    got, _ = collect([FULL[:idx + 1], FULL[idx + 1:]])
    ok(got == WANT, "转义序列被切开仍能还原换行")

    # answer 不在第一个字段
    other = '{"sections":{"a":"b"},"answer":"后置字段","x":1}'
    ok(collect([other])[0] == "后置字段", "answer 非首字段也能提取")

    # 带转义引号
    quote = '{"answer":"他说\\"隔离\\"","sections":{}}'
    ok(collect([quote])[0] == '他说"隔离"', "转义引号正确解码")

    # 空 answer
    ok(collect(['{"answer":"","sections":{}}']) == ("", True), "空字符串立即结束")

    # 没有 answer 字段
    ok(collect(['{"sections":{}}']) == ("", False), "无 answer 字段不输出")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
