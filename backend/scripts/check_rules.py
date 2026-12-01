# -*- coding: utf-8 -*-
"""代码守卫：分层、行数、异常、密钥。

用法：backend/.venv/Scripts/python.exe backend/scripts/check_rules.py
退出码 1 表示存在违规，可直接接入 CI / pre-commit。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

MAX_FILE_LINES = 400
MAX_FUNC_LINES = 100

# 豁免：文件 → 理由（必须有 owner 意识，不允许"临时"）
FILE_EXEMPT: dict[str, str] = {
    "diagnosis/engine.py": "图谱加载与四类计分单元，线性算法，拆分反而割裂上下文",
}

SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|api_key|apikey|token)\s*=\s*['\"][^'\"]{6,}['\"]"
)
FORBIDDEN_IN_API = ("sqlalchemy", "..models", "..db")
FORBIDDEN_IN_SERVICES = ("fastapi",)
ORM_CALL = re.compile(r"\b(select|db\.add|db\.delete)\s*\(")


class Violation:
    def __init__(self, path: Path, line: int, rule: str, detail: str):
        self.path, self.line, self.rule, self.detail = path, line, rule, detail

    def __str__(self) -> str:
        rel = self.path.relative_to(APP.parent).as_posix()
        return f"  {rel}:{self.line}  [{self.rule}] {self.detail}"


def check_file(path: Path, rel: str) -> list[Violation]:
    out: list[Violation] = []
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    is_test = "tests" in path.parts
    is_repo = "repositories" in path.parts
    is_api = rel.startswith("api/")
    is_service = rel.startswith("services/")

    if len(lines) > MAX_FILE_LINES and rel not in FILE_EXEMPT:
        out.append(Violation(path, len(lines), "R1-file-lines",
                             f"{len(lines)} 行 > {MAX_FILE_LINES}"))

    if not is_test:
        for idx, line in enumerate(lines, 1):
            if line.strip().startswith("print("):
                out.append(Violation(path, idx, "R6-print", "使用日志代替 print"))
            if SECRET_PATTERN.search(line) and "settings" not in line:
                out.append(Violation(path, idx, "R8-secret", "疑似硬编码密钥"))

    if is_api:
        for idx, line in enumerate(lines, 1):
            if line.startswith(("from ", "import ")):
                for bad in FORBIDDEN_IN_API:
                    if bad in line:
                        out.append(Violation(path, idx, "R3-layering",
                                             f"api 层禁止直连 {bad}，请走 service"))
            if "HTTPException" in line:
                out.append(Violation(path, idx, "R7-http-exception",
                                     "改用 core.errors 领域异常"))

    if is_service:
        for idx, line in enumerate(lines, 1):
            for bad in FORBIDDEN_IN_SERVICES:
                if line.startswith("from ") and bad in line:
                    out.append(Violation(path, idx, "R4-service-pure",
                                         "service 层不得依赖 Web 框架"))

    if not is_repo and not is_test:
        for idx, line in enumerate(lines, 1):
            if ORM_CALL.search(line) and not line.strip().startswith("#"):
                out.append(Violation(path, idx, "R5-orm",
                                     "只允许 repositories 层直接读写 ORM"))

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        out.append(Violation(path, exc.lineno or 0, "R0-syntax", str(exc)))
        return out

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            span = (node.end_lineno or node.lineno) - node.lineno + 1
            if span > MAX_FUNC_LINES:
                out.append(Violation(path, node.lineno, "R2-func-lines",
                                     f"{node.name} {span} 行 > {MAX_FUNC_LINES}"))
    return out


def main() -> int:
    violations: list[Violation] = []
    for path in sorted(APP.rglob("*.py")):
        rel = path.relative_to(APP).as_posix()
        violations += check_file(path, rel)

    if not violations:
        print(f"✅ 代码守卫通过：{len(list(APP.rglob('*.py')))} 个文件，0 违规")
        return 0

    print(f"❌ 发现 {len(violations)} 处违规：")
    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
