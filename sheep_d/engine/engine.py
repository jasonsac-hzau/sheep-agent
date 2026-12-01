# -*- coding: utf-8 -*-
"""羊病诊断规则引擎 v0（最小可用）
数据：final_csv/
流程：文本 → 症状匹配（最长匹配+别名+部位就近）→ 候选病打分 → 排序/解释

计分单元（与 05/06 一一对应）：
  1) 普通边：命中即加 权值
  2) 或组：组内任一命中，加 组合权值（只加一次）
  3) 且组：组内全部命中，加 组合权值
  4) 组合：所有并存组均命中，加 组合权值；其成员的普通边分被扣回（不叠加）
背景/指标不参与症状分，单列。
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FC = os.path.join(BASE, 'final_csv')


def rd(n):
    with open(os.path.join(FC, n), encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


class KB:
    def __init__(self):
        self.nodes = {}
        for r in rd('03_节点_全量.csv'):
            self.nodes[r['节点ID']] = r
        self.edges = collections.defaultdict(list)      # (g,d) -> [edge]
        for r in rd('04_边_疾病×节点.csv'):
            self.edges[(r['组'], r['疾病'])].append(r)
        self.rels = collections.defaultdict(list)       # (g,d) -> [relation]
        for r in rd('05_关系_且或.csv'):
            self.rels[(r['组'], r['疾病'])].append(r)
        self.rel_by_id = {}
        for (g, d), lst in self.rels.items():
            for r in lst:
                self.rel_by_id[r['关系ID']] = r
        # 组合
        self.combos = {}
        for r in rd('06_组合_主表.csv'):
            self.combos[r['组合ID']] = dict(cid=r['组合ID'], raw=r['组合原文'],
                                            w=float(r['组合权值']), own=r['计分归属'],
                                            groups=collections.defaultdict(list), cases=set())
        for r in rd('07_组合_成员.csv'):
            c = self.combos.get(r['组合ID'])
            if not c:
                continue
            if r['节点ID']:
                c['groups'][r['并存组']].append(r['节点ID'])
            if r['组'] and r['疾病']:
                c['cases'].add((r['组'], r['疾病']))
        # 组 → 疾病
        self.grp_dis = collections.defaultdict(list)
        for r in rd('02_组_疾病.csv'):
            if r['疾病名'] not in self.grp_dis[r['组名']]:
                self.grp_dis[r['组名']].append(r['疾病名'])
        # 主诉 → 组（书面）
        self.entry = {}
        for r in rd('01_入口_主诉.csv'):
            for k in (r['主诉原文'], r['主诉短语']):
                if k:
                    self.entry[k] = r['组名']
        # 疾病池：同一「主诉短语」下的组（如 17-1/17-2 都是"羔羊疾病"）共享一个池，
        # 池内疾病同源同口径，分数可比；跨池不比较。
        by_phrase = collections.defaultdict(list)
        for r in rd('01_入口_主诉.csv'):
            by_phrase[r['主诉短语']].append(r['组名'])
        self.pool_of = {}
        for gs in by_phrase.values():
            for g in gs:
                self.pool_of[g] = list(gs)
        # 口语说法 → [组, 权重]（路由层；与匹配层并行，不消费文本）
        self.kou = collections.defaultdict(list)
        for r in rd('01b_口语入口.csv'):
            w = r['口语说法'].strip()
            if w and r['目标组']:
                self.kou[w].append((r['目标组'], float(r['先验权重']), r['标准说法']))
        self.kou_by_len = sorted(self.kou, key=len, reverse=True)
        # 概念同义（指标↔症状，字面不同但同义）
        self.syn = set()
        try:
            for r in rd('10_概念同义.csv'):
                self.syn.add(frozenset({(r['指标部位'], r['指标取值']),
                                        (r['症状部位'], r['症状性质'])}))
        except FileNotFoundError:
            pass
        # 匹配词表：表面形式 → 节点ID 列表
        self.forms = collections.defaultdict(set)
        for nid, r in self.nodes.items():
            if r['节点类型'] not in ('症状', '指标'):
                continue
            feats = [r['标准性质'], r['显示名']]
            if r['节点类型'] == '指标':
                # 指标取值常写成「大|肚胀|腹胀|增大」，拆分后各片段才能被匹配
                feats += [x.strip() for x in re.split(r'[|｜/、]', r['标准性质']) if x.strip()]
            if r['口语别名']:
                feats += [x.strip() for x in re.split(r'[/、;；]', r['口语别名']) if x.strip()]
            for f in feats:
                if f and len(f) >= 2:
                    self.forms[f].add(nid)
        self.forms_by_len = sorted(self.forms, key=len, reverse=True)
        # 部位提示词（用于消歧）
        self.part_hints = {}
        for nid, r in self.nodes.items():
            if r['节点类型'] != '症状':
                continue
            for seg in re.split(r'[-/]', r['标准部位'] or ''):
                if len(seg) >= 1:
                    self.part_hints.setdefault(seg, set()).add(nid)
        # 部位同义提示：口语里很少直接说"粪便/流涎"，多说"拉稀/拉屎/流口水"
        for syn, seg in {'拉稀': '粪便', '腹泻': '粪便', '拉屎': '粪便', '大便': '粪便',
                         '排便': '粪便', '排粪': '粪便', '拉肚': '粪便',
                         '流口水': '流涎', '口水': '流涎', '唾液': '流涎',
                         '尿': '尿'}.items():
            if seg in self.part_hints:
                self.part_hints.setdefault(syn, set()).update(self.part_hints[seg])

    # ---------- 匹配 ----------
    def match(self, text):
        hits, trace = set(), []
        rest = text
        for form in self.forms_by_len:
            pos = rest.find(form)
            if pos < 0:
                continue
            ids = set(self.forms[form])
            # 部位就近消歧：向前 5 字内出现部位词，优先该部位节点
            win = rest[max(0, pos - 5):pos]
            pref = set()
            for ph, pids in self.part_hints.items():
                if ph in win:
                    pref |= (ids & pids)
            if pref:
                ids = pref
            elif len(ids) > 1:
                # 无部位线索：一个词只落一个节点（取 df 最高，即最常用部位），
                # 否则"结痂"会同时命中口唇/鼻/蹄/皮肤，导致同一体征被多组反复加分
                ids = {max(ids, key=lambda i: int(self.nodes[i]['df覆盖疾病数'] or 0))}
            hits |= ids
            trace.append((form, sorted(ids)))
            rest = rest.replace(form, '◇')
        return hits, trace

    def expand_measure(self, hits):
        """症状命中时，激活同名指标节点：同一体征在症状表和指标表各有一份，
        用户只说出一个词，两边都应视为命中（如"尿血"↔尿色｜血尿）。"""
        out = set(hits)
        for h in list(hits):
            r = self.nodes.get(h, {})
            if r.get('节点类型') != '症状':
                continue
            f = (r.get('标准性质') or '').strip()
            if not f:
                continue
            for nid2, r2 in self.nodes.items():
                if r2['节点类型'] == '指标' and (r2['标准性质'] or '').strip() == f:
                    out.add(nid2)
        return out

    # ---------- 打分 ----------
    @staticmethod
    def _part_key(p):
        """取部位的末段（泌尿生殖-乳房 → 乳房；五官-鼻/鼻声 → 鼻声）"""
        return ((p or '').split('-')[-1].split('/')[0]).strip()

    def same_concept(self, a, b):
        """两个节点是否描述同一件事（指标取值 vs 症状性质，用于避免双计）。
        性质相同/包含之外，还要求部位相容——否则「尿色｜混血」与「乳房｜乳汁混血」
        只因部位名里都带"尿"字就被误判成同一件事。"""
        na, nb = self.nodes.get(a, {}), self.nodes.get(b, {})
        fa = (na.get('标准性质') or '').strip()
        fb = (nb.get('标准性质') or '').strip()
        if not fa or not fb:
            return False
        ka2 = (na.get('标准部位') or '', fa)
        kb2 = (nb.get('标准部位') or '', fb)
        if frozenset({ka2, kb2}) in self.syn:      # 人工同义表：字面完全不同也算同一概念
            return True
        if not (fa == fb or (len(fa) >= 2 and len(fb) >= 2 and (fa in fb or fb in fa))):
            return False
        pa, pb = na.get('标准部位') or '', nb.get('标准部位') or ''
        if pa == pb:
            return True
        ka, kb = self._part_key(pa), self._part_key(pb)
        return bool(ka) and bool(kb) and ka[0] == kb[0]


    def score(self, g, d, hits):
        units, detail = {}, []
        # 1 普通边（症状 + 指标：S9-16 起指标同样计分）
        cand = []
        for e in self.edges[(g, d)]:
            if e['边类型'] not in ('症状', '指标'):
                continue
            if e['节点ID'] in hits and not e['计分组ID']:
                cand.append((e['节点ID'], float(e['权值']), e['边类型']))
        # 指标与等价症状同时命中只计一次（如 腹围｜大 与 腹部｜增大、血尿与血尿）
        drop = set()
        for i, (a, wa, ta) in enumerate(cand):
            for b, wb, tb in cand[i + 1:]:
                if ta != tb and self.same_concept(a, b):
                    drop.add(a if wa <= wb else b)
        for nid, w, t in cand:
            if nid in drop:
                continue
            units['E:' + nid] = w
            detail.append(('指标' if t == '指标' else '边', self.disp(nid), w))
        # 2/3 或组 / 且组
        # 或组：同一症状可能被多条来源句写进不同的"或"组（200 处），
        # 一个病例里只让它归属「权值最高」的那一组，避免同一体征重复加分。
        org = []
        for r in self.rels[(g, d)]:
            fs = [x for x in r['因素节点ID'].split(';') if x]
            hit = [x for x in fs if x in hits]
            if r['逻辑'].startswith('或'):
                if hit:
                    org.append((float(r['组合权值']), r['关系ID'], set(hit), r['原文']))
            else:
                if hit and len(hit) == len(fs):
                    units[r['关系ID']] = float(r['组合权值'])
                    detail.append(('且组', r['原文'], float(r['组合权值'])))
        used = set()
        alloc = {}
        for W, rid, hs, raw in sorted(org, key=lambda x: -x[0]):
            avail = hs - used
            if not avail:
                continue
            used |= avail
            alloc[rid] = set(avail)
            units[rid] = W
            detail.append(('或组', raw, W))
        # 4 组合（命中后扣回成员普通边，避免叠加）
        for c in self.combos.values():
            if (g, d) not in c['cases'] or c['own'].startswith('背景'):
                continue
            ok = True
            for gi, ids in c['groups'].items():
                if not any(i in hits for i in ids):
                    ok = False
                    break
            if ok and c['groups']:
                units['C:' + c['cid']] = c['w']
                detail.append(('组合', c['raw'], c['w']))
                for gi, ids in c['groups'].items():
                    for i in ids:
                        k = 'E:' + i
                        if k in units:
                            del units[k]
        return round(sum(units.values()), 1), units, detail, alloc

    def disp(self, nid):
        r = self.nodes.get(nid, {})
        return r.get('显示名', nid)

    # ---------- 路由 ----------
    def route_kouyu(self, text):
        """口语说法 → {组: 权重}。
        最长匹配优先（长说法吃掉短说法）；同一标准说法的同义变体只算一次（取最高），
        不同标准说法指向同组则累加——"拉稀+不吃奶"比单独"没精神"更能定位羔羊组。"""
        rest, hit = text, []
        for w in self.kou_by_len:
            if w in rest:
                hit += [(g, wt, std, w) for g, wt, std in self.kou[w]]
                rest = rest.replace(w, '◇')
        by_std = collections.defaultdict(dict)
        for g, wt, std, w in hit:
            by_std[std][g] = max(by_std[std].get(g, 0), wt)
        agg = collections.defaultdict(float)
        spec = {}                      # 组 → 指向它的说法里最"窄"的（覆盖组数越少越特异）
        for std, m in by_std.items():
            cover = len(m)
            for g, wt in m.items():
                agg[g] += wt
                spec[g] = min(spec.get(g, 99), cover)
        agg = {g: min(v, 3.0) for g, v in agg.items()}   # 封顶，防单句堆太多组
        return agg, hit, spec

    def route_groups(self, text, hits, topk=3):
        # 1) 口语主诉（权重最高，优先占位）
        kou, kw_hit, spec = self.route_kouyu(text)
        # 并列时用特异性决胜：「腹围大」只指向 2 个组，比指向 4 个组的「精神差」更能定池
        kgs = [g for g, w in sorted(kou.items(),
                                    key=lambda x: (-x[1], spec.get(x[0], 99), x[0]))
               if w >= 0.4][:topk + 2]
        # 2) 书面主诉
        ent = sorted((k for k in self.entry if k in text), key=len, reverse=True)
        egs = []
        for k in ent[:3]:
            g = self.entry[k]
            if g not in egs:
                egs.append(g)
        # 3) 症状兜底
        best = []
        for g, ds in self.grp_dis.items():
            m = max((self.score(g, d, hits)[0] for d in ds), default=0)
            if m > 0:
                best.append((m, g))
        best.sort(reverse=True)
        sgs = [g for _, g in best[:topk]]

        merged = []
        for g in kgs + egs + sgs:
            if g not in merged:
                merged.append(g)
        how = '+'.join(n for n, lst in (('口语', kgs), ('主诉', egs), ('症状', sgs)) if lst)
        return merged[:topk + 2], (how or '无')

    def _rank(self, groups, hits, topn):
        """在给定组集合内排序。池内疾病同源同口径，分数可比；跨池不混算。"""
        res = {}
        for g in groups:
            for d in self.grp_dis.get(g, []):
                v = self.score(g, d, hits)
                st, units, detail = v[0], v[1], v[2]
                if st <= 0:
                    continue
                if d not in res or st > res[d][0]:
                    res[d] = (st, g, units, detail)
        rank = sorted(res.items(), key=lambda x: -x[1][0])[:topn]
        out = []
        for d, (st, g, units, detail) in rank:
            total = sum(float(e['权值']) for e in self.edges[(g, d)]
                        if e['边类型'] in ('症状', '指标')) or 1
            miss = [self.disp(e['节点ID']) for e in self.edges[(g, d)]
                    if e['边类型'] in ('症状', '指标') and e['节点ID'] not in hits
                    and float(e['权值']) >= 15]
            out.append(dict(disease=d, group=g, score=st, cover=round(st / total, 2),
                            detail=detail, missing=miss[:4]))
        return out

    def diagnose(self, text, group=None, topn=5):
        hits, trace = self.match(text)
        hits = self.expand_measure(hits)          # 症状命中 → 激活同名指标
        groups, how = ([group], '指定') if group else self.route_groups(text, hits)

        # 主诉确定后进入「疾病池」：取路由第一组所属的主诉，展开该主诉下的全部组
        primary_g = groups[0] if groups else ''
        pool = self.pool_of.get(primary_g, [primary_g] if primary_g else [])
        results = self._rank(pool, hits, topn)

        # 其他路由组只作备选，各自池内排序，不与主池混排
        others = []
        seen = set(pool)
        for g in groups[1:]:
            if g in seen:
                continue
            seen.add(g)
            r = self._rank(self.pool_of.get(g, [g]), hits, 3)
            if r:
                others.append(dict(group=g, results=r))

        return dict(hits=[self.disp(h) for h in hits], trace=trace, groups=groups,
                    route=how, pool=pool, results=results, alternatives=others)


if __name__ == '__main__':
    kb = KB()
    r = kb.diagnose('过食精料后4小时发病，瘤胃pH值降低，口腔干燥，反刍减慢')
    for x in r['results']:
        print(x['disease'], x['group'], x['score'], x['cover'])
