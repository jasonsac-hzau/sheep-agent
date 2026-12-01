# -*- coding: utf-8 -*-
"""业务域模型：用户、会话、轮次、病历、处置、处方、反馈。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64), default="")
    role: Mapped[str] = mapped_column(String(16), default="user")   # user / expert / admin
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Consultation(Base):
    __tablename__ = "consultations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sheep_id: Mapped[str] = mapped_column(String(64), default="")
    reporter_name: Mapped[str] = mapped_column(String(64), default="")
    run_mode: Mapped[str] = mapped_column(String(8), default="C")
    slots_json: Mapped[str] = mapped_column(Text, default="{}")
    state_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(16), default="active")
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Turn(Base):
    __tablename__ = "turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("consultations.id"), index=True)
    turn_no: Mapped[int] = mapped_column(Integer, default=1)
    user_text: Mapped[str] = mapped_column(Text, default="")
    ai_text: Mapped[str] = mapped_column(Text, default="")
    sections_json: Mapped[str] = mapped_column(Text, default="{}")
    impression_json: Mapped[str] = mapped_column(Text, default="null")
    trace_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (
        # 同一用户 + 同一幂等键只能落一条；key 为空时不受约束（SQLite/MySQL 允许多个 NULL）
        Index("uq_records_idem", "created_by", "idempotency_key", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    diagnosis_no: Mapped[str] = mapped_column(String(32), index=True)
    session_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    sheep_id: Mapped[str] = mapped_column(String(64), default="")
    reporter_name: Mapped[str] = mapped_column(String(64), default="")
    user_symptoms_text: Mapped[str] = mapped_column(Text, default="")
    ai_summary_diagnosis: Mapped[str] = mapped_column(Text, default="")
    ai_summary_treatment: Mapped[str] = mapped_column(Text, default="")
    ai_summary_prevention: Mapped[str] = mapped_column(Text, default="")
    symptoms_json: Mapped[str] = mapped_column(Text, default="[]")
    media_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    agent_mode: Mapped[str] = mapped_column(String(8), default="C")
    confidence: Mapped[str] = mapped_column(String(8), default="")
    # 幂等提交：客户端一次保存操作对应一个 key，重试复用同 key
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Treatment(Base):
    __tablename__ = "treatments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("records.id"), index=True)
    plan_content: Mapped[str] = mapped_column(Text, default="")
    prescription_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    treatment_status: Mapped[str] = mapped_column(String(32), default="")
    next_treatment_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    audit_status: Mapped[str] = mapped_column(String(16), default="pending")
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    category_big: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category_small: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Feedback(Base):
    __tablename__ = "feedbacks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[int] = mapped_column(Integer, index=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    accurate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
