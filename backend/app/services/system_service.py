# -*- coding: utf-8 -*-
"""系统用例：健康检查与能力清单。"""
from __future__ import annotations

import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import settings
from ..core.enums import Role
from ..core.errors import Forbidden
from ..core.logging import log_event
from ..infra.storage import delete_upload
from ..repositories import catalog_repo
from ..runtime import get_kb

STARTED_AT = time.time()

SKILLS = [
    ("parse_case", "解析病例", "抽取症状、否定、数值与病程，产出结构化槽位", "诊断"),
    ("check_red_flags", "烈性病拦截", "小反刍兽疫/羊痘/口蹄疫/炭疽/布病的确定性前置规则", "安全"),
    ("resolve_terms", "术语对齐", "口语说法 → 图谱节点，含部位消歧与否定识别", "诊断"),
    ("resolve_route", "路由定池", "说法与症状 → 疾病组 → 疾病池", "诊断"),
    ("score", "池内打分", "边/或组/且组/组合四类单元累加，分数可解释", "诊断"),
    ("discriminate", "追问选择", "按信息增益挑选最能分开候选的那一个表现", "诊断"),
    ("get_profile", "疾病画像", "背景、病程与同池鉴别要点", "知识"),
    ("reverse_lookup", "症状反查", "节点 → 含该表现的病（按组聚合）", "知识"),
    ("finalize", "结论生成", "八段式输出 + impression 三档 + trace 落库", "输出"),
]


def readyz(db: Session) -> dict:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    kb = get_kb()
    return {
        "status": "ok" if db_ok else "degraded",
        "mysql": db_ok,                      # 兼容前端字段：业务库是否可用
        "neo4j": False,                      # 明确不使用图数据库
        "graph_database": "csv-memory",
        "disease_count": len(kb.disease_groups),
        "node_count": len(kb.nodes),
        "edge_count": sum(len(v) for v in kb.edges.values()),
        "relation_count": sum(len(v) for v in kb.rels.values()),
        "llm": settings.llm_enabled,
        "uptime_s": round(time.time() - STARTED_AT, 1),
    }


def skills() -> dict:
    items = [{"id": i, "name": n, "title": n, "description": d, "category": c}
             for i, n, d, c in SKILLS]
    return {"count": len(items), "items": items}


def clear_test_data(db: Session, user) -> dict:
    """清空会话/轮次/病历/处置/评价；仅管理员可用。"""
    if user.role != Role.ADMIN:
        raise Forbidden("仅管理员可清理测试数据")
    counts, media = catalog_repo.clear_business_data(db)
    for path in media:
        delete_upload(path)
    log_event("test_data_cleared", user_id=user.id, **counts)
    return {"ok": True, "deleted": counts, "files": len(media)}
