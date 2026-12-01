# -*- coding: utf-8 -*-
"""S9 全表语义审查（只读，不改数据）
目标：在 C01~C20 结构校验之外，检查影响“可诊断性”的语义问题：
  N* 节点层：同义重复、残词/截断、病名混入、未拆分隔符、别名冲突
  E* 边层：父子同现、重复边、无鉴别力的病、边数过少
  R* 关系层：病名越界、因素缺边、且/或标注与原文不符、父子同在择一组
  C* 组合层：成员缺边、组合与边重复计分
  D* 可用性：组内疾病两两症状集合重叠度过高
输出：S9_审查清单.csv（问题清单，供逐条处置）
"""
import csv, os, re, collections, itertools

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(BASE, 'kb_v3')


def rd(name):
    with open(os.path.join(KB, name), encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


NODE = rd('04_symptom_dict.csv')
EDGE = rd('03_edge_weight.csv')
REL = rd('09_因素关系.csv')
CMB = rd('07_feature_combo_member.csv')
ISA = rd('04e_is_a.csv')
GRP = rd('02_group_member.csv')
ENT = rd('01_entry.csv')

N = {r['节点ID']: r for r in NODE}
SYM = [r for r in NODE if r['节点类型'] == '症状']
ISSUES = []


def add(code, cat, lv, obj, msg, sample='', action=''):
    ISSUES.append(dict(编号=code, 类别=cat, 级别=lv, 对象=obj, 问题=msg,
                       样例=sample, 建议动作=action))


# ---------- 疾病名基线 ----------
DROP_DIS = {'待定病（13-1group-4）', '腹泻型'}
DIS_MERGE = {'痛胃积食': '瘤胃积食', '肠胃炎': '胃肠炎'}
DIS_ALL = {r['疾病名'] for r in GRP if r['疾病名'] not in DROP_DIS}
DIS_ALL |= {DIS_MERGE.get(d, d) for d in DIS_ALL}
DIS_RAW = {r['疾病名'] for r in GRP}

# ---------- N1 单字性质（性质必须是完整词语） ----------
for r in SYM:
    f = r['标准性质']
    if len(f) == 1:
        add('N1', '节点·残词', '高', '%s｜%s' % (r['标准部位'], f),
            '性质仅 1 字，为分词残尾，不能独立判定', 'df=%s 边数=%s' % (r['df（覆盖疾病数）'], r['边数']),
            '补全为完整标准词；同部位已有完整词则合并')

# ---------- N2 同部位：短性质是长性质的真子串 ----------
byp = collections.defaultdict(list)
for r in SYM:
    byp[r['标准部位']].append(r)
for p, rows in byp.items():
    feats = [r['标准性质'] for r in rows]
    for r in rows:
        f = r['标准性质']
        if len(f) > 3 or len(f) == 1:
            continue
        sup = sorted({g for g in feats if g != f and f in g})
        if sup:
            add('N2', '节点·残词', '低', '%s｜%s' % (p, f),
                '短性质是同部位更长性质的真子串，存在包含/截断关系', '⊂ ' + ' / '.join(sup[:4]),
                '判断是残词（并入长词）还是独立语义（保留）')

# ---------- N3 同部位近义（去修饰字后同名） ----------
STOP = ('的', '感', '性', '状', '现象', '明显')
def key(f):
    s = f
    for w in STOP:
        s = s.replace(w, '')
    return s
for p, rows in byp.items():
    bucket = collections.defaultdict(list)
    for r in rows:
        bucket[key(r['标准性质'])].append(r['标准性质'])
    for k, v in bucket.items():
        if len(v) > 1:
            add('N3', '节点·同义重复', '高', '%s｜%s' % (p, k),
                '同部位去修饰字后同名，疑同义重复节点', ' / '.join(v), '合并为一个节点，边取最大权值')

# ---------- N4 跨部位同性质：疾病覆盖集合高度重合 ----------
dis_of = collections.defaultdict(set)
for e in EDGE:
    dis_of[e['节点ID']].add((e['组'], e['疾病']))
fcross = collections.defaultdict(list)
for r in SYM:
    fcross[r['标准性质']].append(r)
for f, rows in fcross.items():
    if len(rows) < 2 or len(f) < 2:
        continue
    for a, b in itertools.combinations(rows, 2):
        A, B = dis_of[a['节点ID']], dis_of[b['节点ID']]
        if not A or not B:
            continue
        j = len(A & B) / len(A | B)
        if j >= 0.7 and len(A & B) >= 3:
            add('N4', '节点·跨部位重复', '中', '%s｜%s ⇄ %s｜%s' % (a['标准部位'], f, b['标准部位'], f),
                '同性质在两部位下疾病覆盖高度一致（J=%.2f），疑同一体征重复建节点' % j,
                '共 %d 病' % len(A & B), '合并或建立同义别名，避免同一描述命中两个节点')

# ---------- N5 性质含未拆分隔符 ----------
SEP = re.compile(r'[、，,；;＋+]|和|与|并')
for r in SYM:
    f = r['标准性质']
    if SEP.search(f) and not re.search(r'\d', f):
        add('N5', '节点·未拆分', '高', '%s｜%s' % (r['标准部位'], f),
            '性质含并列/连接符，未拆成独立可判定因素', '', '拆为多个因素并登记且/或关系')

# ---------- N6 病名混入性质 ----------
for r in SYM:
    f = r['标准性质']
    for d in DIS_ALL:
        if len(d) >= 3 and d in f and f != d:
            add('N6', '节点·病名混入', '高', '%s｜%s' % (r['标准部位'], f),
                '性质文本含疾病名「%s」，不是可观测体征' % d, '', '删除病名成分，只保留体征')
            break

# ---------- N7 长性质（>7 字，疑长症状未拆） ----------
for r in SYM:
    f = r['标准性质']
    if len(f) > 7:
        add('N7', '节点·长症状', '中', '%s｜%s' % (r['标准部位'], f),
            '性质长度 %d 字，疑多症状合写' % len(f), '', '拆分或改写成单一可判定描述')

# ---------- N8 背景节点重复 ----------
bg = collections.defaultdict(list)
for r in NODE:
    if r['节点类型'] == '背景':
        bg[(r['标准部位'], r['标准性质'])].append(r['节点ID'])
for k, v in bg.items():
    if len(v) > 1:
        add('N8', '节点·背景重复', '高', '%s｜%s' % k, '背景节点同键重复', ','.join(v), '合并')

# ---------- N9 别名冲突（同别名指向多节点） ----------
AL = collections.defaultdict(set)
for r in NODE:
    for a in re.split(r'[;,；、]', r['aliases（口语别名）'] or ''):
        a = a.strip()
        if a:
            AL[a].add(r['节点ID'])
for a, ids in AL.items():
    if len(ids) > 1:
        add('N9', '节点·别名冲突', '中', a, '同一别名指向多个节点，检索会歧义',
            ','.join(sorted(ids)), '指定主节点，其余改为上位概念或加限定词')

# ---------- E1 父子节点同组同病同时建边（重复计分） ----------
PAR = {r['子节点ID']: r['父节点ID'] for r in ISA}
eg = collections.defaultdict(set)
for e in EDGE:
    eg[(e['组'], e['疾病'])].add(e['节点ID'])
n_e1 = 0
for k, ids in eg.items():
    for i in ids:
        if i in PAR and PAR[i] in ids:
            n_e1 += 1
            add('E1', '边·父子同现', '高', '%s/%s' % k,
                '子节点与其上位概念同时建边，命中时重复计分', '%s + %s' % (i, PAR[i]),
                '子节点命中即代表父概念，删除父边或标记不计分')
if n_e1 == 0:
    pass

# ---------- E2 同组同病存在同义节点对 ----------
n_e2 = 0
for k, ids in eg.items():
    rows = [N[i] for i in ids if i in N and N[i]['节点类型'] == '症状']
    for a, b in itertools.combinations(rows, 2):
        if a['标准部位'] == b['标准部位'] and key(a['标准性质']) == key(b['标准性质']) \
                and a['标准性质'] != b['标准性质']:
            n_e2 += 1
            add('E2', '边·同义重复', '高', '%s/%s' % k, '同病同部位存在近义两节点，重复表达同一体征',
                '%s ⇄ %s' % (a['标准性质'], b['标准性质']), '合并节点')

# ---------- E3 组内无鉴别力（疾病症状集合相同） ----------
grp_dis = collections.defaultdict(list)
for r in GRP:
    if (r['是否合并'] or '').startswith('剔除'):
        continue
    grp_dis[r['组名']].append(r['疾病名'])
e2 = collections.defaultdict(list)
for e in EDGE:
    e2[(e['组'], e['疾病'])].append(e)

def sig(g, d, only_sym=True):
    return {e['节点ID'] for e in e2[(g, d)] if (e['边类型'] == '症状' or not only_sym)}

for g, ds in grp_dis.items():
    ds2 = [d for d in ds if d not in DROP_DIS]
    ds2 = [DIS_MERGE.get(d, d) for d in ds2]
    for a, b in itertools.combinations(sorted(set(ds2)), 2):
        A, B = sig(g, a), sig(g, b)
        if len(A) < 4 or len(B) < 4:
            continue
        j = len(A & B) / len(A | B)
        if j >= 0.85:
            add('E3', '边·无鉴别力', '中', '%s｜%s ⇄ %s' % (g, a, b),
                '两病症状集合 Jaccard=%.2f，组内几乎不可区分' % j, '共 %d / 并 %d' % (len(A & B), len(A | B)),
                '补充鉴别症状或合并病种')

# ---------- E4 疾病边数过少 / 全是背景 ----------
for (g, d), rows in e2.items():
    sy = [e for e in rows if e['边类型'] == '症状']
    if len(sy) == 0:
        add('E4', '边·无鉴别症状', '高', '%s/%s' % (g, d), '该病在该组没有任何症状边', '边 %d 条' % len(rows), '补症状边')
    elif len(sy) < 3:
        add('E4', '边·症状过少', '中', '%s/%s' % (g, d), '症状边 <3，难以支撑打分', '症状 %d 条' % len(sy), '补症状边或确认病种')

# ---------- R1 关系表病名越界 ----------
for r in REL:
    d = r['疾病']
    if d in DROP_DIS or d in DIS_MERGE:
        add('R1', '关系·病名越界', '高', '%s/%s' % (r['组'], d), '关系表使用了已删除/已合并的病名',
            r['关系ID'], '合并到标准病名；已删除病种的关系整条移除')

# ---------- R2 关系因素在边表中不存在 ----------
eset = {(e['组'], e['疾病'], e['节点ID']) for e in EDGE}
r2 = collections.Counter()
for r in REL:
    d = DIS_MERGE.get(r['疾病'], r['疾病'])
    for nid in filter(None, str(r['因素节点ID']).split(';')):
        if (r['组'], d, nid) not in eset:
            r2[(r['组'], d)] += 1
            add('R2', '关系·因素缺边', '高', '%s/%s' % (r['组'], d),
                '关系要求的因素在 03 无对应边，命中无法计分', '%s %s' % (nid, N.get(nid, {}).get('显示名', '?')),
                '补边（同权值）或从关系中剔除')

# ---------- R3 同一(组,病,原文)重复关系 ----------
dup = collections.defaultdict(list)
for r in REL:
    dup[(r['组'], r['疾病'], r['原文'])].append(r)
for k, v in dup.items():
    if len(v) > 1:
        add('R3', '关系·重复', '高', '%s/%s' % k[:2], '同组同病同原文登记了多条关系',
            ' / '.join(x['关系ID'] for x in v), '合并为一条')

# ---------- R4 且/或标注与原文符号不符 ----------
ORSYM_BUILD = re.compile(r'[∨vV∧^／/]|或')   # 建库口径（V/v 视为并列符）
ORSYM_STRICT = re.compile(r'∨|或')          # 语义强口径（只有 或/∨ 是择一）
for r in REL:
    if all(x.startswith('背景-') for x in str(r['因素名']).split(';') if x):
        continue          # 背景并列（病龄/诱因）不适用择一，标且正确
    logic = '或' if r['逻辑'].startswith('或') else '且'
    if logic == '且' and ORSYM_STRICT.search(r['原文']):
        add('R4', '关系·逻辑标注', '高', r['关系ID'], '原文含「或/∨」却标为且（全部命中）', r['原文'], '改判为或')
    if logic == '或' and not ORSYM_BUILD.search(r['原文']):
        add('R4', '关系·逻辑标注', '中', r['关系ID'], '原文无并列/择一符却标为或', r['原文'], '确认是否为同源并列')

# ---------- R5 择一组内父子节点并存（父子命中重复） ----------
for r in REL:
    if not r['逻辑'].startswith('或'):
        continue
    ids = set(filter(None, str(r['因素节点ID']).split(';')))
    for i in ids:
        if i in PAR and PAR[i] in ids:
            add('R5', '关系·择一父子', '高', r['关系ID'], '择一组同时含子节点与上位概念', '%s + %s' % (i, PAR[i]), '去父留子')

# ---------- R6 因素数 < 2 ----------
for r in REL:
    if int(r['因素数']) < 2:
        add('R6', '关系·单因素', '中', r['关系ID'], '因素数 <2，不存在共现/择一语义', r['原文'], '删除该关系')

# ---------- C1 组合成员缺边 ----------
for m in CMB:
    nid = m['节点ID']
    if not nid or m['匹配方式'] in ('背景', '待拆'):
        continue
    if (m['所属组（示例）'], m['所属疾病（示例）'], nid) not in eset:
        add('C1', '组合·成员缺边', '提示', m['组合ID'],
            '组合成员在该组该病无单独边（组合按加分单元计分，属设计口径）',
            '%s %s' % (nid, m['节点显示名']), '如需单症状计分再补边')

# ---------- C2 组合内同一节点重复 ----------
d2 = collections.defaultdict(list)
for m in CMB:
    d2[(m['组合ID'], m['节点ID'])].append(m['序号'])
for k, v in d2.items():
    if k[1] and len(v) > 1:
        add('C2', '组合·成员重复', '提示', k[0], '同一节点在组合中被重复列为成员', ','.join(v), '去重')

# ---------- C3 组合成员未对齐 ----------
for m in CMB:
    if not m['节点ID'] and m['匹配方式'] not in ('背景', '病名式·不计分', '缺节点·待补'):
        add('C3', '组合·未对齐', '中', m['组合ID'], '成员未能对齐到标准节点',
            '%s（%s）' % (m['原子原文'], m['匹配方式']), '补别名或拆分原文')

# ---------- C4 组合权值 × 成员与边权值不一致 ----------
for m in CMB:
    nid = m['节点ID']
    if not nid:
        continue
    for e in e2.get((m['所属组（示例）'], m['所属疾病（示例）']), []):
        if e['节点ID'] == nid and abs(float(e['权值']) - float(m['组合权值'])) > 0.01:
            add('C4', '组合·权值差异', '提示', m['组合ID'],
                '组合权值与成员边权值不一致', '组合 %s / 边 %s（%s）' % (m['组合权值'], e['权值'], nid), '统一口径')

# ---------- D1 病名不在 02（03/09 多出的病） ----------
for d in {e['疾病'] for e in EDGE} - DIS_ALL:
    add('D1', '病名·越界', '高', d, '03 出现 02 未登记的疾病名', '', '补登记或删除')
for d in {r['疾病'] for r in REL} - DIS_ALL:
    add('D1', '病名·越界', '高', d, '09 出现 02 未登记的疾病名', '', '补登记或删除')

# ---------- E5 计分组完整性（03 与 09 必须可执行） ----------
_miss_gid = [e for e in EDGE if e['权值状态'].startswith('择一') and not e.get('计分组ID')]
if _miss_gid:
    add('E5', '边·计分组缺失', '高', '03', '择一成员边没有计分组ID，引擎会按边累加而重复计分',
        '共 %d 条' % len(_miss_gid), '补计分组ID')
_bad_gid = [e for e in EDGE if e.get('计分组ID') and e['权值状态'] == '正常']
if _bad_gid:
    add('E5', '边·计分组异常', '中', '03', '已挂计分组但权值状态为正常',
        '共 %d 条' % len(_bad_gid), '核对权值状态')

# ---------- 输出 ----------
ORD = {'高': 0, '中': 1, '低': 2, '提示': 3}
ISSUES.sort(key=lambda x: (x['级别'], x['类别'], x['编号'], x['对象']))
p = os.path.join(KB, 'S9_审查清单.csv')
with open(p, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['编号', '类别', '级别', '对象', '问题', '样例', '建议动作'])
    w.writeheader()
    w.writerows(ISSUES)

cnt = collections.Counter((i['编号'], i['级别']) for i in ISSUES)
print('清单：%d 条 → %s' % (len(ISSUES), p))
for k in sorted(cnt, key=lambda x: (ORD[x[1]], x[0])):
    print('  %-3s %s  %d' % (k[0], k[1], cnt[k]))
