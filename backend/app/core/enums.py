# -*- coding: utf-8 -*-
"""枚举常量：禁止在业务代码里散落字符串字面量。"""
from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    USER = "user"
    EXPERT = "expert"
    ADMIN = "admin"


class RunMode(StrEnum):
    FAST = "A"
    STANDARD = "C"
    HARD = "B"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"


class AuditStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Stage(StrEnum):
    DIRECTION = "0"
    CANDIDATE = "1"
    CONCLUSION = "2"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SectionKey(StrEnum):
    REDFLAG = "redflag"
    CONCLUSION = "conclusion"
    EVIDENCE = "evidence"
    DIFFERENTIAL = "differential"
    PENDING = "pending"
    TREATMENT = "treatment"
    RISK = "risk"
    PROGNOSIS = "prognosis"


class ModelStatus(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    RULE = "rule"
