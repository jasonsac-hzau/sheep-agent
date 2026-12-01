# -*- coding: utf-8 -*-
"""烈性传染病前置拦截：确定性规则，先于一切打分。

命中即终止诊断流程，输出"三不三立即"，不再进池打分。
规则来源：docs/智能体接入方案.md 第七节 + 农业农村部一类动物疫病处置口径。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RedFlag:
    hit: bool = False
    rule_id: str = ""
    disease: str = ""
    level: str = ""          # high / critical
    reason: str = ""
    actions: list[str] = field(default_factory=list)
    protect: list[str] = field(default_factory=list)


# 直接命中的病名词（含俗称）
DIRECT = [
    ("RF01", "小反刍兽疫", ("小反刍兽疫", "羊瘟", "ppr", "小反刍")),
    ("RF02", "羊痘", ("羊痘", "绵羊痘", "山羊痘")),
    ("RF03", "口蹄疫", ("口蹄疫", "五号病", "蹄疫")),
    ("RF04", "炭疽", ("炭疽",)),
    ("RF05", "布鲁氏菌病", ("布病", "布鲁氏菌", "布氏杆菌")),
]

# 组合触发：不依赖用户说出病名
# all_of 全部命中 或 any_of 任一命中，且满足 require
COMBOS = [
    ("RF11", "小反刍兽疫", {"all": ("高热", "口腔", "死亡")}),
    ("RF12", "口蹄疫", {"all": ("口腔", "蹄", "流涎")}),
    ("RF13", "炭疽", {"all": ("突然死亡", "天然孔出血")}),
    ("RF14", "布鲁氏菌病", {"all": ("流产", "高热")}),
    ("RF15", "羊痘", {"all": ("皮肤", "痘")}),
]

THREE_NO_THREE_NOW = [
    "不移动：全场封锁，禁止羊只、车辆、人员随意进出",
    "不剖检：禁止自行解剖，避免污染扩散",
    "不治疗：不要自行用药，尤其禁止使用退烧药掩盖症状",
    "立即隔离：病羊与同群羊分开，专人专具",
    "立即送检：联系当地动物疫控中心采样（血清/棉拭子/组织）",
    "立即上报：拨打 12316 或报告乡镇畜牧兽医站",
]

PROTECT = {
    "布鲁氏菌病": ["接羔、处理胎衣时必须戴手套口罩", "禁止饮用生奶", "有发热、关节痛立即就医并说明接触史"],
    "炭疽": ["严禁接触、剥皮、食用", "尸体就地深埋或焚烧，不得移动", "人员皮肤有伤口不得参与处置"],
    "口蹄疫": ["处置人员穿防护服、换鞋消毒", "场地用 2% 烧碱或过氧乙酸消毒"],
    "小反刍兽疫": ["处置人员戴口罩手套，事后洗手消毒"],
    "羊痘": ["接触病变部位戴手套，避免人畜共患风险"],
}


def check(text: str, slots: dict | None = None, hits: set[str] | None = None,
          node_names: list[str] | None = None) -> RedFlag:
    """text: 用户原话；slots: 结构化表单；hits: 对齐后的节点名。"""
    slots = slots or {}
    hits = hits or set()
    names = " ".join(node_names or []) + " " + " ".join(sorted(hits))
    low = (text or "").lower()

    for rid, disease, words in DIRECT:
        for w in words:
            if w.lower() in low:
                return RedFlag(True, rid, disease, "critical",
                               f"描述中出现「{w}」，属一类/二类烈性病，须立即按应急流程处置",
                               list(THREE_NO_THREE_NOW), PROTECT.get(disease, []))

    # 组合触发：群体发病 + 高热 + 死亡
    onset = int(slots.get("onset_count") or 0)
    temp = float(slots.get("temperature_c") or 0)
    group_sick = onset >= 3
    high_fever = temp >= 41.0 or "发热" in names
    death = any(k in low for k in ("死亡", "死了", "死羊", "猝死", "突然死"))

    if group_sick and high_fever and death:
        return RedFlag(True, "RF10", "烈性传染病（群体）", "high",
                       f"群体发病（{onset} 只）+ 高热 + 死亡，符合一类病监测指征",
                       list(THREE_NO_THREE_NOW), [])

    if "流产" in names and high_fever:
        return RedFlag(True, "RF14", "布鲁氏菌病", "high",
                       "流产 + 发热，需优先排除布病",
                       list(THREE_NO_THREE_NOW), PROTECT["布鲁氏菌病"])

    if all(k in names for k in ("口腔", "蹄")) and "流涎" in names:
        return RedFlag(True, "RF12", "口蹄疫", "high",
                       "口腔病变 + 蹄部病变 + 流涎，符合口蹄疫典型三联征",
                       list(THREE_NO_THREE_NOW), PROTECT["口蹄疫"])

    return RedFlag()
