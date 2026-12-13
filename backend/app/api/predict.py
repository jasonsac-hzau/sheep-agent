# -*- coding: utf-8 -*-
"""问诊路由：SSE 帧格式与步骤编排在这里，业务在 diagnosis_service。

agent 路径的步骤是边跑边推的；rules 路径沿用一次性推 trace 的方式。
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..agent.loop import agent_stream
from ..core.guards import CurrentUser, DbSession
from ..schemas import PredictIn
from ..services import diagnosis_service

router = APIRouter(prefix="/v1/predict", tags=["predict"])
log = logging.getLogger("app.predict")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _step_duration(trace: list[dict], index: int) -> float:
    """当前步骤耗时 = 下一步时间戳 - 本步时间戳；最后一步用自带的 duration_ms。"""
    if index + 1 < len(trace):
        return round(max(0.0, trace[index + 1].get("ts_ms", 0) - trace[index].get("ts_ms", 0)), 2)
    return round(float(trace[index].get("duration_ms") or 0), 2)


async def _trace_events(trace: list[dict]) -> AsyncIterator[str]:
    yield _sse({"type": "thinking_start"})
    yield _sse({"type": "thinking", "text": "读取图谱索引…"})
    for index, step in enumerate(trace):
        yield _sse({"type": "step_start", "step": step["step"], "action": step["action"],
                    "reason": step["reason"], "source": step.get("source", ""),
                    "ts_ms": step.get("ts_ms", 0)})
        yield _sse({"type": "tool_call", "tool": step["action"]})
        yield _sse({"type": "tool_result", "tool": step["action"],
                    "summary": step.get("summary", "")})
        yield _sse({"type": "step_end", "step": step["step"],
                    "duration_ms": _step_duration(trace, index)})
    yield _sse({"type": "thinking", "text": "生成结论…"})
    yield _sse({"type": "thinking_end"})


@router.post("/")
async def predict(body: PredictIn, user: CurrentUser, db: DbSession):
    return await diagnosis_service.run_once(db, user, body.session_id, body.text)


@router.post("/stream")
async def predict_stream(body: PredictIn, user: CurrentUser, db: DbSession):
    plan = diagnosis_service.prepare(db, user, body.session_id, body.text)

    async def gen() -> AsyncIterator[str]:
        result = plan.rule_result

        if plan.use_agent:
            ctx = diagnosis_service.new_context(plan)
            async for ev in agent_stream(ctx, plan.text):
                yield _sse(ev)
            if ctx.result:
                result = ctx.result
            else:
                reason = ctx.error or "模型未给出结论"
                yield _sse({"type": "notice", "text": f"模型调度未完成（{reason}），已回退规则引擎"})
                result = diagnosis_service.fallback(plan, reason)
        else:
            async for chunk in _trace_events(plan.rule_result["trace"]):
                yield chunk

        redflag = result.get("redflag")
        if redflag:
            yield _sse({"type": "notice",
                        "text": f"⚠️ 命中烈性病风险：{redflag['disease']}，已切换应急处置流程"})

        # 模型表达单独作为一步，让用户看到这段真实耗时
        use_llm = diagnosis_service.template_status(plan, result) is None
        llm_step = len(result["trace"]) + 1
        llm_started = None
        if use_llm:
            llm_started = time.perf_counter()
            yield _sse({"type": "step_start", "step": llm_step, "action": "llm_polish",
                        "reason": "把结构化结论转成养殖户能听懂的话", "source": "llm",
                        "ts_ms": 0})
            yield _sse({"type": "tool_call", "tool": "llm_polish"})

        yield _sse({"type": "answer_start"})
        done: dict | None = None
        emitted = 0
        try:
            async for event in diagnosis_service.stream_answer(db, plan, result):
                if event.get("type") == "done":
                    done = event
                elif event.get("type") == "thinking":
                    yield _sse({"type": "thinking_delta", "text": event.get("text", "")})
                else:
                    emitted += len(event.get("text", ""))
                    yield _sse({"type": "answer_delta", "text": event.get("text", "")})
        except Exception:  # 流中断也要给前端一个收尾，避免气泡一直转圈
            log.exception("stream turn failed")
            done = {"type": "done", "answer": result["answer"],
                    "impression": result["impression"], "sections": result["sections"],
                    "model_status": "degraded", "model_hint": "生成中断",
                    "redflag": result.get("redflag"), "stage": result["stage"]}
        yield _sse({"type": "answer_end"})

        if llm_started is not None:
            cost = round((time.perf_counter() - llm_started) * 1000)
            ok = bool(done and done.get("model_status") == "ok")
            yield _sse({"type": "tool_result", "tool": "llm_polish", "ok": ok,
                        "summary": f"输出 {emitted} 字" if ok else "回退模板"})
            yield _sse({"type": "step_end", "step": llm_step, "duration_ms": cost})

        if done:
            payload = {k: v for k, v in done.items() if k != "type"}
            yield _sse({"type": "done", **payload})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.get("/history/{session_id}")
def history(session_id: int, user: CurrentUser, db: DbSession):
    from ..services import consultation_service
    data = consultation_service.detail(db, user, session_id)
    return {"items": [{"turn_no": t["turn_no"], "user_text": t["user_text"],
                       "ai_text": t["ai_text"]} for t in data["turns"]]}
