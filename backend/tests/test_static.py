# -*- coding: utf-8 -*-
"""静态托管路径守卫：越界必须拒绝。

运行：backend/.venv/Scripts/python.exe backend/tests/test_static.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.main import resolve_static  # noqa: E402

PASS = 0


def ok(cond: bool, msg: str) -> None:
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("  ✓", msg)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "assets").mkdir()
        (root / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
        (root / "index.html").write_text("<html></html>", encoding="utf-8")
        (root.parent / "secret.env").write_text("JWT_SECRET=x", encoding="utf-8")

        ok(resolve_static("index.html", root) == root / "index.html", "正常文件可命中")
        ok(resolve_static("assets/app.js", root) == root / "assets" / "app.js",
           "静态资源可命中")
        ok(resolve_static("../secret.env", root) is None, "上级目录被拒绝")
        ok(resolve_static("../../etc/passwd", root) is None, "多级穿越被拒绝")
        ok(resolve_static("/etc/passwd", root) is None, "绝对路径被拒绝")
        ok(resolve_static("", root) is None, "空路径返回 None")
        ok(resolve_static("missing.js", root) is None, "不存在的文件返回 None")
        ok(resolve_static("index.html", root / "nope") is None, "dist 根不存在时不命中")

    print(f"\n通过 {PASS} 项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
