# -*- coding: utf-8 -*-
"""问诊路由：SSE 帧格式在这里，业务在 diagnosis_service。"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..core.guards import CurrentUser, DbSession
from ..schemas import PredictIn
from ..services import diagnosis_service

router = APIRouter(prefix="/v1/predict", tags=["predict"])
log = logging.getLogger("app.predict")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _trace_events(trace: list[dict]) -> AsyncIterator[str]:
    yield _sse({"type": "thinking_start"})
    yield _sse({"type": "thinking", "text": "读取图谱索引…"})
    for step in trace:
        yield _sse({"type": "step_start", "step": step["step"], "action": step["action"],
                    "reason": step["reason"], "source": step.get("source", "")})
        yield _sse({"type": "tool_call", "tool": step["action"]})
        yield _sse({"type": "tool_result", "tool": step["action"],
                    "summary": step.get("summary", "")})
    yield _sse({"type": "thinking", "text": "生成结论…"})
    yield _sse({"type": "thinking_end"})


async def _answer_events(events: AsyncIterator[dict]) -> AsyncIterator[str]:
    """把 service 的 delta/done 转成 SSE 帧；delta 是模型真增量。"""
    yield _sse({"type": "answer_start"})
    done: dict | None = None
    async for event in events:
        if event.get("type") == "done":
            done = {k: v for k, v in event.items() if k != "type"}
        else:
            yield _sse({"type": "answer_delta", "text": event.get("text", "")})
    yield _sse({"type": "answer_end"})
    if done:
        yield _sse({"type": "done", **done})


@router.post("/")
async def predict(body: PredictIn, user: CurrentUser, db: DbSession):
    return await diagnosis_service.run_once(db, user, body.session_id, body.text)


@router.post("/stream")
async def predict_stream(body: PredictIn, user: CurrentUser, db: DbSession):
    execution = diagnosis_service.begin(db, user, body.session_id, body.text)

    async def gen() -> AsyncIterator[str]:
        async for chunk in _trace_events(execution.result["trace"]):
            yield chunk
        redflag = execution.result.get("redflag")
        if redflag:
            yield _sse({"type": "notice",
                        "text": f"⚠️ 命中烈性病风险：{redflag['disease']}，已切换应急处置流程"})
        events = diagnosis_service.stream_complete(db, execution, body.text)
        try:
            async for chunk in _answer_events(events):
                yield chunk
        except Exception:  # 流中断也要给前端一个收尾，避免气泡一直转圈
            log.exception("stream turn failed")
            result = execution.result
            yield _sse({"type": "answer_end"})
            yield _sse({"type": "done",
                        "answer": result["answer"],
                        "impression": result["impression"],
                        "sections": result["sections"],
                        "model_status": "degraded",
                        "model_hint": "生成中断",
                        "redflag": result.get("redflag"),
                        "stage": result["stage"]})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.get("/history/{session_id}")
def history(session_id: int, user: CurrentUser, db: DbSession):
    from ..services import consultation_service
    data = consultation_service.detail(db, user, session_id)
    return {"items": [{"turn_no": t["turn_no"], "user_text": t["user_text"],
                       "ai_text": t["ai_text"]} for t in data["turns"]]}
