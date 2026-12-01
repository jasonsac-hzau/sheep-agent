# -*- coding: utf-8 -*-
"""单例装配：进程内只加载一次图谱。"""
from __future__ import annotations

from functools import lru_cache

from .config import settings
from .diagnosis.engine import KB


@lru_cache(maxsize=1)
def get_kb() -> KB:
    return KB(settings.kb_dir)
