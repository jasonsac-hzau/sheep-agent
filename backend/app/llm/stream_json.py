# -*- coding: utf-8 -*-
"""从流式 JSON 文本里增量取出 "answer" 字段。

模型返回的是 {"answer": "...", "sections": {...}}，不能等整个 JSON 收完再显示。
这里做一个最小状态机：定位 "answer" 的起始引号，然后逐字符解码，
遇到未转义的结束引号即停。转义序列（\\n / \\" / \\uXXXX）跨 chunk 时等待下一片。
"""
from __future__ import annotations

import re

_ESC = {
    "n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
    '"': '"', "\\": "\\", "/": "/",
}
_KEY = re.compile(r'"answer"\s*:\s*"')


class AnswerExtractor:
    """feed() 返回本次新增的可见文本；结束后继续 feed 返回空串。"""

    def __init__(self) -> None:
        self._buf = ""
        self._pos = 0
        self._state = "seek"  # seek | body | done

    @property
    def done(self) -> bool:
        return self._state == "done"

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        if self._state == "done":
            return ""

        if self._state == "seek":
            match = _KEY.search(self._buf, self._pos)
            if not match:
                # 保留尾部，防止 key 被切在两个 chunk 之间
                self._pos = max(0, len(self._buf) - 16)
                return ""
            self._pos = match.end()
            self._state = "body"

        out: list[str] = []
        buf = self._buf
        i = self._pos
        while i < len(buf):
            ch = buf[i]
            if ch == '"':
                self._state = "done"
                i += 1
                break
            if ch == "\\":
                if i + 1 >= len(buf):
                    break                      # 转义符在边界，等下一片
                esc = buf[i + 1]
                if esc == "u":
                    if i + 6 > len(buf):
                        break                  # \uXXXX 没收全
                    hexs = buf[i + 2:i + 6]
                    out.append(chr(int(hexs, 16))
                               if re.fullmatch(r"[0-9a-fA-F]{4}", hexs) else "?")
                    i += 6
                    continue
                out.append(_ESC.get(esc, esc))
                i += 2
                continue
            out.append(ch)
            i += 1

        self._pos = i
        return "".join(out)
