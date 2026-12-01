# -*- coding: utf-8 -*-
"""S9b 深一层审查（只读）
覆盖 s9_audit 未覆盖的角度：
  X1 同一疾病内 部位相同、性质互为包含的残留近义（会重复计分）
  X2 指标与症状重复（同一病同时有"体温指标"和"发热"）
  X3 背景自由文本杂质（前导符号 / 多条件未拆 / 含或 / 过长 / 含"等"）
  X4 别名等于同部位其它节点的标准名（检索歧义）
  X5 关系表内部一致性（因素重复、因素数与名单不符、权值 0）
  X6 诊断力（每病高权值鉴别症状数；只有背景边的病）
  X7 组合内部跨部位混挂（同一组合成员分布在 ≥3 个部位）
"""
import csv, os, re, collections, itertools

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(BASE, 'kb_v3')


def rd(n):
    return list(csv.DictReader(open(os.path.join(KB, n), encoding='utf-8-sig')))


E = rd('03_edge_weight.csv')
D = rd('04_symptom_dict.csv')
R = rd('09_因素关系.csv')
M = rd('07_feature_combo_member.csv')
N = {r['节点ID']: r for r in D}
for _r in rd('04b_指标节点.csv'):      # 指标节点不在 04 表，单独并入，否则 X2 查不到
    N[_r['节点ID']] = {'标准部位': _r['指标名'], '标准性质': _r['取值'],
                       '显示名': '%s｜%s' % (_r['指标名'], _r['取值'])}
OUT = []


def add(code, lv, obj, msg, ev='', act=''):
    OUT.append(dict(编号=code, 级别=lv, 对象=obj, 问题=msg, 证据=ev, 建议=act))


# ---------- X1 同病同部位残留近义 ----------
by = collections.defaultdict(list)
for e in E:
    if e['边类型'] == '症状':
        by[(e['组'], e['疾病'], e['标准部位'])].append(e)
n1 = 0
for k, rows in by.items():
    if len(rows) < 2:
        continue
    for a, b in itertools.combinations(rows, 2):
        fa, fb = a['标准性质'], b['标准性质']
        if fa == fb:
            continue
        if {fa, fb} == {'脓性', '黏脓性'} or {fa, fb} == {'脓血痂', '黏脓血痂'}:
            continue      # 受保护词对：两种症状，各自计分
        if {fa, fb} in ({'啰音', '湿啰音'}, {'啰音', '干啰音'}):
            # 泛称与具体并存：病例写"啰音"命中泛称、写"湿啰音"命中具体，一个词只落一个节点，不会双计
            continue
        if a['计分组ID'] and a['计分组ID'] == b['计分组ID']:
            continue      # 同一择一/共现组内的替代写法，不算重复
        if (len(fa) >= 2 and len(fb) >= 2) and (fa in fb or fb in fa):
            n1 += 1
            add('X1', '高', '%s/%s/%s' % k, '同病同部位两条边性质互为包含，命中时会重复计分',
                '%s(w%s) ⊂/⊃ %s(w%s)' % (fa, a['权值'], fb, b['权值']), '合并或明确区分')
# ---------- X2 指标与症状重复 ----------
# S9-16 起指标参与计分，同病同组若同时有「指标」和等价「症状」，会被双计 → 必须为 0
# 判定与引擎一致：标准性质完全相同，或互相包含（如 腹围｜大|肚胀|腹胀|增大 ⊃ 增大）
n2 = 0
for (g, d), lst in collections.defaultdict(list).items():
    pass
by2 = collections.defaultdict(list)
for e in E:
    if e['边类型'] in ('指标', '症状'):
        by2[(e['组'], e['疾病'])].append((e['边类型'], e['节点ID'], float(e['权值'])))
for (g, d), lst in by2.items():
    ind = [(i, w) for t, i, w in lst if t == '指标']
    sym = [(i, w) for t, i, w in lst if t == '症状']
    for i, wi in ind:
        fi = (N.get(i, {}).get('标准性质') or '').strip()
        if not fi:
            continue
        for x, wx in sym:
            fx = (N.get(x, {}).get('标准性质') or '').strip()
            if not fx:
                continue
            same = fi == fx or (len(fi) >= 2 and len(fx) >= 2 and (fi in fx or fx in fi))
            if same:                       # 与引擎同口径：部位也要相容，否则尿失禁会被当成粪失禁
                _pa = (N.get(i, {}).get('标准部位', '') or '').split('-')[-1].split('/')[0]
                _pb = (N.get(x, {}).get('标准部位', '') or '').split('-')[-1].split('/')[0]
                if not (_pa and _pb and _pa[0] == _pb[0]):
                    continue
                n2 += 1
                add('X2', '提示', '%s/%s' % (g, d),
                    '指标与等价症状并存（设计允许：指标另作操作提示），引擎按同一概念只计一次',
                    '%s｜%s(%s) vs %s(%s)' % (N.get(i, {}).get('标准部位', ''), fi, int(wi),
                                               N.get(x, {}).get('显示名', x), int(wx)),
                    '保留权值高的一条，或让引擎去重')
# ---------- X3 背景自由文本杂质 ----------
n3 = collections.Counter()
for e in E:
    if e['边类型'] != '背景':
        continue
    t = e['标准性质'] or ''
    bad = None
    if re.match(r'^[-—–·、,，;；|/]', t):
        bad = '前导符号'
    elif '|' in t:
        bad = '多条件未拆'
    elif len(t) > 25:
        bad = '过长'
    elif re.search(r'等(致|引起|导致)?$', t) or '等致' in t:
        bad = '含"等"含糊'
    if bad:
        n3[bad] += 1
        add('X3', '中' if bad != '过长' else '低', '%s/%s' % (e['组'], e['疾病']),
            '背景文本杂质：%s' % bad, '%s｜%s' % (e['标准部位'], t), '人工归一')
# ---------- X4 别名等于同部位其它节点标准名 ----------
n4 = 0
bysym = collections.defaultdict(set)
for r in D:
    if r['节点类型'] == '症状':
        bysym[r['标准部位']].add(r['标准性质'])
for r in D:
    if r['节点类型'] != '症状':
        continue
    for a in re.split(r'[;；/、]', r['aliases（口语别名）'] or ''):
        a = a.strip()
        if a and a != r['标准性质'] and a in bysym.get(r['标准部位'], set()):
            n4 += 1
            add('X4', '中', r['显示名'], '别名与同部位另一节点的标准名相同', '别名「%s」' % a, '改名或加限定')
# ---------- X5 关系表内部一致性 ----------
n5 = 0
for r in R:
    ids = [x for x in str(r['因素节点ID']).split(';') if x]
    if len(ids) != len(set(ids)):
        n5 += 1
        add('X5', '高', r['关系ID'], '同一关系内因素重复', ';'.join(ids), '去重')
    if int(r['因素数']) != len(ids):
        n5 += 1
        add('X5', '中', r['关系ID'], '因素数与实际节点数不符',
            '因素数=%s 实际=%d' % (r['因素数'], len(ids)), '修正因素数')
    try:
        if float(r['组合权值']) <= 0:
            n5 += 1
            add('X5', '高', r['关系ID'], '组合权值 ≤ 0', r['组合权值'], '修正')
    except Exception:
        pass
# ---------- X6 诊断力 ----------
n6 = 0
power = collections.defaultdict(lambda: [0, 0, 0])
for e in E:
    k = (e['组'], e['疾病'])
    power[k][0] += 1
    if e['边类型'] == '症状':
        power[k][1] += 1
        if float(e['权值']) >= 15:
            power[k][2] += 1
# 真正的弱鉴别：该病所有症状的 df 都 ≥10（无低频特异症状）
DF = {r['节点ID']: int(r['df（覆盖疾病数）'] or 0) for r in D}
spec = collections.defaultdict(int)
for e in E:
    if e['边类型'] == '症状' and DF.get(e['节点ID'], 99) <= 5:
        spec[(e['组'], e['疾病'])] += 1
weak = [(k, v) for k, v in power.items() if spec.get(k, 0) == 0]
for k, v in sorted(weak, key=lambda x: -x[1][1])[:40]:
    n6 += 1
    add('X6', '中', '%s/%s' % k, '该病没有 df≤5 的特异症状，与同组疾病难区分',
        '症状边 %d / 特异 0 / 总边 %d' % (v[1], v[0]), '补特异症状')
# ---------- X7 组合跨部位混挂 ----------
n7 = 0
byc = collections.defaultdict(set)
for m in M:
    if m['节点ID'] and N.get(m['节点ID'], {}).get('标准部位'):
        byc[m['组合ID']].add(N[m['节点ID']]['标准部位'])
for cid, parts in byc.items():
    if len(parts) >= 3:
        n7 += 1
        add('X7', '低', cid, '组合成员跨 %d 个部位，疑错挂或应拆组合' % len(parts),
            ' / '.join(sorted(parts)[:5]), '核对组合原文')

p = os.path.join(KB, 'S9b_审查清单.csv')
with open(p, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['编号', '级别', '对象', '问题', '证据', '建议'])
    w.writeheader()
    w.writerows(OUT)
print('X1 同病同部位近义 %d' % n1)
print('X2 指标症状重复 %d' % n2)
print('X3 背景杂质 %s' % dict(n3))
print('X4 别名同标准名 %d' % n4)
print('X5 关系内部 %d' % n5)
print('X6 无特征症状病 %d（示例前 40 已列）' % len(weak))
print('X7 组合跨部位 %d' % n7)
print('合计 %d → %s' % (len(OUT), p))
