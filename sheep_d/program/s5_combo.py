# -*- coding: utf-8 -*-
"""
S5 特征组合成员规范化
====================
特征组合的定位（D1/D2）：**共现加分单元**，不拆边。
本步只做一件事：把组合内的原子症状对齐到 04 的标准节点，方便检索与命中判定。

切分规则（D2）：
  并存组（+）：必须同时命中
  或选组（∨/v/V/，）：命中任一即可
  组合命中 = 所有并存组都命中（组内或选命中其一）

输出：
  ../kb_v3/07_feature_combo_member.csv   组合成员表（逐原子）
  ../kb_v3/08_feature_alias.csv          未能对齐的原子（特征鉴别症状，带归属组合ID）
  ../kb_v3/07b_feature_combo.csv         组合主表（组合ID/原文/疾病/权值/加分条件）
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
KB = os.path.join(ROOT, 'kb_v3')

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

# Step1 修正（R23 P0-1）：并存 + ∧ 与或选 ∨ v 语义不同，不能都当分隔符
AND_SEP = re.compile(r'[+＋∧&]')
OR_SEP = re.compile(r'[∨vV／/，,、;；^~]')

def canon_combo(s):
    """只做符号归一，保留 + 与 ∨ 的区别"""
    s = (s or '').strip()
    s = re.sub(r'[—–―‐]', '-', s)        # 破折号归一
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return s

def rd(name, base=KB):
    p = os.path.join(base, name)
    for e in ('utf-8-sig', 'gbk'):
        try:
            return list(csv.reader(open(p, encoding=e)))
        except Exception:
            continue
    return []

# ---------- 1. 节点索引 ----------
node = rd('04_symptom_dict.csv')
hdr = node[0]
I_ID, I_PART, I_FEAT, I_DISP = 0, 2, 3, 4
I_DF, I_TAG = hdr.index('df（覆盖疾病数）'), 5
by_feat = collections.defaultdict(list)
by_disp = {}
for r in node[1:]:
    if r[1] not in ('症状',):
        continue
    by_feat[r[I_FEAT]].append(r)
    by_disp[r[I_DISP]] = r

# 别名索引（S3b 同义写法 + 低频别名）
alias = {}
for r in rd('S3b_性质标准词表.csv')[1:]:
    if len(r) > 9 and r[9]:
        for a in r[9].split(' / '):
            a = a.strip()
            if a and a not in alias:
                alias[a] = r[1]
for r in rd('S3b_低频性质别名.csv')[1:]:
    if len(r) >= 2 and r[0] and r[0] not in alias:
        alias[r[0]] = ''      # 未挂载，标记为空

# 组合专用别名词典（缩写/背景/待拆）
COMBO_ALIAS = {}
for r in rd('dict_combo_alias.csv', base=BASE)[1:]:
    if r and r[0]:
        COMBO_ALIAS[r[0]] = (r[1] if len(r) > 1 else '', r[2] if len(r) > 2 else '', r[3] if len(r) > 3 else '')

# 组合定向修表（S9：病名式/缺节点/指定节点/指定拆解）
CFIX = {}
for r in rd('dict_combo_fix.csv', base=BASE)[1:]:
    if len(r) >= 4 and r[0] and r[1]:
        tg = [x.strip() for x in (r[3] or '').split('&&') if x.strip()]
        CFIX[(r[0], r[1])] = (r[2].strip(), [tuple(x.split('@')) for x in tg])

# ---------- 1.5 拆分词典（Step3） ----------
PART_LEX = {}
# 病情内节点集：某个 (组,疾病) 在 03 里实际有的节点，用于组合成员"就近对齐"
DISEASE_NODES = collections.defaultdict(set)
with open(os.path.join(KB, '03_edge_weight.csv'), encoding='utf-8-sig') as _f:
    for _r in csv.DictReader(_f):
        if _r['节点ID']:
            DISEASE_NODES[(_r['组'], _r['疾病'])].add(_r['节点ID'])

PART_NODE = collections.defaultdict(list)   # 部位 → [(性质, ID, 显示名)]
for r in node[1:]:
    if r[1] != '症状':
        continue
    seg = r[2].split('-')[-1]
    for x in seg.split('/'):
        if x and len(x) >= 2:
            PART_LEX.setdefault(x, r[2])
    PART_NODE[r[2]].append((r[3], r[I_ID], r[I_DISP]))
PART_LEX.update({'肾': '泌尿生殖-尿', '肾区': '运动-腰背', '口': '五官-口腔黏膜',
                 '口蹄': '五官-口腔黏膜'})
PART_NODE['运动-腰背'].append(('疼痛', '', '运动-腰背｜疼痛'))

# 通用性质父节点索引（04 的 父节点ID 列）：部位 × 通用族 → (父ID, 父显示名)
GEN_FAM = [('炎症', ['炎症', '发炎', '炎']), ('肿胀', ['肿胀', '肿大', '肿', '水肿']),
           ('疼痛', ['疼痛', '痛']), ('出血', ['出血', '渗血']),
           ('功能障碍', ['功能障碍', '障碍']), ('坏死', ['坏死', '坏疽'])]
I_PARENT = hdr.index('父节点ID')
CHILD2PARENT = {}
for r in node[1:]:
    if len(r) > I_PARENT and r[I_PARENT]:
        CHILD2PARENT[r[I_ID]] = r[I_PARENT]
PARENT_IDS = set(CHILD2PARENT.values())
GEN_PARENT = {}      # (部位, 通用族) → (父ID, 父显示名)
for r in node[1:]:
    if r[I_ID] in PARENT_IDS:
        for fam, als in GEN_FAM:
            if r[I_FEAT] in als:
                GEN_PARENT[(r[I_PART], fam)] = (r[I_ID], r[I_DISP])
PART_LEX.update({'齿龈': '五官-口腔黏膜', '口膜': '五官-口腔黏膜', '口腔': '五官-口腔黏膜',
                 '口腔粘膜': '五官-口腔黏膜', '结膜': '五官-眼/结膜', '鼻黏膜': '五官-鼻/鼻腔'})

def match_generic(atom):
    """原子=部位+通用性质（如 口腔粘膜炎症 / 齿龈炎症）→ 命中该部位的通用父节点"""
    for fam, als in GEN_FAM:
        for w in sorted(als, key=len, reverse=True):
            if len(atom) <= len(w) or not atom.endswith(w):
                continue
            pre = atom[:-len(w)]
            part = PART_LEX.get(pre)
            if part and (part, fam) in GEN_PARENT:
                pid, pdisp = GEN_PARENT[(part, fam)]
                return pid, pdisp, '通用父节点(%s)' % fam
    return None

FEAT_LEX = set()
for r in node[1:]:
    if r[1] == '症状' and len(r[3]) >= 2:
        FEAT_LEX.add(r[3])
ONE_FEAT = {'泻': '腹泻', '停': '停止', '硬': '坚实', '大': '增大', '痛': '疼痛',
            '乱': '异常', '弱': '减弱', '缓': '迟缓', '肿': '肿胀', '炎': '炎症'}
AMBIG = {'大', '乱', '硬'}          # 右边还有字则不单独成词
FEAT_SYN = {'坚实': '触硬', '增大': '胀大', '停止': '停', '异常': '障碍',
            '体温升高': '发热', '发热': '发热', '困难': '困难', '炎症': '炎'}
# 自带默认部位的独立性质（无部位时用）
DEFAULT_PART = {'腹泻': '消化-粪便', '下痢': '消化-粪便', '发热': '全身-体温',
                '体温升高': '全身-体温', '脱水': None, '腹痛': '消化-腹痛'}
SYMLEX = {'T↑': '体温升高', 'T↓': '体温下降', '↑': '升高', '↓': '降低'}
SPLIT_LEX = {}
for w in PART_LEX:
    SPLIT_LEX.setdefault(w, '部位')
for w in FEAT_LEX:
    SPLIT_LEX.setdefault(w, '性质')
for w in ONE_FEAT:
    SPLIT_LEX.setdefault(w, '性质(单字)')
for w in SYMLEX:
    SPLIT_LEX.setdefault(w, '符号')

def tokenize(s):
    """最长匹配；歧义单字（大/乱/硬）右边还有字则不单独成词"""
    out, i = [], 0
    while i < len(s):
        best = ''
        for w in SPLIT_LEX:
            if s.startswith(w, i) and len(w) > len(best):
                if w in AMBIG and (i + len(w)) < len(s):
                    continue                      # 右邻检查：不单独成词
                best = w
        if best:
            out.append((best, SPLIT_LEX[best]))
            i += len(best)
        else:
            out.append((s[i], '无'))
            i += 1
    return out

def pair_tokens(tokens):
    """性质向左回溯共享修饰；返回 [(标准部位, 性质词)] 或 None"""
    pairs, pending = [], []
    for w, k in tokens:
        if k == '部位':
            pending.append(w)
        elif k.startswith('性质') or k == '符号':
            feat = ONE_FEAT.get(w, w) if k == '性质(单字)' else (SYMLEX.get(w, w) if k == '符号' else w)
            if not pending:
                dp = DEFAULT_PART.get(feat)
                if dp:
                    pairs.append((dp, feat))
                    continue
                return None
            for p in pending:
                pairs.append((PART_LEX.get(p, p), feat))
            pending = []
        else:
            if pending:
                return None                       # 部位与性质之间夹了无关字符 → 放弃
    if pending:
        return None
    return pairs or None

def node_of(part, feat):
    """在该部位下找含该性质的节点；找不到先试同义词；仍找不到返回空（不瞎猜）"""
    for f0 in (feat, FEAT_SYN.get(feat, '')):
        if not f0:
            continue
        cands = [(f, nid, disp) for f, nid, disp in PART_NODE.get(part, []) if f0 in f]
        if cands:
            return cands[0][1], cands[0][2]
    return '', ''

def expand_glued(atom):
    """待拆粘连串 → [(节点ID, 显示名, 方式)]；拆不动返回 None"""
    toks = tokenize(atom)
    pairs = pair_tokens(toks)
    if not pairs or len(pairs) < 2:
        return None
    res = []
    for p, f in pairs:
        nid, disp = node_of(p, f)
        if not nid:
            return None          # 任一成员无对应节点 → 整串不拆，保持原原子
        res.append((nid, disp, '拆分(%s)' % f))
    return res

# ---------- 2. 提取组合 ----------
grp = {}
for r in rd('fzname_202607021514.csv', base=ROOT)[1:]:
    if len(r) >= 3 and r[0].endswith('group'):
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]
rows = rd('zlfz_202611171039.csv', base=ROOT)[1:]

combos = []      # (原文, 组, 疾病, 权值)
for r in rows:
    if canon(r[2]) != '病特征' or not r[3].strip():
        continue
    L = grp.get(r[-1], [])
    for k in range(min(len(L), 20)):
        j = 4 + k
        if j >= len(r) - 1:
            break
        w = r[j].strip()
        if w.isdigit():
            combos.append((r[3].strip(), r[-1], L[k], int(w)))

# 合并同一组合（多处出现只留一条，权值取最大）
uniq = {}
for raw, g, d, w in combos:
    key = canon_combo(raw)
    if key not in uniq:
        uniq[key] = dict(raw=raw, cases=[], w=w)
    uniq[key]['cases'].append((g, d, w))
    uniq[key]['w'] = max(uniq[key]['w'], w)

# ---------- 3. 切分与匹配 ----------
BG_KW = [('成山羊', '病龄'), ('成年', '病龄'), ('羔羊', '病龄'),
         ('慢发', '病势'), ('急性', '病势'), ('慢', '病势'), ('急', '病势')]
CONN = re.compile(r'^[含和及与]')

def parse_parens(raw):
    """处理「前缀（A+B∨C）后缀」结构 → groups；返回 None 表示无括号或无法解析"""
    s = (raw or '').strip()
    s = re.sub(r'[—–―‐]', '-', s)
    s = re.sub(r'\s+', '', s)          # 保留括号，只归一空白与破折号
    m = re.search(r'[（(](.+?)[）)]', s)
    if not m:
        return None
    pre, inner, suf = s[:m.start()], m.group(1), s[m.end():]
    # 后缀为空（如「口蹄水疱溃烂(含乳房)」）→ 从前缀切出部位段，剩余作共享后缀
    suf_from_pre = False
    if not suf and pre:
        for w in sorted(PART_LEX, key=len, reverse=True):
            if pre.startswith(w) and len(pre) > len(w):
                suf = pre[len(w):]
                suf_from_pre = True
                break
    # 括号内以「含/包括/及」开头 → 表示「包含该部位」，不是并列，拆出按「或」
    contains = bool(re.match(r'^[含包及与]', inner))
    if contains:
        items = [CONN.sub('', x) for x in OR_SEP.split(inner) if x]
        items = [x for x in items if x]
        grp = []
        if pre:
            grp.append(pre if suf_from_pre else pre + suf)
        grp += [x + suf for x in items]
        return [grp] if grp else None
    in_groups = []
    for andp in AND_SEP.split(inner):
        ors = [CONN.sub('', x) for x in OR_SEP.split(andp) if x]
        ors = [x for x in ors if x]
        if ors:
            in_groups.append(ors)
    if not in_groups:
        return None
    out = []
    bg = []
    for kw, cat in BG_KW:          # 全部剥离（不 break），否则「成山羊慢」会残留「慢」
        while kw in pre:
            bg.append('@BG:%s=%s' % (cat, kw))
            pre = pre.replace(kw, '', 1)
    if bg:
        out.append(bg)
    pre = pre.strip()
    if pre and not suf:
        return None                      # 前缀有内容但无共享后缀 → 无法展开
    if pre:
        out.append([pre + suf])          # 前缀本身也是部位（如 口腔粘膜…炎症）
    for g in in_groups:
        out.append([x + suf for x in g])
    return out or None

def split_combo(raw):
    """返回 [[or1, or2], [or3]] —— 外层并存组，内层或选组；元素已做粘连拆分展开"""
    par = parse_parens(raw)
    if par:
        return par
    s = canon_combo(raw)
    groups = []
    for and_part in AND_SEP.split(s):
        if not and_part:
            continue
        ors = [a for a in OR_SEP.split(and_part) if a]
        if ors:
            groups.append(ors)
    return groups

# 组合级部位：组合原文里出现唯一部位词时，成员优先/只在该部位下对齐
PARTWORDS = {}
for _p in PART_NODE:
    for _seg in _p.split('/'):
        _name = _seg.split('-')[-1]
        if len(_name) >= 2:
            PARTWORDS.setdefault(_name, set()).add(_p)


def combo_part(raw):
    hits = set()
    for w, ps in PARTWORDS.items():
        if w in raw:
            hits |= ps
    return next(iter(hits)) if len(hits) == 1 else ''


def node_by(part, feat):
    for f_, i_, d_ in PART_NODE.get(part, []):
        if f_ == feat:
            return i_, d_
    return '', ''


def match_atom(atom):
    """返回 (节点ID, 显示名, 匹配方式)"""
    if atom.startswith('@BG:'):
        return '', '', '背景'
    if atom in COMBO_ALIAS:
        tgt, kind, _ = COMBO_ALIAS[atom]
        if kind in ('背景', '待拆'):
            return '', '', kind
        if tgt:
            if tgt in by_feat:
                best = max(by_feat[tgt], key=lambda r: int(r[I_DF]))
                return best[I_ID], best[I_DISP], '组合别名'
            for f_, lst in by_feat.items():
                if tgt == f_ or tgt in f_ or f_ in tgt:
                    best = max(lst, key=lambda r: int(r[I_DF]))
                    return best[I_ID], best[I_DISP], '组合别名(模糊)'
    if atom in by_feat:
        cand = by_feat[atom]
        best = max(cand, key=lambda r: int(r[I_DF]))
        return best[I_ID], best[I_DISP], '性质精确'
    if atom in alias and alias[atom]:
        target = alias[atom]
        if target in by_feat:
            best = max(by_feat[target], key=lambda r: int(r[I_DF]))
            return best[I_ID], best[I_DISP], '别名'
    if atom in by_disp:
        r = by_disp[atom]
        return r[I_ID], r[I_DISP], '显示名精确'
    g = match_generic(atom)
    if g:
        return g
    # 包含匹配：原子包含节点性质，或节点性质包含原子
    cands = []
    for f, lst in by_feat.items():
        if len(f) >= 2 and (f in atom or (len(atom) >= 2 and atom in f)):
            cands.extend(lst)
    if cands:
        best = max(cands, key=lambda r: int(r[I_DF]))
        return best[I_ID], best[I_DISP], '包含匹配'
    return '', '', '未对齐'

# ---------- 09 因素共现（用于跨类别去重：同一事实只在一处计分） ----------
COOC_TXT = {}      # 共现ID -> {'raw':..., 'keys':{(组,疾病)}}（只取「且」型，或型为同源并列不参与去重）
for r in list(csv.reader(open(os.path.join(KB, '09_因素关系.csv'), encoding='utf-8-sig')))[1:]:
    if not r or not r[0] or not r[1].startswith('且'):
        continue
    d0 = COOC_TXT.setdefault(r[0], {'raw': r[8], 'keys': set()})
    d0['keys'].add((r[2], r[3]))

def _bg(x):
    y = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', canon_combo(x or ''))
    return set(y[i:i + 2] for i in range(len(y) - 1)) or {y}

def cooc_dup(raw, cases):
    """组合原文与某条 09 共现高度相似，且 (组,疾病) 有交集 → 判为重复，由 09 计分"""
    A = _bg(raw)
    best = None
    for cid, d0 in COOC_TXT.items():
        B = _bg(d0['raw'])
        j = len(A & B) / len(A | B) if A | B else 0
        if j < 0.7:
            continue
        if not (d0['keys'] & cases):
            continue
        if best is None or j > best[1]:
            best = (cid, j)
    return best

f7 = open(os.path.join(KB, '07_feature_combo_member.csv'), 'w', encoding='utf-8-sig', newline='')
w7 = csv.writer(f7)
w7.writerow(['组合ID', '组合原文', '序号', '并存组', '或选组', '原子原文', '节点ID', '节点显示名',
             '匹配方式', '所属组（示例）', '所属疾病（示例）', '组合权值'])
f8 = open(os.path.join(KB, '08_feature_alias.csv'), 'w', encoding='utf-8-sig', newline='')
w8 = csv.writer(f8)
w8.writerow(['组合ID', '组合原文', '原子原文', '问题', '建议', '所属组', '所属疾病'])
f7b = open(os.path.join(KB, '07b_feature_combo.csv'), 'w', encoding='utf-8-sig', newline='')
w7b = csv.writer(f7b)
w7b.writerow(['组合ID', '组合原文', '原子数', '并存组数', '组合权值', '加分触发条件',
              '前提条件', '出现次数', '涉及疾病数', '对应共现ID', '计分归属', '归档状态'])

stat = collections.Counter()
ci = 0
for key, info in sorted(uniq.items()):
    ci += 1
    cid = 'C%04d' % ci
    groups = split_combo(info['raw'])
    # 粘连串（如 T↑泻）拆出的多个因素属于「且」：各自独立成一个并存组
    units = []            # [(并存组号, 组号, 或选号, 原子, 单个成员或 None)]
    glued = {}            # (组号, 或选号, 原子) -> [成员显示名]
    for gi, g in enumerate(groups, 1):
        for oi, atom in enumerate(g, 1):
            mem = expand_glued(atom)
            if mem and len(mem) >= 2:
                glued[(gi, oi, atom)] = [m[1] for m in mem]
                for m in mem:
                    units.append((len(units) + 1, gi, oi, atom, m))
            else:
                units.append((len(units) + 1, gi, oi, atom, None))
    n_units = len(units)
    atoms_total = sum(len(g) for g in groups)

    # 触发条件：组内「或」、组间「且」；粘连拆出的因素之间是「且」
    conds = []
    for gi, g in enumerate(groups, 1):
        parts = []
        for oi, atom in enumerate(g, 1):
            if atom.startswith('@BG:'):
                continue
            if (gi, oi, atom) in glued:
                parts.append('(' + ' 且 '.join(glued[(gi, oi, atom)]) + ')')
            else:
                parts.append(atom)
        if not parts:
            continue
        conds.append(parts[0] if len(parts) == 1 else '(' + ' 或 '.join(parts) + ')')
    cond_txt = ' 且 '.join(conds) if len(conds) > 1 else (conds[0] if conds else '')

    ok_n = 0
    n_bg = 0
    n_todo = 0
    pre_list = []
    _used = set()
    for (uidx, gi, oi, atom, mem) in units:
        g0, d0, w0 = info['cases'][0]
        if atom.startswith('@BG:'):
            pre_list.append(atom[4:])
            continue
        if mem is not None:
            nid, disp, how = mem
            stat['拆分'] += 1
            w7.writerow([cid, info['raw'], '%d-%d.%d' % (gi, oi, uidx), uidx, oi,
                         atom, nid, disp, how, g0, d0, info['w']])
            ok_n += 1
            continue
        fx = CFIX.get((cid, atom))
        if fx:
            act, tgts = fx
            if act == '病名':
                stat['病名式不计分'] += 1
                w7.writerow([cid, info['raw'], '%d-%d' % (gi, oi), uidx, oi,
                             atom, '', '', '病名式·不计分', g0, d0, info['w']])
                continue
            if act == '背景':
                pre_list.append('背景:%s' % atom)
                n_bg += 1
                w7.writerow([cid, info['raw'], '%d-%d' % (gi, oi), uidx, oi,
                             atom, '', '', '背景', g0, d0, info['w']])
                continue
            if act == '缺节点':
                stat['缺节点'] += 1
                w7.writerow([cid, info['raw'], '%d-%d' % (gi, oi), uidx, oi,
                             atom, '', '', '缺节点·待补', g0, d0, info['w']])
                w8.writerow([cid, info['raw'], atom, '缺节点', '需补该部位性质节点后再对齐', g0, d0])
                continue
            if act == '拆解':
                for j, (pp, ff) in enumerate(tgts):
                    _i2, _d2 = node_by(pp, ff)
                    w7.writerow([cid, info['raw'], '%d-%d%s' % (gi, oi, chr(97 + j)), uidx, oi,
                                 '%s·%s' % (atom, ff), _i2, _d2,
                                 '定向拆解' if _i2 else '拆解缺节点', g0, d0, info['w']])
                    if _i2:
                        ok_n += 1
                stat['定向拆解'] += 1
                continue
            if act == '节点':
                _i2, _d2 = node_by(*tgts[0])
                if _i2:
                    nid, disp, how = _i2, _d2, '定向对齐'
                    stat['定向对齐'] += 1
                else:
                    nid, disp, how = '', '', '缺节点·待补'
                    stat['缺节点'] += 1
            else:
                nid, disp, how = match_atom(atom)
        else:
            nid, disp, how = match_atom(atom)
        _pref = set()
        for _c in info['cases']:
            _pref |= DISEASE_NODES.get((_c[0], _c[1]), set())
        _cp = combo_part(info['raw'])
        _local = any(k in atom or (disp and k in disp.split('｜')[-1])
                     for k in ('红肿', '肿胀', '肿', '水疱', '脓疱', '溃疡', '溃烂', '烂',
                               '结痂', '痂', '丘疹', '疹', '结节', '疼痛', '痛', '充血',
                               '渗出', '坏死', '出血', '瘙痒', '脱毛', '硬结'))
        if _cp and _local and (not disp or disp.split('｜')[0] != _cp):
            _feat = disp.split('｜')[-1] if disp else atom
            _same = [(f_, i_, d_) for f_, i_, d_ in PART_NODE.get(_cp, [])
                     if _feat in f_ or f_ in _feat]
            if _same:
                _b = max(_same, key=lambda x: len(x[0]))
                nid, disp, how = _b[1], _b[2], '组合部位对齐'
            elif nid:
                nid, disp, how = '', '', '未对齐'
        if nid and _pref and nid not in _pref:
            _feat = disp.split('｜')[-1]
            _alt = [r for r in by_feat.get(_feat, []) if r[I_ID] in _pref]
            if _alt:
                _b = max(_alt, key=lambda r: int(r[I_DF]))
                nid, disp, how = _b[I_ID], _b[I_DISP], '病情内节点优先'
        if nid:
            if nid in _used:            # 同一组合内同一节点只计一次
                stat['同组合重复成员'] += 1
                continue
            _used.add(nid)
        stat[how] += 1
        if how == '背景' and atom in COMBO_ALIAS:
            pre_list.append('背景:%s' % atom)
        w7.writerow([cid, info['raw'], '%d-%d' % (gi, oi), uidx, oi,
                     atom, nid, disp, how, g0, d0, info['w']])
        if how == '背景':
            n_bg += 1
        elif how == '待拆':
            n_todo += 1
        if not nid:
            tip = ('组合内背景要素，不进症状成员（作为加分前提约束）' if how == '背景'
                   else '需拆解后再对齐' if how == '待拆'
                   else '若为独立症状→新增节点（需定等级/权值）；否则并入同义写法')
            w8.writerow([cid, info['raw'], atom, how, tip, g0, d0])
        else:
            ok_n += 1
    n_sym = atoms_total - n_bg
    if n_todo:
        stt = '含待拆原子 %d 个' % n_todo
    elif ok_n == n_sym:
        stt = '成员全对齐' + ('（另含背景前提 %d）' % n_bg if n_bg else '')
    else:
        stt = '部分待补（%d/%d）' % (ok_n, n_sym)
    cases = {(c[0], c[1]) for c in info['cases']}
    dp = cooc_dup(info['raw'], cases)
    only_bg = (n_sym <= 0)
    w7b.writerow([cid, info['raw'], atoms_total, n_units, info['w'], cond_txt,
                  ' / '.join(dict.fromkeys(pre_list)),
                  len(info['cases']), len({c[1] for c in info['cases']}),
                  dp[0] if dp else '',
                  ('09共现（由共现单元计分）' if dp
                   else '背景（全背景成员，不参与共现加分）' if only_bg else '07组合'),
                  stt + ('｜与%s重复' % dp[0] if dp else '')])

f7.close(); f8.close(); f7b.close()

# ---------- 命中要求对照（P2-1）----------
cm = collections.defaultdict(list)
for r in csv.reader(open(os.path.join(KB, '07_feature_combo_member.csv'), encoding='utf-8-sig')):
    if r and r[0].startswith('C') and r[0] != '组合ID':
        cm[r[0]].append(r)
f9 = open(os.path.join(KB, '07c_命中要求对照.csv'), 'w', encoding='utf-8-sig', newline='')
w9 = csv.writer(f9)
w9.writerow(['组合ID', '组合原文', '并存组数', '成员数', '其中背景前提', '其中待拆',
             '实际可判定成员数', '最小需命中组数', '拆分产生成员'])
for r in csv.reader(open(os.path.join(KB, '07b_feature_combo.csv'), encoding='utf-8-sig')):
    if not r or not r[0].startswith('C'):
        continue
    cid = r[0]
    ms = cm.get(cid, [])
    n_bg = sum(1 for x in ms if x[8] == '背景')
    n_td = sum(1 for x in ms if x[8] == '待拆')
    n_sp = sum(1 for x in ms if x[8].startswith('拆分'))
    ok = len(ms) - n_bg - n_td
    w9.writerow([cid, r[1], r[3], len(ms), n_bg, n_td, ok, r[3], n_sp])
f9.close()

tot = sum(stat.values())
print('特征组合 %d 个，原子 %d 个' % (len(uniq), tot))
print('  匹配：' + ' / '.join('%s %d(%.0f%%)' % (k, v, 100 * v / tot) for k, v in stat.most_common()))
print('  已对齐 %.1f%%；未对齐 %d 个写入 08_feature_alias' %
      (100 * (tot - stat['未对齐']) / tot, stat['未对齐']))
