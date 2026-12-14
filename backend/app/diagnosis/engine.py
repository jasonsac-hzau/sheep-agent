# -*- coding: utf-8 -*-
"""图谱内存引擎：加载 final_csv → 索引 → 对齐 → 路由 → 计分。

计分语义与 sheep_d/engine/engine.py 保持一致（该类是已通过 8,446 项断言的参考实现）：
  普通边：命中即加权值；挂 计分组ID 的边不参与
  或组  ：组内任一命中，加组合权值，只加一次
  且组  ：组内全部命中，加组合权值
  组合  ：所有并存组均命中，加组合权值，并扣回成员普通边
三条工程防重：
  1. 一症状只归属一个或组（按权值从高到低占用）
  2. 无部位线索时一词只落一个节点（取 df 最高）
  3. 指标与等价症状同时命中只计一次（取高）
"""
from __future__ import annotations

import collections
import csv
import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Any

from . import redflags

# 粒度为 2 的字符才能进入匹配词表（与参考实现一致）
MIN_FORM_LEN = 2


def read_csv(path: str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def disease_id(group: str, disease: str) -> str:
    """稳定 ID：图谱只有病名，前端需要可复用的字符串 key。"""
    h = hashlib.sha1(f"{group}|{disease}".encode()).hexdigest()[:10]
    return f"D{h}"


@dataclass
class Match:
    form: str
    start: int
    end: int
    node_ids: list[str]
    negated: bool = False


@dataclass
class AlignResult:
    hits: set[str] = field(default_factory=set)
    negated: set[str] = field(default_factory=set)
    matches: list[Match] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)
    measures: list[dict[str, Any]] = field(default_factory=list)
    # 病名提及与"排除/不考虑"意图（症状层之外的第二类拆解结果）
    diseases: list[dict[str, Any]] = field(default_factory=list)
    excluded: set[str] = field(default_factory=set)

    def as_dict(self) -> dict[str, Any]:
        return {
            "hits": sorted(self.hits),
            "negated": sorted(self.negated),
            "unmatched": self.unmatched,
            "measures": self.measures,
            "diseases": self.diseases,
            "excluded": sorted(self.excluded),
            "matches": [
                {"form": m.form, "ids": m.node_ids, "negated": m.negated} for m in self.matches
            ],
        }


# 否定词：出现在命中词之前 6 字内、同一个小句里，且不属于命中词本身
NEG_CUES = ("没有", "未见", "未出现", "不是", "并无", "没", "无", "未", "不", "非")
# 命中词之后表示"不明显/已消失"的后缀
NEG_SUFFIX = ("不明显", "没有了", "已消失", "消失", "好转", "阴性")
# 本身含否定字但语义为正的口语（"不吃"→食欲废绝）
POSITIVE_NEG_FORM = ("没有精神", "没精神", "没有劲", "不吃", "不食", "不喝", "不倒嚼",
                     "不反刍", "不烧", "不发热", "不发烧", "站不起来", "起不来", "看不见")
CLAUSE_SEP = "，,。；;！!？?\n\r"
STOPWORDS = {"羊", "只", "一只", "几只", "最近", "今天", "昨天", "现在", "已经", "感觉",
             "有点", "好像", "一直", "然后", "而且", "还有", "但是", "因为", "所以",
             "请问", "怎么办", "什么", "怎么", "如何", "情况", "症状"}
# 纯连接/元话语字：这类字组成的残片没有症状语义（如"再次声明""都排除"），不进残片列表
META_CHARS = set("排除已经再次声明重申强调明确都均全部不考虑除外否认真没有无意也就是说只仅"
                 "因为所以但是而且并和与及的了着过在于为是对不")
# 并列排除的继承边界：间隔里出现这些词，说明语义已转向"仍然怀疑"
PROP_STOP = ("。", "；", "！", "？", ";", "!", "?", "疑似", "怀疑", "考虑", "可能",
             "阳性", "确诊", "不排除", "不能排除", "但是", "不过", "然而")

# 体温分档（羊正常 38.5–39.5℃）
TEMP_BANDS = [
    (42.0, "S0964", "高热"),
    (40.5, "S0966", "微热"),
    (38.0, "S0965", "体温正常"),
    (0.0, "S0968", "体温降低"),
]


class KB:
    """知识库单例：只读 final_csv，构建全量内存索引。"""

    def __init__(self, kb_dir: str):
        self.kb_dir = kb_dir
        self.nodes: dict[str, dict[str, str]] = {}
        self.edges: dict[tuple[str, str], list[dict[str, str]]] = collections.defaultdict(list)
        self.rels: dict[tuple[str, str], list[dict[str, str]]] = collections.defaultdict(list)
        self.combos: dict[str, dict[str, Any]] = {}
        self.grp_dis: dict[str, list[str]] = collections.defaultdict(list)
        self.entry: dict[str, str] = {}
        self.group_phrase: dict[str, str] = {}
        self.pool_of: dict[str, list[str]] = {}
        self.kou: dict[str, list[tuple[str, float, str]]] = collections.defaultdict(list)
        self.syn: set[frozenset] = set()
        self.forms: dict[str, set[str]] = collections.defaultdict(set)
        self.disease_forms: dict[str, str] = {}
        self.part_hints: dict[str, set[str]] = collections.defaultdict(set)
        # 派生索引（运行时只读）
        self.disease_groups: dict[str, list[str]] = collections.defaultdict(list)
        self.total_weight: dict[tuple[str, str], float] = {}
        self.background: dict[tuple[str, str], list[tuple[str, float]]] = collections.defaultdict(list)
        self._load()

    # ---------------- 加载 ----------------
    def _path(self, name: str) -> str:
        return os.path.join(self.kb_dir, name)

    def _load(self) -> None:
        for r in read_csv(self._path("03_节点_全量.csv")):
            self.nodes[r["节点ID"]] = r

        for r in read_csv(self._path("04_边_疾病×节点.csv")):
            self.edges[(r["组"], r["疾病"])].append(r)

        for r in read_csv(self._path("05_关系_且或.csv")):
            self.rels[(r["组"], r["疾病"])].append(r)

        for r in read_csv(self._path("06_组合_主表.csv")):
            self.combos[r["组合ID"]] = dict(
                cid=r["组合ID"], raw=r["组合原文"], w=float(r["组合权值"] or 0),
                own=r["计分归属"], groups=collections.defaultdict(list), cases=set(),
            )
        for r in read_csv(self._path("07_组合_成员.csv")):
            c = self.combos.get(r["组合ID"])
            if not c:
                continue
            if r["节点ID"]:
                c["groups"][r["并存组"]].append(r["节点ID"])
            if r["组"] and r["疾病"]:
                c["cases"].add((r["组"], r["疾病"]))

        for r in read_csv(self._path("02_组_疾病.csv")):
            if r["疾病名"] not in self.grp_dis[r["组名"]]:
                self.grp_dis[r["组名"]].append(r["疾病名"])
            if r["组名"] not in self.disease_groups[r["疾病名"]]:
                self.disease_groups[r["疾病名"]].append(r["组名"])

        self._build_disease_forms()

        by_phrase: dict[str, list[str]] = collections.defaultdict(list)
        for r in read_csv(self._path("01_入口_主诉.csv")):
            for k in (r["主诉原文"], r["主诉短语"]):
                if k:
                    self.entry[k] = r["组名"]
            self.group_phrase[r["组名"]] = r["主诉短语"] or r["组名"]
            by_phrase[r["主诉短语"]].append(r["组名"])
        for gs in by_phrase.values():
            for g in gs:
                self.pool_of[g] = list(gs)

        for r in read_csv(self._path("01b_口语入口.csv")):
            w = r["口语说法"].strip()
            if w and r["目标组"]:
                self.kou[w].append((r["目标组"], float(r["先验权重"] or 0), r["标准说法"]))
        self.kou_by_len = sorted(self.kou, key=len, reverse=True)

        try:
            for r in read_csv(self._path("10_概念同义.csv")):
                self.syn.add(frozenset({(r["指标部位"], r["指标取值"]),
                                        (r["症状部位"], r["症状性质"])}))
        except FileNotFoundError:
            pass

        # 匹配词表
        for nid, r in self.nodes.items():
            if r["节点类型"] not in ("症状", "指标"):
                continue
            feats = [r["标准性质"], r["显示名"]]
            if r["节点类型"] == "指标":
                feats += [x.strip() for x in re.split(r"[|｜/、]", r["标准性质"]) if x.strip()]
            if r["口语别名"]:
                feats += [x.strip() for x in re.split(r"[/、;；]", r["口语别名"]) if x.strip()]
            for f in feats:
                if f and len(f) >= MIN_FORM_LEN:
                    self.forms[f].add(nid)
        self.forms_by_len = sorted(self.forms, key=len, reverse=True)

        # 部位提示词
        for nid, r in self.nodes.items():
            if r["节点类型"] != "症状":
                continue
            for seg in re.split(r"[-/]", r["标准部位"] or ""):
                if seg:
                    self.part_hints[seg].add(nid)
        for syn_word, seg in {"拉稀": "粪便", "腹泻": "粪便", "拉屎": "粪便", "大便": "粪便",
                              "排便": "粪便", "排粪": "粪便", "拉肚": "粪便",
                              "流口水": "流涎", "口水": "流涎", "唾液": "流涎"}.items():
            if seg in self.part_hints:
                self.part_hints[syn_word] |= self.part_hints[seg]

        # 每病症状总权值 + 背景清单
        for (g, d), edges in self.edges.items():
            self.total_weight[(g, d)] = sum(
                float(e["权值"] or 0) for e in edges if e["边类型"] in ("症状", "指标")
            ) or 1.0
            for e in edges:
                if e["边类型"].startswith("背景") or e["边类型"].startswith("病理"):
                    self.background[(g, d)].append(
                        (self.nodes.get(e["节点ID"], {}).get("显示名", e["节点ID"]),
                         float(e["权值"] or 0))
                    )

    def _build_disease_forms(self) -> None:
        """病名词表：图谱病名 + 烈性病规范名/别名 → 规范名（长词优先匹配）。"""
        for d in self.disease_groups:
            canon = d
            for rf_name in redflags.ALIAS.values():
                if rf_name != d and len(rf_name) >= 2 and rf_name in d:
                    canon = rf_name
                    break
            self.disease_forms[d] = canon
        for alias, canon in redflags.ALIAS.items():
            self.disease_forms.setdefault(alias, canon)
        self.disease_forms_by_len = sorted(self.disease_forms, key=len, reverse=True)

    # ---------------- 对齐 ----------------
    def align(self, text: str) -> AlignResult:
        """最长匹配 + 部位消歧 + 否定识别 + 未识别残片。"""
        res = AlignResult()
        if not text:
            return res
        text = text.strip()
        mask = [False] * len(text)

        for form in self.forms_by_len:
            start = 0
            while True:
                pos = text.find(form, start)
                if pos < 0:
                    break
                end = pos + len(form)
                if any(mask[pos:end]):
                    start = pos + 1
                    continue
                ids = set(self.forms[form])
                # 部位就近消歧：向前 5 字内出现部位词
                win = text[max(0, pos - 5):pos]
                pref: set[str] = set()
                for ph, pids in self.part_hints.items():
                    if ph in win:
                        pref |= ids & pids
                if pref:
                    ids = pref
                elif len(ids) > 1:
                    ids = {max(ids, key=lambda i: int(self.nodes[i]["df覆盖疾病数"] or 0))}
                neg = self._is_negated(text, pos, end, form)
                m = Match(form=form, start=pos, end=end, node_ids=sorted(ids), negated=neg)
                res.matches.append(m)
                for i in range(pos, end):
                    mask[i] = True
                (res.negated if neg else res.hits).update(ids)
                start = end

        # 病名提及与"排除/不考虑"意图：症状层之外的第二类拆解，避免整句落入残片
        mentions: list[dict[str, Any]] = []
        for form in self.disease_forms_by_len:
            start = 0
            while True:
                pos = text.find(form, start)
                if pos < 0:
                    break
                end = pos + len(form)
                if any(mask[pos:end]):
                    start = pos + 1
                    continue
                for i in range(pos, end):
                    mask[i] = True
                mentions.append({"start": pos, "end": end, "form": form,
                                 "name": self.disease_forms[form]})
                start = end
        mentions.sort(key=lambda m: m["start"])
        for m in mentions:
            m["cue"] = redflags.exclusion_span(text, m["start"], m["end"])
        # "排除 A、B" 与 "A、B 都排除"：线索词只贴着最近的病名，并列项双向继承
        def _suspect(m: dict[str, Any]) -> bool:
            tail = text[m["end"]:m["end"] + 6]
            return any(k in tail for k in ("疑似", "怀疑", "考虑", "可能", "阳性", "确诊"))

        def _linked(a: dict[str, Any], b: dict[str, Any]) -> bool:
            gap = text[a["end"]:b["start"]]
            return len(gap) <= 12 and not any(k in gap for k in PROP_STOP)

        pairs = list(zip(mentions, mentions[1:]))
        for a, b in pairs:                       # 前向：排除 A、B
            if a["cue"] and not b["cue"] and not _suspect(b) and _linked(a, b):
                b["cue"] = (-1, -1)
        for a, b in reversed(pairs):             # 后向：A、B 都排除
            if b["cue"] and not a["cue"] and not _suspect(a) and _linked(a, b):
                a["cue"] = (-1, -1)
        for m in mentions:
            if m["cue"]:
                s, e = m["cue"]
                if s >= 0:
                    for i in range(s, e):
                        mask[i] = True
                res.excluded.add(m["name"])
            res.diseases.append({"name": m["name"], "mention": m["form"],
                                 "excluded": bool(m["cue"])})

        res.unmatched = self._unmatched(text, mask)
        res.measures = self._measures(text)
        # 数值型指标换算成节点（体温 41.2 → 发热）
        for m in res.measures:
            if m["node"] and m["node"] not in res.hits and m["node"] not in res.negated:
                res.hits.add(m["node"])
        return res

    def _is_negated(self, text: str, start: int, end: int, form: str) -> bool:
        # 命中词本身带否定字（不吃/没精神/不烧）→ 语义为正
        if any(p in form for p in POSITIVE_NEG_FORM):
            return False
        # 小句边界
        clause_start = 0
        for i in range(start - 1, -1, -1):
            if text[i] in CLAUSE_SEP:
                clause_start = i + 1
                break
        prefix = text[clause_start:start]
        for cue in NEG_CUES:
            idx = prefix.rfind(cue)
            if idx >= 0 and len(prefix) - (idx + len(cue)) <= 4:
                # "没有精神"：否定词后紧跟的是精神状态，整体语义为正
                tail = text[start:start + 2]
                return not (cue in ("没有", "没") and tail.startswith("精神"))
        suffix = text[end:end + 4]
        return any(s in suffix for s in NEG_SUFFIX)

    @staticmethod
    def _unmatched(text: str, mask: list[bool]) -> list[str]:
        """收集没被词表覆盖的片段，供追问与补别名。"""
        # 括号内的补充说明（"（15分，中等把握）"）不是症状语义，整体跳过
        for m in re.finditer(r"[（(][^）)]{0,40}[）)]", text):
            for i in range(m.start(), m.end()):
                mask[i] = True
        out, buf = [], []
        for i, ch in enumerate(text):
            if mask[i] or ch in CLAUSE_SEP or ch.isspace():
                if len(buf) >= 2:
                    out.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
        if len(buf) >= 2:
            out.append("".join(buf))
        cleaned = []
        for seg in out:
            seg = re.sub(r"[0-9.%℃°]+", "", seg).strip()
            if len(seg) >= 2 and seg not in STOPWORDS and not set(seg) <= META_CHARS:
                cleaned.append(seg)
        # 去重保序，最多 5 条
        seen, uniq = set(), []
        for s in cleaned:
            if s not in seen:
                seen.add(s)
                uniq.append(s)
        return uniq[:5]

    @staticmethod
    def _measures(text: str) -> list[dict[str, Any]]:
        out = []
        for m in re.finditer(r"(体温|温度)\D{0,4}(\d{2}(?:\.\d)?)", text):
            val = float(m.group(2))
            node, band = "", ""
            for threshold, nid, label in TEMP_BANDS:
                if val >= threshold:
                    node, band = nid, label
                    break
            out.append({"node": node, "name": "体温", "value": val, "band": band})
        for m in re.finditer(r"(呼吸)\D{0,4}(\d{1,2})\s*(?:次)?", text):
            out.append({"node": "", "name": "呼吸次数", "value": float(m.group(2)), "band": ""})
        return out

    # ---------------- 计分 ----------------
    @staticmethod
    def _part_key(p: str) -> str:
        return ((p or "").split("-")[-1].split("/")[0]).strip()

    def same_concept(self, a: str, b: str) -> bool:
        na, nb = self.nodes.get(a, {}), self.nodes.get(b, {})
        fa = (na.get("标准性质") or "").strip()
        fb = (nb.get("标准性质") or "").strip()
        if not fa or not fb:
            return False
        if frozenset({(na.get("标准部位") or "", fa), (nb.get("标准部位") or "", fb)}) in self.syn:
            return True
        if not (fa == fb or (len(fa) >= 2 and len(fb) >= 2 and (fa in fb or fb in fa))):
            return False
        pa, pb = na.get("标准部位") or "", nb.get("标准部位") or ""
        if pa == pb:
            return True
        ka, kb = self._part_key(pa), self._part_key(pb)
        return bool(ka) and bool(kb) and ka[0] == kb[0]

    def score(self, g: str, d: str, hits: set[str]) -> dict[str, Any]:
        units: dict[str, float] = {}
        detail: list[dict[str, Any]] = []

        # 1 普通边（症状 + 指标）
        cand: list[tuple[str, float, str]] = []
        for e in self.edges[(g, d)]:
            if e["边类型"] not in ("症状", "指标"):
                continue
            if e["节点ID"] in hits and not e["计分组ID"]:
                cand.append((e["节点ID"], float(e["权值"] or 0), e["边类型"]))
        drop: set[str] = set()
        for i, (a, wa, ta) in enumerate(cand):
            for b, wb, tb in cand[i + 1:]:
                if ta != tb and self.same_concept(a, b):
                    drop.add(a if wa <= wb else b)
        for nid, w, t in cand:
            if nid in drop:
                continue
            units["E:" + nid] = w
            detail.append({"type": "指标" if t == "指标" else "边", "node": nid,
                           "name": self.short_name(nid), "weight": w})

        # 2/3 或组 / 且组
        or_groups: list[tuple[float, str, set[str], str]] = []
        for r in self.rels[(g, d)]:
            fs = [x for x in r["因素节点ID"].split(";") if x]
            hit = [x for x in fs if x in hits]
            if r["逻辑"].startswith("或"):
                if hit:
                    or_groups.append((float(r["组合权值"] or 0), r["关系ID"], set(hit), r["原文"]))
            else:
                if hit and len(hit) == len(fs):
                    units[r["关系ID"]] = float(r["组合权值"] or 0)
                    names = "、".join(self.short_name(x) for x in fs)
                    detail.append({"type": "且组", "node": r["关系ID"],
                                   "name": names or self.pretty_unit(r["原文"]),
                                   "weight": float(r["组合权值"] or 0)})
        used: set[str] = set()
        for w, rid, hs, raw in sorted(or_groups, key=lambda x: -x[0]):
            avail = hs - used
            if not avail:
                continue
            used |= avail
            units[rid] = w
            names = "、".join(self.short_name(x) for x in sorted(avail))
            detail.append({"type": "或组", "node": rid,
                           "name": names or self.pretty_unit(raw), "weight": w})

        # 4 组合（命中后扣回成员普通边）
        for c in self.combos.values():
            if (g, d) not in c["cases"] or c["own"].startswith("背景"):
                continue
            if not c["groups"]:
                continue
            if all(any(i in hits for i in ids) for ids in c["groups"].values()):
                units["C:" + c["cid"]] = c["w"]
                detail.append({"type": "组合", "node": c["cid"], "name": c["raw"], "weight": c["w"]})
                for ids in c["groups"].values():
                    for i in ids:
                        units.pop("E:" + i, None)

        total = round(sum(units.values()), 1)
        cover = round(total / self.total_weight.get((g, d), 1.0), 2)
        return {"score": total, "units": units, "detail": detail, "cover": cover}

    def disp(self, nid: str) -> str:
        return self.nodes.get(nid, {}).get("显示名", nid)

    # 生僻标准名 → 养殖户说法（只影响展示，不影响计分）
    DISPLAY_OVERRIDE = {
        "S0202": "舌头发紫",      # 五官-舌｜蓝色
        "S0966": "低烧",          # 全身-体温｜微热
    }

    def short_name(self, nid: str) -> str:
        """显示名去掉"部位｜"前缀，用于结论与追问话术。"""
        if nid in self.DISPLAY_OVERRIDE:
            return self.DISPLAY_OVERRIDE[nid]
        name = self.disp(nid)
        return name.split("｜")[-1] if "｜" in name else name

    @staticmethod
    def pretty_unit(text: str) -> str:
        """把原始组合串转成可读话术：含:粘脓V血V坏死物 → 粘脓或血或坏死物"""
        t = (text or "").replace("含:", "").replace("含：", "")
        for sep in ("V", "∨", "|"):
            t = t.replace(sep, "或")
        return t.strip()

    # ---------------- 路由 ----------------
    def route_kouyu(self, text: str) -> tuple[dict[str, float], list[tuple], dict[str, int]]:
        rest, hit = text, []
        for w in self.kou_by_len:
            if w in rest:
                hit += [(g, wt, std, w) for g, wt, std in self.kou[w]]
                rest = rest.replace(w, "◇")
        by_std: dict[str, dict[str, float]] = collections.defaultdict(dict)
        for g, wt, std, _w in hit:
            by_std[std][g] = max(by_std[std].get(g, 0), wt)
        agg: dict[str, float] = collections.defaultdict(float)
        spec: dict[str, int] = {}
        for m in by_std.values():
            cover = len(m)          # 该说法指向几个组：越少越特异
            for g, wt in m.items():
                agg[g] += wt
                spec[g] = min(spec.get(g, 99), cover)
        return {g: min(v, 3.0) for g, v in agg.items()}, hit, spec

    def route_groups(self, text: str, hits: set[str], topk: int = 3) -> tuple[list[str], str]:
        kou, _hit, spec = self.route_kouyu(text)
        # 并列时用特异性决胜：「腹围大」只指向 2 个组，比指向 4 个组的「精神差」更能定池
        kgs = [g for g, w in sorted(kou.items(),
                                    key=lambda x: (-x[1], spec.get(x[0], 99), x[0]))
               if w >= 0.4][:topk + 2]
        ent = sorted((k for k in self.entry if k in text), key=len, reverse=True)
        egs: list[str] = []
        for k in ent[:3]:
            g = self.entry[k]
            if g not in egs:
                egs.append(g)
        best: list[tuple[float, str]] = []
        for g, ds in self.grp_dis.items():
            tops = sorted((self.score(g, d, hits) for d in ds),
                          key=lambda x: -x["score"])
            if not tops or tops[0]["score"] <= 0:
                continue
            # 只有症状兜底时，绝对分跨组不可比（同一病在不同组权值不同），
            # 用"分数 ×（0.6 + 覆盖率）"做混合排序：既看深度也看贴合度
            blend = tops[0]["score"] * (0.6 + tops[0]["cover"])
            best.append((blend, g))
        best.sort(reverse=True)
        sgs = [g for _, g in best[:topk]]

        merged: list[str] = []
        for g in kgs + egs + sgs:
            if g not in merged:
                merged.append(g)
        how = "+".join(n for n, lst in (("口语", kgs), ("主诉", egs), ("症状", sgs)) if lst)
        return merged[:topk + 2], (how or "无")

    def pool_of_group(self, g: str) -> list[str]:
        return self.pool_of.get(g, [g] if g else [])

    def is_observable(self, nid: str) -> bool:
        """能不能让养殖户直接回答：排除需要器械/实验室的表现。"""
        r = self.nodes.get(nid, {})
        if r.get("节点类型") != "症状":
            return False
        name = self.disp(nid)
        return not any(w in name for w in ("pH", "PH", "听诊", "叩诊", "镜检",
                                           "活检", "培养", "涂片", "剖检"))

    def rank(self, groups: list[str], hits: set[str], topn: int = 5) -> list[dict[str, Any]]:
        res: dict[str, dict[str, Any]] = {}
        for g in groups:
            for d in self.grp_dis.get(g, []):
                s = self.score(g, d, hits)
                if s["score"] <= 0:
                    continue
                if d not in res or s["score"] > res[d]["score"]:
                    res[d] = {"disease": d, "group": g, **s}
        ordered = sorted(res.values(), key=lambda x: -x["score"])[:topn]
        out = []
        for i, r in enumerate(ordered):
            missing = [
                {"node": e["节点ID"], "name": self.short_name(e["节点ID"]),
                 "weight": float(e["权值"] or 0)}
                for e in self.edges[(r["group"], r["disease"])]
                if e["边类型"] == "症状" and e["节点ID"] not in hits
                and float(e["权值"] or 0) >= 15 and self.is_observable(e["节点ID"])
            ]
            missing.sort(key=lambda x: -x["weight"])
            r = dict(r)
            r["rank"] = i + 1
            r["disease_id"] = disease_id(r["group"], r["disease"])
            r["missing"] = missing[:4]
            r["background"] = [n for n, _ in sorted(self.background[(r["group"], r["disease"])],
                                                    key=lambda x: -x[1])[:4]]
            out.append(r)
        return out

    def reverse_lookup(self, nid: str, limit: int = 10) -> list[dict[str, Any]]:
        """节点 → 含该节点的病（按组聚合）。"""
        out: dict[str, dict[str, Any]] = {}
        for (g, d), edges in self.edges.items():
            for e in edges:
                if e["节点ID"] != nid:
                    continue
                key = f"{g}|{d}"
                if key not in out:
                    out[key] = {"group": g, "disease": d,
                                "disease_id": disease_id(g, d),
                                "weight": float(e["权值"] or 0)}
                break
        return sorted(out.values(), key=lambda x: -x["weight"])[:limit]

    def node_display(self, nid: str) -> dict[str, str]:
        r = self.nodes.get(nid, {})
        return {
            "id": nid,
            "name": r.get("显示名", nid),
            "short": self.short_name(nid),
            "type": r.get("节点类型", ""),
            "part": r.get("标准部位", ""),
            "alias": r.get("口语别名", ""),
        }
