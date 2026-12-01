# -*- coding: utf-8 -*-
"""
S2d 病名混入的「性质反证」判定
==============================
用户意见（2026-11-18）：病名混入不能只靠词表匹配，要**结合性质**判断它到底是什么。

核心规则（性质反证法）：
  部位串是不是真"部位"，看它下面挂的性质在描述什么——
    · 性质是「促因/病因/诱因」→ 该部位实为疾病名，整条转 背景-病因
    · 性质是「影响/危害/预后」  → 转 背景-危害预后
    · 性质是「发病率/部分病例」→ 转 背景-流行
    · 性质为空                   → 整行删除（无信息量）
    · 疾病 = 该部位所指的病本身（自指）→ 删除（病不能是自己的症状）
    · 性质是形态/功能/分泌物描述 → 还原为 (器官部位, 性质) 症状

同时输出「背景信息混入性质」标记表：部位是解剖部位，但性质在讲病因/后果。

输出：
  ../kb_v3/S2d_病名混入判定.csv
  ../kb_v3/S2d_背景混入标记.csv
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT = os.path.join(ROOT, 'kb_v3')

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

grp = {}
for r in list(csv.reader(open(os.path.join(ROOT, 'fzname_202607021514.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) >= 3:
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]
rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]

part_type = {}
for r in list(csv.reader(open(os.path.join(OUT, 'S2c_写法分类.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) > 2:
        part_type[canon(r[0])] = r[2]

# 病名混入部位 → (目标器官部位, 对应病名)
FIX = {
    '蹄腐':   ('运动-蹄部', '羊腐蹄病'),
    '口炎':   ('五官-口腔黏膜', '口炎'),
    '乳房癌': ('泌尿生殖-乳房', ''),      # 用户意见：癌字去掉，部位=乳房，不指向任何病
    '蹄叶炎': ('运动-蹄部', '蹄叶炎'),
    '胃肠炎': ('消化-胃肠道', '胃肠炎'),
    '殖-子宫炎': ('泌尿生殖-子宫', '子宫炎'),
    '呼-肺炎': ('呼吸-肺', '肺炎'),
    '鼻炎肿': ('五官-鼻', '鼻炎'),
    '运-关节炎': ('运动-关节', '关节炎'),
    '肠炎':   ('消化-肠道', '肠炎'),
    '乳房炎': ('泌尿生殖-乳房', '乳房炎'),
}

CAUSE = ['促因', '病因', '诱因', '因', '致', '继发', '感染途径', '传播']
HARM = ['影响', '危害', '预后', '死因', '淘汰', '下降']
EPI = ['部分病例', '发病率', '病死率', '流行', '多发', '散发']

recs = []
for r in rows:
    p = canon(r[2])
    if p not in FIX:
        continue
    organ, disname = FIX[p]
    L = grp.get(r[-1], [])
    for k in range(min(len(L), 20)):
        j = 4 + k
        if j >= len(r) - 1:
            break
        w = r[j].strip()
        if not w.isdigit():
            continue
        recs.append(dict(no=r[0], raw=p, f=r[3].strip(), dis=L[k], gname=r[-1],
                         w=int(w), organ=organ, disname=disname, c1=r[1]))

def judge(rec):
    """判定顺序很重要：先看性质在讲什么，再判自指。"""
    f, dis, p = rec['f'], rec['dis'], rec['raw']
    # 1) 性质为空 → 无信息量
    if not f:
        return '删除', '', '', '性质为空，无信息量'
    # 2) 病因类
    if any(k in f for k in CAUSE):
        return '转背景', '背景-病因', canon(f), '性质在讲病因/促因，该部位实为疾病名'
    # 3) 危害预后
    if any(k in f for k in HARM):
        return '转背景', '背景-危害预后', canon(f), '性质在讲危害/后果'
    # 4) 流行
    if any(k in f for k in EPI):
        return '转背景', '背景-流行', canon(f), '性质在讲流行/概率'
    # 5) 病理/组织学
    if re.search(r'间质|大叶|小叶|组织学|切片|剖检', f):
        return '转病理', '病理所见', canon(f), '性质是组织学/剖检所见，非活体症状'
    # 6) 自指：疾病正是该部位所指的病 → 病不能是自己的症状
    if rec['disname'] and (dis == rec['disname'] or dis == p):
        return '删除', '', '', '疾病即该部位所指的病（自指），不能当自己的症状'
    # 7) 其余还原为器官症状
    return '转症状', rec['organ'], canon(f), '性质是形态/功能/分泌物描述，还原为器官症状'

w = csv.writer(open(os.path.join(OUT, 'S2d_病名混入判定.csv'), 'w', encoding='utf-8-sig', newline=''))
w.writerow(['原部位', '原性质', '所属疾病', '组', '权值', '判定', '还原部位', '还原性质', '依据', '审核结论'])
stat = collections.Counter()
for rec in sorted(recs, key=lambda x: (x['raw'], x['gname'])):
    act, org, feat, why = judge(rec)
    w.writerow([rec['raw'], rec['f'], rec['dis'], rec['gname'], rec['w'], act, org, feat, why, ''])
    stat[act] += 1
w.close() if hasattr(w, 'close') else None

# ---------- 背景信息混入性质 ----------
KW = ['促因', '病因', '诱因', '影响', '导致', '致', '传播', '感染途径', '发病率', '死亡率',
      '危害', '预后', '死因', '继发']
w2 = csv.writer(open(os.path.join(OUT, 'S2d_背景混入标记.csv'), 'w', encoding='utf-8-sig', newline=''))
w2.writerow(['部位', '性质', '所属疾病', '组', '检测原因', '建议处理'])
n2 = 0
for r in rows:
    p = canon(r[2])
    f = r[3].strip()
    if not f or part_type.get(p) != 'PART':
        continue
    if any(k in f for k in KW):
        w2.writerow([p, f, '', r[-1], '性质含病因/危害词',
                     '该行性质为复合串，建边时拆出背景部分（见 R12 长句拆分）'])
        n2 += 1

print('病名混入记录 %d 条：' % len(recs), dict(stat))
print('背景信息混入性质 %d 行（需在长句拆分时处理）' % n2)
