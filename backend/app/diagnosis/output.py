# -*- coding: utf-8 -*-
"""七段式输出与话术模板（LLM 不可用时的兜底，也是 LLM 的输入结构）。"""
from __future__ import annotations

from typing import Any

SECTION_KEYS = ["redflag", "conclusion", "evidence", "differential",
                "pending", "treatment", "risk", "prognosis"]

GRADE_TEXT = {"high": "高", "medium": "中", "low": "低"}
DISCLAIMER = "以上为概率排序与依据，不是确诊；确诊需结合现场检查与实验室检测。"

GENERIC_TREATMENT = [
    "隔离病羊，单独饲喂，避免全群接触",
    "保暖、通风，提供清洁饮水；能采食的给易消化草料",
    "不要自行使用抗生素或退烧药掩盖症状，以免影响后续判断",
    "出现下列任一情况立即找执业兽医：24 小时内无好转、卧地不起、体温低于 38℃、群体继续新增",
]

GENERIC_RISK = [
    "本图谱不含用药剂量，任何用药须由执业兽医开具",
    "羔羊、孕羊、体弱羊病情恶化更快，观察间隔应缩短到 6–8 小时",
]


def grade_of(score: float, margin: float, cover: float) -> str:
    if score >= 30 and (margin >= 10 or cover >= 0.6):
        return "high"
    if score >= 15 and (margin >= 5 or cover >= 0.4):
        return "medium"
    return "low"


def build_impression(result: dict[str, Any]) -> dict[str, Any]:
    ranked = result.get("ranked") or []
    stage = result.get("stage", 0)
    top = []
    for r in ranked[:3]:
        top.append({
            "disease_id": r["disease_id"],
            "disease_name": r["disease"],
            "score": r["score"],
            "threshold": result.get("threshold", 15),
            "grade": r.get("grade", "low"),
        })
    evidence = []
    if ranked:
        for d in ranked[0]["detail"][:8]:
            evidence.append(f"{d['name']}（{d['weight']:g} 分）")
    missing = []
    if ranked:
        missing = [f"{m['name']}（{m['weight']:g} 分）" for m in ranked[0]["missing"]]
    return {
        "stage": stage,
        "direction": result.get("direction", ""),
        "top": top,
        "confirmed_evidence": evidence,
        "missing_critical": missing,
        "advice": result.get("advice", [])[:4],
        "disclaimer": DISCLAIMER,
        "redflag": result.get("redflag"),
    }


def _no_candidate_conclusion(result: dict[str, Any]) -> str:
    """候选为空：区分"全被用户排除"和"图谱没覆盖"两种情况。"""
    if result.get("excluded") and result.get("pool"):
        return ("按你的说明排除 " + "、".join(result["excluded"])
                + " 后，这个方向已没有剩余候选病。若某条排除依据不足，"
                "可以撤销后再评估；否则建议采样送检或请执业兽医现场检查。")
    return ("图谱内没有足够匹配的疾病。可能超出当前 86 个病的覆盖范围，"
            "建议采样送检或请执业兽医现场检查。")


def _sections(result: dict[str, Any]) -> dict[str, str]:
    ranked = result.get("ranked") or []
    redflag = result.get("redflag")
    sections: dict[str, str] = {}

    if redflag:
        lines = [f"**{redflag['disease']}**（{redflag['reason']}）", ""]
        lines += [f"- {a}" for a in redflag["actions"]]
        if redflag.get("protect"):
            lines += ["", "**人员防护**"] + [f"- {p}" for p in redflag["protect"]]
        sections["redflag"] = "\n".join(lines)

    if not ranked and redflag:
        sections["conclusion"] = (
            "按烈性病流程处置，先隔离、送检、上报 12316；不要按普通病治疗。"
        )
        sections["prognosis"] = "需待实验室确诊，暂不评估预后。"
        return sections

    if not ranked:
        sections["conclusion"] = _no_candidate_conclusion(result)
        sections["pending"] = "补充主诉（哪个部位、什么表现、几只发病、病程多久）后可再评估。"
        sections["treatment"] = "\n".join(f"- {t}" for t in GENERIC_TREATMENT)
        sections["risk"] = "\n".join(f"- {t}" for t in GENERIC_RISK)
        sections["prognosis"] = "信息不足，暂不评估预后。"
        return sections

    top = ranked[0]
    g = GRADE_TEXT.get(top.get("grade", "low"), "低")
    if result.get("stage", 0) < 2:
        sections["conclusion"] = (
            f"方向：{result.get('direction', '待定')}。"
            f"当前候选 {len(result.get('ranked', []))} 个，证据还不足以定到某一个病。"
            "先把最关键的一两个表现补齐，再决定继续观察还是按候选病处理。"
        )
    else:
        lines = [f"最可能：**{top['disease']}**（{top['score']:g} 分，把握度{g}）。"]
        if len(ranked) > 1:
            rest = "、".join(f"{r['disease']}（{r['score']:g} 分）" for r in ranked[1:3])
            lines.append(f"其次需要考虑：{rest}。")
        lines.append(
            f"目前证据覆盖该病约 {int(top.get('cover', 0) * 100)}% 的已知表现，"
            "支持点主要集中在已确认表现上；这仍是概率排序，不是确诊。"
        )
        sections["conclusion"] = "\n\n".join(lines)

    ev = []
    for d in top["detail"][:10]:
        ev.append(f"- {d['type']}：{d['name']}　+{d['weight']:g}")
    sections["evidence"] = (
        "支持首位判断的主要表现（按权重）：\n" + "\n".join(ev) if ev else "尚无命中项。"
    )

    diff = []
    for other in ranked[1:3]:
        only_other = [d["name"] for d in other["detail"]
                      if d["node"] not in {x["node"] for x in top["detail"]}][:3]
        if only_other:
            diff.append(f"- 若更像 **{other['disease']}**，应出现：{'、'.join(only_other)}")
    if top["missing"]:
        diff.append("- 首位病尚未确认的高权表现："
                    + "、".join(m["name"] for m in top["missing"]))
    sections["differential"] = (
        "需要与以下方向区分：\n" + "\n".join(diff) if diff else "候选之间缺少可区分的表现。"
    )

    pend = []
    if top["missing"]:
        pend.append("需要确认：" + "、".join(f"{m['name']}" for m in top["missing"]))
    if result.get("question"):
        pend.append(f"下一问：{result['question']['ask']}")
    pend.append("建议现场测量：直肠体温、呼吸次数、瘤胃蠕动（每分钟次数）")
    pend.append("记录采食量、粪便性状、精神状态和群体新增情况")
    sections["pending"] = "下一步建议：\n" + "\n".join(f"- {p}" for p in pend)

    sections["treatment"] = "先做这些基础处置：\n" + "\n".join(f"- {t}" for t in GENERIC_TREATMENT)

    risk = list(GENERIC_RISK)
    if redflag:
        risk.insert(0, f"已命中烈性病风险（{redflag['disease']}），优先按应急流程处置")
    sections["risk"] = "注意：\n" + "\n".join(f"- {r}" for r in risk)

    if result.get("stage", 0) < 2:
        sections["prognosis"] = (
            "补充信息后再评估；期间若出现死亡、群体新增或病羊迅速衰弱，立即联系兽医。"
        )
    else:
        sections["prognosis"] = (
            f"按当前判断，把握度{GRADE_TEXT.get(top.get('grade', 'low'), '低')}。"
            "建议 24 小时内复评一次，重点看采食、体温、粪便和精神状态；"
            "若 48 小时无改善、出现新症状或群体继续新增，重新描述后复诊。"
        )
    return sections


def build_sections(result: dict[str, Any]) -> dict[str, str]:
    """在八段式前面补一条"已排除"说明，让用户看到自己的排除被采纳。"""
    sections = _sections(result)
    excluded = result.get("excluded") or []
    if excluded and "conclusion" in sections:
        sections["conclusion"] = (
            "已按你的说明排除：" + "、".join(excluded) + "（如需复核请说明理由）。\n\n"
            + sections["conclusion"]
        )
    return sections


def build_answer(result: dict[str, Any]) -> str:
    """主回答：结论、依据、鉴别、待确认、处置、风险分段落展开。"""
    redflag = result.get("redflag")
    if redflag:
        return (f"⚠️ 描述指向{redflag['disease']}，先不要按普通病处理："
                f"不移动、不剖检、不治疗，立即隔离、送检、上报 12316。")

    ranked = result.get("ranked") or []
    if not ranked:
        if result.get("question"):
            return (
                f"信息还不够定位，先确认一件事：{result['question']['ask']}\n\n"
                "在明确前先隔离观察，记录采食、体温、粪便和精神状态；"
                "不要自行用抗生素或退烧药掩盖症状。"
            )
        return (
            "图谱里没有匹配到明确的病，可能超出当前覆盖范围。\n\n"
            "请补充：哪个部位、什么表现、几只发病、多久了；有条件先测直肠体温。\n\n"
            "在明确前先隔离观察，不要自行用药；症状加重或群体新增时尽快找执业兽医。"
        )

    top = ranked[0]
    if result.get("stage", 0) < 2:
        cand = "、".join(r["disease"] for r in ranked[:3])
        q = result.get("question")
        lines = [
            f"目前更像{result.get('direction', '')}方向，候选有{cand}。",
            "现有信息还不足以定到某一个病，先不要按某个病盲目处理。",
        ]
        if q:
            lines.append(f"**下一步**：{q['ask']}")
        else:
            lines.append("**下一步**：再补充一两个关键表现，或现场测量体温和瘤胃蠕动。")
        lines.append("**建议**：先隔离观察，记录采食、体温、粪便和精神状态；补充后再判断。")
        return "\n\n".join(lines)

    g = GRADE_TEXT.get(top.get("grade", "low"), "低")
    ev = "、".join(d["name"] for d in top["detail"][:4]) or "现有表现"
    miss = "、".join(m["name"] for m in top["missing"][:3])
    lines = [
        f"最可能：**{top['disease']}**（{top['score']:g} 分，把握度{g}）。"
        "这不是确诊，只是根据现有表现做的概率排序。",
        f"**支持依据**：{ev}。",
    ]
    if len(ranked) > 1:
        rest = "、".join(f"{r['disease']}（{r['score']:g} 分）" for r in ranked[1:3])
        lines.append(f"**鉴别方向**：还要考虑{rest}；如果症状更偏向这些病，判断需要调整。")
    if miss:
        lines.append(f"**还需确认**：{miss}。这些表现出现或消失，会直接影响判断。")
    lines.append(
        "**处置建议**：先隔离观察，单独饲喂，保证清洁饮水；"
        "不要自行用抗生素或退烧药掩盖症状。"
    )
    lines.append(
        "**风险提示**：若 24 小时内无好转、卧地不起、体温低于 38℃，"
        "或群体继续新增，请立即找执业兽医。"
    )
    return "\n\n".join(lines)
