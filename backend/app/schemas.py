# -*- coding: utf-8 -*-
"""请求/响应模型。字段命名对齐前端既有契约（读 camelCase、写 snake_case）。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    display_name: str | None = None


class LoginIn(BaseModel):
    username: str
    password: str


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)


class ConsultationIn(BaseModel):
    sheep_id: str = ""
    reporter_name: str = ""
    run_mode: str = "C"
    slots: dict[str, Any] = Field(default_factory=dict)


class PredictIn(BaseModel):
    session_id: int
    text: str = ""


class RecordIn(BaseModel):
    """multipart 病历字段。业务字段顺序保留旧版幂等指纹的兼容性。"""

    diagnosis_no: str
    sheep_id: str
    reporter: str
    symptoms_text: str
    diagnosis: str
    treatment: str
    prevention: str
    symptoms: str
    session_id: int
    agent_mode: str
    confidence: str


class TreatmentIn(BaseModel):
    record_id: int
    plan_content: str = ""
    prescription_id: int | None = None
    treatment_status: str = ""
    next_treatment_date: str | None = None


class TreatmentUpdateIn(BaseModel):
    id: int
    plan_content: str | None = None
    prescription_id: int | None = None
    treatment_status: str | None = None
    next_treatment_date: str | None = None


class PrescriptionIn(BaseModel):
    name: str
    content: str = ""
    category_big: str | None = None
    category_small: str | None = None


class FeedbackIn(BaseModel):
    record_id: int
    rating: float | None = None
    accurate: int | None = None
    comment: str = ""


class ExpertChatIn(BaseModel):
    question: str
    record_id: int | None = None
