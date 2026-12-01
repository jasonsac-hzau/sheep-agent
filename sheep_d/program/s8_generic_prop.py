# -*- coding: utf-8 -*-
"""
S8 缺通用性质排查（终版）
------------------------
输入：04_symptom_dict.csv（节点）、03_edge_weight.csv（边）、S8_上位概念判定.csv（s4 生成）
输出：S8_缺通用性质_部位清单.csv —— 每个「部位×通用性质」的缺口、规模、处置与依据
"""
import csv, os, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB = os.path.join(ROOT, 'kb_v3')


def rd(name):
    p = os.path.join(KB, name)
    if not os.path.exists(p):
        return []
    return list(csv.reader(open(p, encoding='utf-8-sig')))


GENERIC = [
    ('炎症', ['炎症', '发炎', '炎', '溃烂', '糜烂', '溃疡', '脓疱', '化脓', '充血', '红肿',
              '渗出', '假膜', '脓性']),
    ('肿胀', ['肿胀', '肿大', '水肿', '浮肿', '膨大', '隆起', '硬结', '胀满', '积液']),
    ('疼痛', ['疼痛', '压痛', '拒按', '敏感', '痛感']),
    ('功能障碍', ['异常', '障碍', '紊乱', '麻痹', '瘫痪']),
    ('出血', ['出血', '渗血', '血性', '带血', '混血', '瘀血']),
    ('坏死', ['坏死', '坏疽']),
]
HEADW = {'炎症': ('炎症', '发炎', '炎'), '肿胀': ('肿胀', '肿大', '水肿', '肿'),
         '疼痛': ('疼痛', '痛'), '功能障碍': ('功能障碍', '障碍'),
         '出血': ('出血', '渗血'), '坏死': ('坏死', '坏疽')}

d = rd('04_symptom_dict.csv')
h = d[0]
I_ID, I_TYPE, I_PART, I_FEAT = h.index('节点ID'), h.index('节点类型'), h.index('标准部位'), h.index('标准性质')
I_DF, I_PID = h.index('df（覆盖疾病数）'), h.index('父节点ID')
nodes = [r for r in d[1:] if r and r[1] == '症状']

edges = rd('03_edge_weight.csv')
nid2dis = collections.defaultdict(set)
for r in edges[1:]:
    if len(r) > 2 and r[2] and r[1]:
        nid2dis[r[2]].add(r[1])

dec = {}
for r in rd('S8_上位概念判定.csv')[1:]:
    if len(r) >= 4:
        dec[(r[0], r[1], r[2])] = r[3]

bypart = collections.defaultdict(list)
for r in nodes:
    bypart[r[I_PART]].append(r)

rows = []
for part, lst in sorted(bypart.items(), key=lambda x: -len(x[1])):
    fam = collections.defaultdict(list)
    for r in lst:
        for g, kws in GENERIC:
            if any(k in r[I_FEAT] for k in kws):
                fam[g].append(r)
    for g, _ in GENERIC:
        if g not in fam:
            continue
        has_head = any(r[I_FEAT] in HEADW.get(g, ()) for r in lst)
        members = [r for r in fam[g] if r[I_FEAT] not in HEADW.get(g, ())]
        if not members:
            continue
        ds = set()
        for r in members:
            ds |= nid2dis.get(r[I_ID], set())
        dl = [dec.get((part, r[I_FEAT], g), '') for r in members]
        if any(x == '新建上位概念' for x in dl):
            act = '已建上位概念'
        elif has_head and any(x == '复用已有通用头节点' for x in dl):
            act = '复用已有通用节点'
        elif any(x.startswith('否·部位不承载') for x in dl):
            act = '不建（部位不承载）'
        elif any(x.startswith('否·系统不承载') for x in dl):
            act = '不建（系统不承载）'
        elif any(x.startswith('否·疑病名') for x in dl):
            act = '不建（成员疑病名）'
        elif any(x.startswith('否·仅1个') for x in dl):
            act = '不建（仅1个成员）'
        else:
            act = '待定'
        rows.append(dict(part=part, g=g, n=len(members), dis=len(ds), act=act,
                         members=' / '.join(r[I_FEAT] for r in
                                            sorted(members, key=lambda x: -int(x[I_DF]))[:6]),
                         head='是' if has_head else '否'))

ORDER = {'已建上位概念': 0, '复用已有通用节点': 1, '不建（成员疑病名）': 2,
         '不建（部位不承载）': 3, '不建（系统不承载）': 4, '不建（仅1个成员）': 5, '待定': 6}
rows.sort(key=lambda x: (ORDER.get(x['act'], 9), -x['dis'], x['part']))

f = open(os.path.join(KB, 'S8_缺通用性质_部位清单.csv'), 'w', encoding='utf-8-sig', newline='')
w = csv.writer(f)
w.writerow(['序号', '标准部位', '通用性质', '具体表现节点数', '可覆盖疾病数', '已有通用头',
            '具体表现（前6）', '处置', '审核结论'])
for i, x in enumerate(rows, 1):
    w.writerow([i, x['part'], x['g'], x['n'], x['dis'], x['head'], x['members'], x['act'], ''])
f.close()

print('部位 %d 个，症状节点 %d 个' % (len(bypart), len(nodes)))
print('「有具体表现、缺通用性质」%d 组' % len(rows))
print(dict(collections.Counter(x['act'] for x in rows)))
agg = collections.defaultdict(lambda: [0, 0, 0])
for x in rows:
    a = agg[x['g']]
    a[0] += 1
    a[1] += x['dis']
    if x['act'] in ('已建上位概念', '复用已有通用节点'):
        a[2] += 1
print('\n通用性质  缺口组数  累计覆盖病次  已闭环组数')
for g, v in sorted(agg.items(), key=lambda y: -y[1][1]):
    print('  %-6s %8d %11d %11d' % (g, v[0], v[1], v[2]))
