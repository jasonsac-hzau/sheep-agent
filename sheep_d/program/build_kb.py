# -*- coding: utf-8 -*-
"""
羊病知识图谱 · 融合表生成器 v2
================================================
输入（上级目录）：start.csv(GBK) / fzname_202607021514.csv / zlfz_202611171039.csv
配置（本目录）：dict_part.csv / dict_feature.csv / dict_fragment.csv / pinyin_first.csv
输出：../<out>/01..07.csv

用法：
    python build_kb.py                 # 1group 样例，输出 ../kb_sample
    python build_kb.py --out=kb_v2     # 指定输出目录
    python build_kb.py --all           # 全量 66 组

关键规则
--------
1) 节点 = (标准部位, 标准性质)。同义写法归一后自动合并为同一节点，
   原文写法保留在 04 的“同义写法”列，可随时追溯。
2) 权值挂在 (组, 疾病, 节点) 条件边上，不折叠。
3) 病特征（特征性组合）先拆成 并存组(AND) × 或选组(OR) × 原子症状，再逐个映射：
   - 全部可对应 且 全 AND → 拆解为标准边，原复合边计分权重置 0
   - 全部可对应 但 含 OR → 保留复合节点（类型=特征组合）
   - 任一分项不可对应   → 记为“特征组合鉴别症状”节点，保留原权值
   - 单症状（非组合）   → 直接还原为普通症状节点
4) 同一 (组, 疾病, 节点) 只保留一条计分边；拆解产生的重复项自动跳过，不重复计分。
5) 排序：组（自然序）→ 疾病（拼音序）→ 部位排序键 → 性质标准；删除行置于组末。
"""
import csv, re, os, sys, math, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT_NAME = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--out=')), 'kb_sample')
OUT = os.path.join(ROOT, OUT_NAME)
os.makedirs(OUT, exist_ok=True)
ALL = '--all' in sys.argv
GROUPS = None if ALL else ['1group']

def rd(name, enc='utf-8-sig'):
    return list(csv.reader(open(os.path.join(BASE, name), encoding=enc)))

def wr(name):
    return csv.writer(open(os.path.join(OUT, name), 'w', encoding='utf-8-sig', newline=''))

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

def natural_group(g):
    m = re.match(r'(\d+)(?:-(\d+))?', g)
    return (int(m.group(1)), int(m.group(2) or 0), g) if m else (999, 0, g)

# ============ 配置 ============
PART, SYS, NTYPE, PORD = {}, {}, {}, {}
for r in rd('dict_part.csv')[1:]:
    if not r or not r[0]:
        continue
    k = canon(r[0])
    PART[k] = r[1]; SYS[k] = r[2]; NTYPE[k] = r[3]
    PORD[k] = int(r[5]) if len(r) > 5 and r[5] else 9999
META = {k for k, v in NTYPE.items() if v == '背景'}
PORD_STD = {}
for k, v in PART.items():
    if k in PORD:
        PORD_STD[v] = min(PORD_STD.get(v, 9999), PORD[k])

FEAT = {}
for r in rd('dict_feature.csv')[1:]:
    if r and r[0]:
        FEAT[(canon(r[0]), canon(r[1]))] = (r[2], r[3], r[4])

ALIAS = {}
for r in rd('dict_fragment.csv')[1:]:
    if r and r[0]:
        ALIAS[canon(r[0])] = (canon(r[1]), canon(r[2]), r[3], r[4])

PIN = {r[0]: r[1] for r in rd('pinyin_first.csv')[1:] if r and r[0]}

# ============ 数据 ============
start = {r[2]: {'id': r[0], 'name': r[1], 'cls': r[3]}
         for r in list(csv.reader(open(os.path.join(ROOT, 'start.csv'), encoding='gbk')))[1:] if len(r) >= 4}
grp = {}
for r in list(csv.reader(open(os.path.join(ROOT, 'fzname_202607021514.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) >= 3:
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]
rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]

def cells(r, n):
    out = []
    for i in range(min(n, 20)):
        j = 4 + i
        if j >= len(r) - 1:
            break
        v = r[j].strip()
        if v.isdigit():
            out.append((i + 1, int(v)))
    return out

# ============ 标准化 ============
def std_of(rawp, rawf):
    cp, cf = canon(rawp), canon(rawf)
    part = PART.get(cp, cp)                 # 未映射的也退回 canon 形式，保证破折号变体能合并
    f = FEAT.get((cp, cf))
    if f:
        return part, f[0], f[1], f[2]
    return part, cf, '未归一（全量时补映射）', ''

BG_PARTS = {PART[m] for m in META if m in PART}
raw_variants = collections.defaultdict(set)
std_meta = {}
for r in rows:
    if not r[3].strip() or canon(r[2]) == '病特征':
        continue          # 病特征另行作为组合节点处理，不进入症状节点池
    sp, sf, note, act = std_of(r[2], r[3])
    raw_variants[(sp, sf)].add('%s|%s' % (r[2].strip(), r[3].strip()))
    std_meta[(sp, sf)] = act

sym_keys = sorted(k for k in raw_variants if k[0] not in BG_PARTS)
bg_keys = sorted(k for k in raw_variants if k[0] in BG_PARTS)
ID = {}
for i, k in enumerate(sym_keys, 1):
    ID[k] = 'S%04d' % i
for i, k in enumerate(bg_keys, 1):
    ID[k] = 'B%04d' % i

# ============ 全局 df ============
df = collections.defaultdict(set)
for r in rows:
    if not r[3].strip():
        continue
    L = grp.get(r[-1], [])
    sp, sf, _, _ = std_of(r[2], r[3])
    for col, _ in cells(r, len(L)):
        df[(sp, sf)].add(L[col - 1])
N = len({d for v in grp.values() for d in v})

# ============ 特征组合解析 ============
def split_combo(raw):
    s = raw.strip()
    s = re.sub(r'[（(][^）)]*[）)]', '', s)
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[vV∨∧^]', '|', s)
    hard = [p for p in s.split('+') if p.strip()]
    out = []
    for h in hard:
        alts = [a.strip() for a in h.split('|') if a.strip()]
        if len(hard) == 1 and len(alts) == 1 and '-' in alts[0]:
            sub = [a.strip() for a in alts[0].split('-') if a.strip()]
            if len(sub) > 1:
                out += [(x, [x]) for x in sub]
                continue
        out.append((h, alts))
    return out

def atomize(frag):
    """贪心最长匹配；未覆盖部分单独成段（保留为待映射原子，不整体放弃）"""
    s = frag.strip()
    atoms, i, buf = [], 0, ''
    while i < len(s):
        best = None
        for a in ALIAS:
            if a and s.startswith(a, i) and (best is None or len(a) > len(best)):
                best = a
        if best:
            if buf:
                atoms.append(buf); buf = ''
            atoms.append(best); i += len(best)
        else:
            buf += s[i]; i += 1
    if buf:
        atoms.append(buf)
    return atoms or [frag]

def resolve(atom):
    a = canon(atom)
    if a in ALIAS:
        op, of_, m, _ = ALIAS[a]
        sp, sf, _, _ = std_of(op, of_)
        if (sp, sf) in ID:
            return (sp, sf, ID[(sp, sf)], m)
    cand = [k for k in ID if k[1] == a]
    if len(cand) == 1:
        return (cand[0][0], cand[0][1], ID[cand[0]], '性质精确')
    cand = [k for k in ID if a and a in k[1] and len(k[1]) - len(a) <= 3]
    if len(cand) == 1:
        return (cand[0][0], cand[0][1], ID[cand[0]], '性质包含')
    return None

combos = sorted({canon(r[3]) for r in rows if r[2].strip() == '病特征' and r[3].strip()})
combo_defs = {}
for ci, ck in enumerate(combos, 1):
    raw = next(r[3].strip() for r in rows if r[2].strip() == '病特征' and canon(r[3]) == ck)
    gs = []
    for h, alts in split_combo(raw):
        gs.append((h, [atomize(a) for a in alts]))
    planar = all(len(x[1]) == 1 for x in gs)
    atoms = [at for g in gs for alt in g[1] for at in alt]
    res = [resolve(a) for a in atoms]
    ok = all(res)
    verdict = ('单症状（非组合）' if len(atoms) == 1 and ok else
               '可拆解' if ok and planar else
               '可对应但含OR' if ok else '不可完全对应')
    combo_defs[ck] = dict(cid='CMB%03d' % ci, raw=raw, groups=gs, atoms=atoms,
                          res=res, ok=ok, planar=planar, verdict=verdict)
CID = {k: v['cid'] for k, v in combo_defs.items()}

# ============ 01 入口表 ============
ent = wr('01_entry.csv')
ent.writerow(['id', '组名', '自然序', '主诉原文', '主诉短语（拆分）', '分流标记', '系统大类',
              '组内疾病数', '同义词（待补）', '复核标记'])
dupname = collections.Counter(v['name'] for v in start.values())
issues = {
    '3-1group': '成员表重复粘贴两遍（24项，vnumber=12），v13起为幻影',
    '11group': '主诉过笼统（"神经症状"等于不分类）',
    '16group': '把病名当主诉（含"子宫炎"）',
    '27-1group': '与27-2group名称完全相同，缺分流后缀',
    '27-2group': '与27-1group名称完全相同，缺分流后缀',
    '33-1group': '跨4个系统混装（腹泻/反刍/舌/粪臭）',
    '46-1group': '与46-2group名称完全相同，且均标"传染病"',
    '46-2group': '与46-1group名称完全相同，且均标"传染病"',
}
for gname in sorted(start, key=natural_group):
    v = start[gname]; nm = v['name']
    m = re.search(r'[（(]([^）)]*)[）)]$', nm)
    tag = m.group(1) if m else ''
    body = re.sub(r'[（(][^）)]*[）)]$', '', nm)
    phrases = [p.strip() for p in re.split(r'[或且]', body) if p.strip()]
    flag = issues.get(gname, '')
    if dupname[nm] > 1 and gname not in issues:
        flag = '与其他组主诉重名'
    n1, n2, _ = natural_group(gname)
    ent.writerow([v['id'], gname, '%d.%d' % (n1, n2), nm, ' / '.join(phrases), tag,
                  v['cls'], len(grp.get(gname, [])), '', flag])

# ============ 02 组成员 ============
mem = wr('02_group_member.csv')
mem.writerow(['组名', '起始主诉', '组内原序号', '疾病标准名', '拼音序位次', '是否重复条目', '备注'])
for gname in (GROUPS or sorted(grp, key=natural_group)):
    names = grp[gname]
    order = sorted(range(len(names)), key=lambda i: (PIN.get(names[i][0], names[i][0]), names[i]))
    rank = {i: p + 1 for p, i in enumerate(order)}
    for i, d in enumerate(names, 1):
        mem.writerow([gname, start.get(gname, {}).get('name', ''), i, d, rank[i - 1], '否', ''])

# ============ 生成边 ============
LV = {5: '弱', 10: '中', 15: '强', 20: '强', 25: '很强', 30: '很强', 35: '特征性', 40: '特征性'}
recs, seen = [], set()

def add(g, dis, nid, ntype, part, feat, name, raw, w, sw, ev, cid, dw, note, no, act):
    key = (g, dis, nid) if nid else None
    if key and key in seen:
        return False
    if key:
        seen.add(key)
    recs.append(dict(g=g, dis=dis, nid=nid, ntype=ntype, part=part, feat=feat, name=name,
                     raw=raw, w=w, sw=sw, ev=ev, cid=cid, dw=dw, note=note, no=no, act=act))
    return True

target_groups = GROUPS or sorted(grp, key=natural_group)
for gname in target_groups:
    L = grp.get(gname, [])
    for r in rows:
        if r[-1] != gname:
            continue
        no, rp, rf = r[0], r[2].strip(), r[3].strip()
        if not rf:
            add(gname, '', '', '', PART.get(canon(rp), rp), '', '【空症状】', '', '', '', '',
                '', '', '删除：症状为空（全表231行，已确认）', no, '删除')
            continue
        if canon(rp) == '病特征':
            continue
        sp, sf, note, act = std_of(rp, rf)
        ntype = '占位符' if act == '删除' else ('背景' if act == '背景' else '症状')
        name = ('【背景】%s｜%s' % (sp, sf)) if ntype == '背景' else '%s｜%s' % (sp, sf)
        cs = cells(r, len(L))
        if not cs:
            add(gname, '', ID.get((sp, sf), ''), ntype, sp, sf, name, '%s|%s' % (rp, rf),
                '', '', '', '', '', note, no, '删除：无任何权值')
            continue
        for col, wv in cs:
            if act == '删除':
                add(gname, L[col - 1], '', ntype, sp, sf, name, '%s|%s' % (rp, rf), wv, '', '',
                    '', '', note, no, '删除：占位符')
            else:
                add(gname, L[col - 1], ID.get((sp, sf), ''), ntype, sp, sf, name,
                    '%s|%s' % (rp, rf), wv, wv, LV.get(wv, ''), '', '',
                    note, no, '待复核' if act == '复核' else '保留')

for gname in target_groups:
    L = grp.get(gname, [])
    for r in rows:
        if r[-1] != gname or r[2].strip() != '病特征' or not r[3].strip():
            continue
        cd = combo_defs[canon(r[3])]
        cs = cells(r, len(L))
        if not cs:
            continue
        if cd['verdict'] == '单症状（非组合）':
            sp, sf, nid, m = cd['res'][0]
            for col, wv in cs:
                add(gname, L[col - 1], nid, '症状', sp, sf, '%s｜%s' % (sp, sf), cd['raw'],
                    wv, wv, LV.get(wv, ''), cd['cid'], '单症状，已还原为普通症状节点',
                    '病特征槽位内的单一症状；匹配方式：' + m, r[0], '保留（类型改判：背景→症状）')
        elif cd['verdict'] == '可拆解':
            k = len(cd['atoms'])
            for col, wv in cs:
                dis = L[col - 1]
                add(gname, dis, CID[canon(r[3])], '特征组合', '特征性组合', cd['raw'],
                    '【特征组合】' + cd['raw'], cd['raw'], wv, 0, LV.get(wv, ''), cd['cid'],
                    '已拆解，本行不计分', '', r[0], '拆解：原边计分置0')
                for atom, x in zip(cd['atoms'], cd['res']):
                    okadd = add(gname, dis, x[2], '症状', x[0], x[1], '%s｜%s' % (x[0], x[1]),
                                atom, wv, wv / k, LV.get(wv, ''), cd['cid'],
                                '拆解生成（权值÷%d）' % k, '匹配方式：' + x[3], r[0], '拆解生成')
                    if not okadd:
                        recs.append(dict(g=gname, dis=dis, nid='', ntype='跳过', part=x[0],
                                         feat=x[1], name='【拆解跳过】%s｜%s' % (x[0], x[1]),
                                         raw=atom, w=wv, sw='', ev='', cid=cd['cid'],
                                         dw='该节点已有普通边，跳过以免重复计分',
                                         note='匹配方式：' + x[3], no=r[0], act='跳过'))
        else:
            ntype = '特征组合鉴别症状' if cd['verdict'] == '不可完全对应' else '特征组合'
            detail = '；'.join('%s→%s' % (a, ('%s｜%s' % (x[0], x[1]) if x else '未对应'))
                              for a, x in zip(cd['atoms'], cd['res']))
            for col, wv in cs:
                add(gname, L[col - 1], CID[canon(r[3])], ntype, '特征性组合', cd['raw'],
                    '【特征组合】' + cd['raw'], cd['raw'], wv, wv, LV.get(wv, ''), cd['cid'],
                    '不可完全对应，整体保留为鉴别节点' if ntype == '特征组合鉴别症状'
                    else '分项全部可对应，但含或选结构，不拆边', detail, r[0], '保留')

# ============ 排序 ============
def dsort(d):
    d = d or '～'
    return (PIN.get(d[0], d[0]), d)

def norder(nid):
    return 9 if not nid else (0 if nid.startswith('S') else (1 if nid.startswith('B') else 2))

recs.sort(key=lambda x: (natural_group(x['g']), dsort(x['dis']),
                         1 if x['act'].startswith('删除') else 0,
                         norder(x['nid']), PORD_STD.get(x['part'], 9999),
                         x['part'] or '', x['feat'] or '', str(x['no'])))

edge = wr('03_edge_weight.csv')
edge.writerow(['边ID', '组名', '疾病', '节点ID', '节点类型', '部位标准', '性质标准', '标准名',
               '原文（部位|性质）', '条件权值', '计分权重', '证据强度', '组合ID', '拆解状态',
               '规范化标记', '来源行号', '处置'])
eid = 0
for x in recs:
    if x['sw'] != '' and x['act'] != '跳过':
        eid += 1
        bid = 'E%04d' % eid
    else:
        bid = '-'
    edge.writerow([bid, x['g'], x['dis'], x['nid'], x['ntype'], x['part'], x['feat'], x['name'],
                   x['raw'], x['w'], ('%.2f' % x['sw']) if x['sw'] != '' else '', x['ev'],
                   x['cid'], x['dw'], x['note'], x['no'], x['act']])

# ============ 04 节点字典 ============
used = {x['nid'] for x in recs if x['nid']}
nodes = {}
for k in raw_variants:
    nid = ID.get(k)
    if not nid or nid not in used:
        continue
    act = std_meta.get(k, '')
    nodes[nid] = dict(key=k, part=k[0], feat=k[1],
                      ntype='占位符' if act == '删除' else ('背景' if k[0] in BG_PARTS else '症状'),
                      note=FEAT.get(k, ('', '', ''))[1] if k in FEAT else '')
for ck, cid in CID.items():
    cd = combo_defs[ck]
    if cd['verdict'] == '单症状（非组合）':
        continue          # 已还原为普通症状节点，不再保留组合节点
    nodes[cid] = dict(key=None, part='特征性组合', feat=cd['raw'],
                      ntype='特征组合鉴别症状' if cd['verdict'] == '不可完全对应' else '特征组合',
                      note=cd['verdict'])

def dispname(v):
    if v['ntype'].startswith('特征组合'):
        return '【特征组合】' + v['feat']
    if v['ntype'] == '背景':
        return '【背景】%s｜%s' % (v['part'], v['feat'])
    return '%s｜%s' % (v['part'], v['feat'])

dic = wr('04_symptom_dict.csv')
dic.writerow(['节点ID', '节点类型', '部位标准', '性质标准', '标准名',
              '同义写法（全库，已合并为同一节点）', '写法数', '全库df', '全库IDF', '规范化标记'])
for nid in sorted(nodes):
    v = nodes[nid]
    d = df.get(v['key'], set()) if v['key'] else set()
    idf = math.log(N / len(d)) if d else float('nan')
    syn = sorted(raw_variants.get(v['key'], [])) if v['key'] else []
    dic.writerow([nid, v['ntype'], v['part'], v['feat'], dispname(v), ' ； '.join(syn), len(syn),
                  len(d), ('%.2f' % idf) if d else '', v['note']])

# ============ 05 条件权值 vs 全局 IDF ============
cond = collections.defaultdict(dict)
for x in recs:
    if x['nid'] and x['sw'] not in ('', None) and x['ntype'] in ('症状', '背景'):
        cond[x['nid']][x['dis']] = cond[x['nid']].get(x['dis'], 0) + x['sw']

gl = wr('05_global_weight.csv')
gl.writerow(['节点ID', '标准名', '节点类型', '组内条件权值（按疾病）', '全库df', '全库IDF',
             '本组之外还出现于', '一致性判断'])
for nid in sorted(nodes, key=lambda n: -(max(cond.get(n, {}).values()) if cond.get(n) else 0)):
    v = nodes[nid]
    d = df.get(v['key'], set()) if v['key'] else set()
    idf = math.log(N / len(d)) if d else float('nan')
    c = cond.get(nid, {})
    within = ', '.join('%s=%g' % (a, b) for a, b in sorted(c.items(), key=lambda x: -x[1]))
    if v['ntype'].startswith('特征组合'):
        judge = '特征组合节点：组合整体，df 无定义'
    elif v['ntype'] == '占位符':
        judge = '占位符，不参与权重计算'
    elif not d:
        judge = '无全局数据'
    elif len(d) == 1:
        judge = 'df=1：全库仅1个疾病具备。真特异则IDF最高正确；若属同义未归一则需合并'
    else:
        outside = sorted(d - set(c))
        judge = '组内独有，可安全合并' if not outside else '跨组出现%d病：条件权值随鉴别集变化，禁止折叠' % len(outside)
    outside = sorted(d - set(c)) if d else []
    gl.writerow([nid, dispname(v), v['ntype'], within, len(d), ('%.2f' % idf) if d else '',
                 '、'.join(outside[:6]) + ('…' if len(outside) > 6 else ''), judge])

# ============ 06 组内打分演示 ============
if not ALL:
    NAME = {nid: dispname(v) for nid, v in nodes.items()}
    W_ = collections.defaultdict(dict)
    for x in recs:
        if x['nid'] and x['sw'] not in ('', None):
            W_[x['nid']][x['dis']] = W_[x['nid']].get(x['dis'], 0) + x['sw']

    def fid(kw):
        hits = [nid for nid, nm in NAME.items() if kw in nm]
        return hits[0] if hits else None

    CASES = [
        ('病例1 成年羊：耳廓结痂出血+甩耳+口唇脓疱+蹄部热肿烂', '羊传染性脓疱病',
         ['五官-耳廓｜龟裂', '五官-耳｜甩耳', '五官-鼻镜｜丘疹', '运动-蹄部｜蹄部热', '五官-口唇｜唇肿大']),
        ('病例2 育肥羊：耳鼻发凉+腹胀+过食后发病+反刍停止+呻吟', '瘤胃酸中毒',
         ['五官-耳｜耳部发凉', '五官-鼻｜鼻端发凉', '消化-腹围｜腹围增大', '发病时机｜过食后',
          '消化-反刍行为｜反刍减少', '发声-呻吟叫声｜呻吟']),
        ('病例3 妊娠后期母羊：呼出气酮味+尿丙酮味+唇颤+视力减弱', '酮病',
         ['鼻-呼出气｜呼出气酮味', '泌尿-尿气味｜尿液丙酮气味', '五官-口唇｜唇颤', '五官-视力｜视力减弱']),
        ('病例4 羊群：瞳孔缩小+多汗+肌纤维震颤+流涎带泡沫+误食农药', '有机磷中毒',
         ['五官-瞳孔｜瞳孔缩小', '皮肤-弹性完整性｜多汗', '运动-肌肉｜肌肉纤维性震颤',
          '口腔-流涎｜流涎带泡沫', '病因诱因｜误食含有机磷']),
    ]
    dm = wr('06_demo_scoring.csv')
    dm.writerow(['病例', '输入节点数', '疾病', '组内得分', '归一化%', '命中节点明细', '真值', '命中判定'])
    for title, truth, kws in CASES:
        ids = [i for i in (fid(k) for k in kws) if i]
        sc, hit = collections.defaultdict(float), collections.defaultdict(list)
        for nid in ids:
            for dis, wv in W_.get(nid, {}).items():
                sc[dis] += wv; hit[dis].append('%s(%g)' % (NAME[nid], round(wv, 2)))
        order = sorted(sc.items(), key=lambda x: -x[1])
        top = order[0][1] if order else 1
        nml = [d for d, _ in order]
        for rank, (dis, s) in enumerate(order, 1):
            judge = '正确（第1名）' if (dis == truth and rank == 1) else \
                ('真值0分未进榜' if truth not in nml else '真值排第%d' % (nml.index(truth) + 1))
            dm.writerow([title, len(ids), dis, round(s, 2), '%.0f' % (100 * s / top),
                         ' + '.join(hit[dis]), truth, judge])
        print('\n[%s]\n  真值=%s  输入命中 %d/%d 个节点' % (title, truth, len(ids), len(kws)))
        for rank, (dis, s) in enumerate(order, 1):
            print('   %d. %-8s %6.2f  %s' % (rank, dis, s, 'OK' if dis == truth else ''))

# ============ 07 特征组合拆解明细 ============
fc = wr('07_feature_combo.csv')
fc.writerow(['组合ID', '组合原文', '拆解结论', '并存项', '或选', '分项原文', '分项标准部位',
             '分项标准性质', '分项节点ID', '分项标准名', '匹配方式', '是否可对应', '说明'])
for ck, cd in combo_defs.items():
    if GROUPS and not any(r[2].strip() == '病特征' and canon(r[3]) == ck and r[-1] in target_groups for r in rows):
        continue
    pos = 0
    for gi, (h, alts) in enumerate(cd['groups'], 1):
        for alt in alts:
            for atom in alt:
                x = cd['res'][pos]; pos += 1
                fc.writerow([cd['cid'], cd['raw'], cd['verdict'], '第%d项' % gi,
                             '或选(%d)' % len(alts) if len(alts) > 1 else '并存',
                             atom, x[0] if x else '', x[1] if x else '', x[2] if x else '',
                             ('%s｜%s' % (x[0], x[1])) if x else '', x[3] if x else '未匹配',
                             '是' if x else '否',
                             '' if x else '表内无对应标准节点，需新增或人工确认'])

print('\n组：%s' % ('全量 66' if ALL else GROUPS))
print('节点：症状 %d / 背景 %d / 特征组合 %d' % (len(sym_keys), len(bg_keys), len(CID)))
print('特征组合裁决：可拆解 %d ｜ 含OR %d ｜ 单症状 %d ｜ 不可完全对应 %d' % (
    sum(1 for v in combo_defs.values() if v['verdict'] == '可拆解'),
    sum(1 for v in combo_defs.values() if v['verdict'] == '可对应但含OR'),
    sum(1 for v in combo_defs.values() if v['verdict'] == '单症状（非组合）'),
    sum(1 for v in combo_defs.values() if v['verdict'] == '不可完全对应')))
print('03 行数 %d（计分边 %d / 删除 %d / 跳过 %d）' % (
    len(recs), sum(1 for x in recs if x['sw'] != '' and not x['act'].startswith('跳过')),
    sum(1 for x in recs if x['act'].startswith('删除')),
    sum(1 for x in recs if x['act'].startswith('跳过'))))
