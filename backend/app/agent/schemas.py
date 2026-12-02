# -*- coding: utf-8 -*-
"""Agent 工具的入参契约与 OpenAI tools 描述。

约定：
  - 所有工具都是同步纯函数（除 confirm_findings 会改 state），执行时间 < 20ms；
  - 模型不得传分数，分数只能由 score_candidates 从引擎取；
  - 入参一律先经 Pydantic 校验，错误回灌给模型由它自行纠正。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AlignArgs(BaseModel):
    text: str = Field(..., description="要解析的原话，通常是本轮用户输入")


class SearchArgs(BaseModel):
    query: str = Field(..., description="词典里找不到的说法，例如“瘤胃摸起来很硬”")
    limit: int = Field(8, ge=1, le=20, description="最多返回几个候选节点")


class ConfirmArgs(BaseModel):
    add: list[str] = Field(default_factory=list, description="确认命中的节点 ID，如 S0423")
    negate: list[str] = Field(default_factory=list, description="用户明确否认的节点 ID")
    remove: list[str] = Field(default_factory=list, description="要撤销的节点 ID（误判纠正）")


class EmptyArgs(BaseModel):
    pass


class ScoreArgs(BaseModel):
    group: str = Field("", description="疾病组名，来自 list_groups；留空则对已路由的全部组打分")
    top_n: int = Field(5, ge=1, le=10, description="取前几名")


class QuestionArgs(BaseModel):
    k: int = Field(3, ge=1, le=5, description="返回几个追问，第一个是最该问的")


class SubmitArgs(BaseModel):
    stage: int = Field(..., description="0=信息不足，1=候选级，2=结论级")
    direction: str = Field("", description="方向描述，例如“瘤胃内容物停滞类”")
    question_node_id: str = Field("", description="stage=1 必填，必须来自 suggest_questions")
    reason: str = Field("", description="为什么这样定级，一句话")


ARGS_MODEL = {
    "align_symptoms": AlignArgs,
    "search_nodes": SearchArgs,
    "confirm_findings": ConfirmArgs,
    "get_state": EmptyArgs,
    "check_red_flags": EmptyArgs,
    "list_groups": EmptyArgs,
    "score_candidates": ScoreArgs,
    "suggest_questions": QuestionArgs,
    "submit_turn": SubmitArgs,
}


def _fn(name: str, desc: str, props: dict, required: list[str] | None = None) -> dict:
    params: dict = {"type": "object", "properties": props}
    if required:
        params["required"] = required
    return {"type": "function", "function": {"name": name, "description": desc,
                                             "parameters": params}}


TOOL_SPECS: list[dict] = [
    _fn("align_symptoms",
        "把原话对齐到图谱症状节点。返回 matched(命中的节点)、negated(被否定的节点)、"
        "unmatched(词典里找不到的残片)。只读，不改状态。",
        {"text": {"type": "string", "description": "要解析的原话"}},
        ["text"]),
    _fn("search_nodes",
        "在 1,396 个图谱节点里模糊检索。当 align_symptoms 有 unmatched 残片、"
        "怀疑图谱有对应节点但说法不同（如“摸起来很硬”→“触硬”）时调用。只读。",
        {"query": {"type": "string", "description": "残片或口语说法"},
         "limit": {"type": "integer", "minimum": 1, "maximum": 20}},
        ["query"]),
    _fn("confirm_findings",
        "把确认过的节点写入病例状态，或撤销误判、记录否定。写入前会校验节点是否存在。",
        {"add": {"type": "array", "items": {"type": "string"}, "description": "确认的节点 ID"},
         "negate": {"type": "array", "items": {"type": "string"}, "description": "否认的节点 ID"},
         "remove": {"type": "array", "items": {"type": "string"}, "description": "撤销的节点 ID"}}),
    _fn("get_state",
        "读取当前病例状态：已确认表现、否定、残片、轮次、分组、已问过的问题。",
        {}),
    _fn("check_red_flags",
        "跑烈性病确定性规则（炭疽、小反刍兽疫、口蹄疫等）。命中后本轮只能走应急处置，"
        "不得再打分。每次写入新表现后都应调用。",
        {}),
    _fn("list_groups",
        "按当前表现路由到候选疾病组，返回组名与组内病数。用于决定去哪个组打分。",
        {}),
    _fn("score_candidates",
        "对组内疾病计分（分数唯一来源，模型不得自行加减）。group 留空则对路由到的所有组打分；"
        "也可指定组逐个探索。返回病名、分数、把握度、证据与缺失项，多次调用自动合并。",
        {"group": {"type": "string", "description": "组名，来自 list_groups；可留空"},
         "top_n": {"type": "integer", "minimum": 1, "maximum": 10}}),
    _fn("suggest_questions",
        "在已打分的候选之间，按信息增益给出下一个最该问的问题，含节点 ID 与问法。",
        {"k": {"type": "integer", "minimum": 1, "maximum": 5}}),
    _fn("submit_turn",
        "本轮收尾。stage=0 信息不足；stage=1 候选级必须带 question_node_id；"
        "stage=2 结论级要求首位分达到阈值。不通过会返回错误，请按提示补工具调用。",
        {"stage": {"type": "integer", "enum": [0, 1, 2]},
         "direction": {"type": "string"},
         "question_node_id": {"type": "string"},
         "reason": {"type": "string"}},
        ["stage"]),
]

TOOL_NAMES: list[str] = [spec["function"]["name"] for spec in TOOL_SPECS]

Stage = Literal[0, 1, 2]
