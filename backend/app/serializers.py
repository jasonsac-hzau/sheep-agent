# -*- coding: utf-8 -*-
"""ORM → 契约字典的唯一出口。

读接口沿用前端既有 camelCase（专家台），其余用 snake_case；两套风格是历史契约，
在这里集中转换，禁止在路由里手拼字段。
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC
from typing import Any

from .models import Consultation, Prescription, Record, Treatment, Turn


def loads(text: str | None, default: Any) -> Any:
    try:
        return json.loads(text or "")
    except Exception:
        return default


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def fmt_time(dt) -> str:
    """数据库存 UTC（SQLite CURRENT_TIMESTAMP），输出统一转本地时区。"""
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def session_summary(c: Consultation) -> dict[str, Any]:
    return {
        "id": c.id,
        "session_no": c.session_no,
        "sheep_id": c.sheep_id,
        "created_by_name": c.reporter_name,
        "turn_count": c.turn_count,
        "status": c.status,
        "run_mode": c.run_mode,
        "stage": c.stage,
        "started_at": fmt_time(c.started_at),
        "ended_at": fmt_time(c.ended_at),
    }


def turn_item(t: Turn) -> dict[str, Any]:
    return {
        "turn_no": t.turn_no,
        "user_text": t.user_text,
        "ai_text": t.ai_text,
        "sections": loads(t.sections_json, {}),
        "impression": loads(t.impression_json, None),
        # 每轮自己的步骤轨迹：刷新后可在气泡内还原思考过程
        "trace": loads(t.trace_json, []),
        "created_at": fmt_time(t.created_at),
    }


def record_summary(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "sheepId": row["sheep_id"], "diagnosisNo": row["diagnosis_no"],
        "aiSummaryDiagnosis": row["ai_summary_diagnosis"], "createdAt": fmt_time(row["created_at"]),
        "treatmentCount": row["treatment_count"], "agentMode": row["agent_mode"],
        "rating": row["rating"],
    }


def record_item(r: Record) -> dict[str, Any]:
    return {
        "id": r.id,
        "diagnosisNo": r.diagnosis_no,
        "sheepId": r.sheep_id,
        "reporterName": r.reporter_name,
        "userSymptomsText": r.user_symptoms_text,
        "aiSummaryDiagnosis": r.ai_summary_diagnosis,
        "aiSummaryTreatment": r.ai_summary_treatment,
        "aiSummaryPrevention": r.ai_summary_prevention,
        "symptoms": loads(r.symptoms_json, []),
        "media": loads(r.media_json, []),
        "status": r.status,
        "agentMode": r.agent_mode,
        "confidence": r.confidence,
        "createdAt": fmt_time(r.created_at),
        "sessionId": r.session_id,
    }


def treatment_item(t: Treatment, prescription_name: str = "") -> dict[str, Any]:
    return {
        "id": t.id,
        "planContent": t.plan_content,
        "prescriptionId": t.prescription_id,
        "prescriptionName": prescription_name,
        "treatmentStatus": t.treatment_status,
        "nextTreatmentDate": t.next_treatment_date,
        "status": t.status,
        "auditStatus": t.audit_status,
        "createdAt": fmt_time(t.created_at),
    }


def prescription_item(p: Prescription) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "content": p.content,
        "category_big": p.category_big,
        "category_small": p.category_small,
    }
