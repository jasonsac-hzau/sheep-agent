# -*- coding: utf-8 -*-
"""增量提取 JSON answer。只保留可能跨片段的键、转义符或 UTF-16 代理对。"""
from __future__ import annotations

import re

_ESC = {
    "n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
    '"': '"', "\\": "\\", "/": "/",
}
_KEY = re.compile(r'"answer"\s*:\s*"')
_HEX = re.compile(r"[0-9a-fA-F]{4}")


def _unicode(buf: str, i: int) -> tuple[str, int] | None:
    """解码一个 Unicode 字符；转义尚未完整时留给下一片。"""
    if i + 6 > len(buf):
        return None
    if not _HEX.fullmatch(buf, i + 2, i + 6):
        return "\ufffd", 6
    code = int(buf[i + 2:i + 6], 16)
    if 0xD800 <= code <= 0xDBFF:
        if i + 12 > len(buf) and "\\u".startswith(buf[i + 6:i + 8]):
            return None
        if buf.startswith("\\u", i + 6) and _HEX.fullmatch(buf, i + 8, i + 12):
            low = int(buf[i + 8:i + 12], 16)
            if 0xDC00 <= low <= 0xDFFF:
                return chr(0x10000 + (code - 0xD800) * 1024 + low - 0xDC00), 12
        return "\ufffd", 6
    return ("\ufffd" if 0xDC00 <= code <= 0xDFFF else chr(code)), 6


class AnswerExtractor:
    """feed() 返回本次新增的可见文本；结束后不再收集 sections 等后续数据。"""

    def __init__(self) -> None:
        self._buf = ""
        self._state = "seek"

    @property
    def done(self) -> bool:
        return self._state == "done"

    def feed(self, chunk: str) -> str:
        if self.done:
            return ""
        buf = self._buf + chunk
        self._buf = ""
        i = 0
        if self._state == "seek":
            match = _KEY.search(buf)
            if not match:
                self._buf = buf[-16:]
                return ""
            i = match.end()
            self._state = "body"

        out: list[str] = []
        while i < len(buf):
            ch = buf[i]
            if ch == '"':
                self._state = "done"
                return "".join(out)
            if ch != "\\":
                out.append(ch)
                i += 1
                continue
            if i + 1 >= len(buf):
                break
            esc = buf[i + 1]
            if esc == "u":
                decoded = _unicode(buf, i)
                if decoded is None:
                    break
                char, width = decoded
                out.append(char)
                i += width
            else:
                out.append(_ESC.get(esc, esc))
                i += 2

        self._buf = buf[i:]
        return "".join(out)
