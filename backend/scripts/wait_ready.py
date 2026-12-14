# -*- coding: utf-8 -*-
"""等待服务就绪后打开浏览器。

供 start.bat / serve.bat 调用：先轮询健康检查 URL，全部正常才打开页面，
避免浏览器早于服务启动而显示"无法访问"。

用法：
    python scripts/wait_ready.py --open http://127.0.0.1:8000 http://127.0.0.1:8000/v1/readyz
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request
import webbrowser


def probe(url: str) -> bool:
    """URL 可达且状态码正常即视为就绪。"""
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return 200 <= resp.status < 400
    except (OSError, ValueError):
        return False


def wait_all(urls: list[str], timeout: float) -> bool:
    """轮询到全部 URL 就绪为止；超时返回 False。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if all(probe(url) for url in urls):
            return True
        time.sleep(0.5)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="等待服务就绪后打开浏览器")
    parser.add_argument("checks", nargs="+", help="需要轮询的健康检查 URL")
    parser.add_argument("--open", dest="page", default="", help="就绪后打开的页面")
    parser.add_argument("--timeout", type=float, default=120.0, help="超时秒数，默认 120")
    args = parser.parse_args(argv)

    if not wait_all(args.checks, args.timeout):
        print(f"[wait_ready] {args.timeout:.0f} 秒内未就绪：{args.checks}")
        return 1
    if args.page:
        webbrowser.open(args.page)
    print(f"[wait_ready] 已就绪：{args.page or args.checks[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
