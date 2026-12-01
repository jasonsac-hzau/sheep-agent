# -*- coding: utf-8 -*-
"""S11 交付前终检：面向"能不能直接给诊断引擎用"的完整性检查
F01 主键唯一 / F02 引用完整 / F03 无孤儿节点 / F04 df一致 / F05 边数一致
F06 部位性质非空 / F07 计分组双向一致 / F08 关系因素与边一致 / F09 权值范围
F10 组合成员节点有效 / F11 is_a 引用有效 / F12 疾病与组一致 / F13 编码与列数
F14 抽样语义（每病前3高权症状）/ F15 计数对账
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(BASE, 'kb_v3')


def rd(n):
    with open(os.path.join(KB, n), encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


N = rd('04_symptom_dict.csv')
_IDB = rd('04b_指标节点.csv')
for _r in _IDB:
    N.append({'节点ID': _r['节点ID'], '节点类型': '指标', '标准部位': _r['指标名'],
              '标准性质': _r['取值'], '显示名': '%s｜%s' % (_r['指标名'], _r['取值']),
              '父节点ID': '', '子节点数': '', '节点等级': '指标', 'df（覆盖疾病数）': _r['覆盖疾病数'],
              'IDF': '', '边数': _r.get('边数', ''), '平均权值': _r.get('平均权值', ''), '参与打分': '是（并作操作提示）',
              'modality（采集方式）': '', 'definition（画像摘句）': '', 'aliases（口语别名）': _r.get('口语别名', ''),
              'confidence': '', '备注': _r['处理口径']})
E = rd('03_edge_weight.csv')
R = rd('09_因素关系.csv')
M = rd('07_feature_combo_member.csv')
B = rd('07b_feature_combo.csv')
I = rd('04e_is_a.csv')
D4 = rd('04d_上位概念.csv')
G = rd('02_group_member.csv')
PROB = []
INFO = []


def bad(code, msg):
    PROB.append((code, msg))


nid = {r['节点ID'] for r in N}
if len(nid) != len(N):
    bad('F01', '节点ID 重复')
eid = set()
for i, r in enumerate(E):
    k = (r['组'], r['疾病'], r['节点ID'])
    if k in eid:
        bad('F02', '边重复 %s' % (k,))
    eid.add(k)
    if r['节点ID'] not in nid:
        bad('F02', '边引用节点不存在 %s' % r['节点ID'])

used = {r['节点ID'] for r in E}
for r in N:
    if r['节点类型'] != '上位概念' and r['节点ID'] not in used:
        bad('F03', '孤儿节点 %s %s' % (r['节点ID'], r['显示名']))

# df / 边数
dis = collections.defaultdict(set)
cnt = collections.Counter()
for r in E:
    dis[r['节点ID']].add(r['疾病'])
    cnt[r['节点ID']] += 1
for r in N:
    if r['节点类型'] == '上位概念':
        continue
    if int(r['df（覆盖疾病数）'] or 0) != len(dis[r['节点ID']]):
        bad('F04', 'df 不一致 %s：表 %s / 实算 %d' % (r['节点ID'], r['df（覆盖疾病数）'], len(dis[r['节点ID']])))
    if int(r['边数'] or 0) != cnt[r['节点ID']]:
        bad('F05', '边数不一致 %s：表 %s / 实算 %d' % (r['节点ID'], r['边数'], cnt[r['节点ID']]))

for r in N:
    if r['节点类型'] in ('症状', '指标', '病理') and (not r['标准部位'] or not r['标准性质']):
        bad('F06', '部位/性质为空 %s' % r['节点ID'])

# 计分组双向
rid = {r['关系ID'] for r in R}
e2r = collections.defaultdict(set)
for r in E:
    for g in (r['计分组ID'] or '').split('|'):
        if g:
            e2r[(r['组'], r['疾病'], r['节点ID'])].add(g)
            if g not in rid:
                bad('F07', '边计分组ID在09不存在 %s %s' % (r['节点ID'], g))
r2e = collections.defaultdict(set)
for r in R:
    for i in filter(None, r['因素节点ID'].split(';')):
        r2e[(r['组'], r['疾病'], i)].add(r['关系ID'])
        if (r['组'], r['疾病'], i) not in eid:
            bad('F08', '关系因素无对应边 %s/%s/%s' % (r['组'], r['疾病'], i))
    ids = [x for x in r['因素节点ID'].split(';') if x]
    if len(ids) != int(r['因素数']):
        bad('F08', '因素数不符 %s' % r['关系ID'])
    if len(ids) < 2:
        bad('F08', '单因素关系 %s' % r['关系ID'])
for k, gs in e2r.items():
    if (k[0], k[1], k[2]) not in r2e:
        bad('F07', '边挂了组但09无此因素 %s/%s/%s' % k)

for r in E:
    try:
        w = float(r['权值'])
    except Exception:
        bad('F09', '权值非数值 %s' % r['节点ID'])
        continue
    if not (0 < w <= 40):
        bad('F09', '权值越界 %s %s' % (r['节点ID'], w))

for m in M:
    if m['节点ID'] and m['节点ID'] not in nid:
        bad('F10', '组合成员节点不存在 %s' % m['节点ID'])

for r in I:
    if r['子节点ID'] not in nid or r['父节点ID'] not in nid:
        bad('F11', 'is_a 引用无效 %s→%s' % (r['子节点ID'], r['父节点ID']))
    if nid and r['子节点ID'] == r['父节点ID']:
        bad('F11', 'is_a 自指 %s' % r['子节点ID'])

grp = collections.defaultdict(set)
for r in G:
    if (r['是否合并'] or '').startswith('剔除'):
        continue
    grp[r['组名']].add(r['疾病名'])
eg = collections.defaultdict(set)
for r in E:
    eg[r['组']].add(r['疾病'])
for g, ds in eg.items():
    extra = ds - grp.get(g, set())
    if extra:
        bad('F12', '%s 出现非本组疾病 %s' % (g, list(extra)[:3]))
for r in N:
    for c in ('节点ID', '显示名'):
        if '\n' in (r[c] or '') or '\t' in (r[c] or ''):
            bad('F13', '字段含换行/制表 %s' % r['节点ID'])

# 抽样语义
best = collections.defaultdict(list)
for r in E:
    if r['边类型'] == '症状':
        best[(r['组'], r['疾病'])].append((float(r['权值']), r['标准部位'], r['标准性质']))
for k in sorted(best)[:0]:
    pass
samp = []
for k in sorted(best)[:6] + sorted(best)[-6:]:
    top = sorted(best[k], reverse=True)[:3]
    samp.append('%s/%s: ' % k + '、'.join('%s｜%s(%s)' % (p, f, w) for w, p, f in top))

INFO.append('节点 %d（症状%d/背景%d/上位%d/指标%d/病理%d）' % (
    len(N), sum(1 for r in N if r['节点类型'] == '症状'), sum(1 for r in N if r['节点类型'] == '背景'),
    sum(1 for r in N if r['节点类型'] == '上位概念'), sum(1 for r in N if r['节点类型'] == '指标'),
    sum(1 for r in N if r['节点类型'] == '病理')))
INFO.append('边 %d / 关系 %d / 组合 %d（成员 %d）/ is_a %d / 组 %d / 疾病 %d' % (
    len(E), len(R), len(B), len(M), len(I), len(eg), len({r['疾病'] for r in E})))

print('== 终检 ==')
if PROB:
    c = collections.Counter(p[0] for p in PROB)
    print('未通过：', dict(c))
    for p in PROB[:20]:
        print('  ', p[0], p[1])
else:
    print('全部通过（F01–F13）')
for x in INFO:
    print(x)
print('抽样：')
for s in samp:
    print('  ', s)
