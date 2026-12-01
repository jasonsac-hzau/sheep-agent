# -*- coding: utf-8 -*-
"""
S7 补 L0/L1 两层表（R26 Step5）
==============================
01_entry.csv         起始主诉 → 疾病组（66 条）
02_group_member.csv  组 → 疾病成员（应用 R17 合并）

来源：start.csv（GBK）/ fzname_202607021514.csv
"""
import csv, os, re

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
KB = os.path.join(ROOT, 'kb_v3')

def rd(name, base=ROOT):
    p = os.path.join(base, name)
    for e in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return list(csv.reader(open(p, encoding=e)))
        except Exception:
            continue
    return []

DIS_MERGE = {'痛胃积食': '瘤胃积食', '肠胃炎': '胃肠炎', '腹泻型': None,
             '山羊痘': None,
             '待定病（13-1group-4）': None}
# P0：13-1group 第 4 个疾病名为 "19"，是录入占位符，改名保留以便回溯（待定，S7 前须补真名）
DIS_RENAME = {'19': '待定病（13-1group-4）'}

# ---------- 01 入口 ----------
st = rd('start.csv')
hdr = st[0]
print('start.csv 表头:', hdr, '行数:', len(st) - 1)
I_ID = 0
I_NAME = hdr.index('name') if 'name' in hdr else 1
I_GRP = hdr.index('number') if 'number' in hdr else 2
I_CLS = hdr.index('class') if 'class' in hdr else 3

BRANCH = [('传染病', ['传染']), ('寄生虫', ['寄生', '虫']), ('其他病', ['其他'])]

f1 = open(os.path.join(KB, '01_entry.csv'), 'w', encoding='utf-8-sig', newline='')
w1 = csv.writer(f1)
w1.writerow(['组名', '主诉原文', '主诉短语（去掉分流后缀）', '系统大类', '分流标记',
             '短语数', '排序键'])
n1 = 0
for r in st[1:]:
    if len(r) <= I_CLS or not r[I_GRP].strip():
        continue
    raw = r[I_NAME].strip()
    grp = r[I_GRP].strip()
    cls = r[I_CLS].strip()
    branch = ''
    for name, kws in BRANCH:
        if any(k in raw for k in kws):
            branch = name
            break
    # 去掉括号后的分流标记，并按 ∨/或/v 拆短语
    body = re.sub(r'[（(].*?[）)]', '', raw)
    phrases = [x.strip() for x in re.split(r'[∨或/]', body) if x.strip()]
    m = re.match(r'^(\d+)(?:-(\d+))?group$', grp)
    ordkey = (int(m.group(1)) * 10 + int(m.group(2) or 0)) if m else 9999
    w1.writerow([grp, raw, ' / '.join(phrases), cls, branch, len(phrases), ordkey])
    n1 += 1
f1.close()

# ---------- 02 组-疾病成员 ----------
fz = rd('fzname_202607021514.csv')
hz = fz[0]
f2 = open(os.path.join(KB, '02_group_member.csv'), 'w', encoding='utf-8-sig', newline='')
w2 = csv.writer(f2)
w2.writerow(['组名', '组内序号', '疾病名', '原疾病名（合并前）', '是否合并', '排序键'])
n2 = 0
merged = 0
for r in fz[1:]:
    if len(r) < 3 or not r[0].endswith('group'):
        continue
    grp = r[0]
    lst = [x.strip() for x in r[1].split(',') if x.strip()]
    vn = r[2].strip()
    m = re.match(r'^(\d+)(?:-(\d+))?group$', grp)
    ordkey = (int(m.group(1)) * 10 + int(m.group(2) or 0)) if m else 9999
    seq = 0
    for d in lst:
        if d in DIS_RENAME:
            d = DIS_RENAME[d]
        if d in DIS_MERGE:
            nd = DIS_MERGE[d]
            if nd is None:
                w2.writerow([grp, '', d, d, '剔除（人工删除）' if d == '山羊痘' else '剔除（非病种）', ordkey])
                continue
            seq += 1
            w2.writerow([grp, seq, nd, d, '合并→%s' % nd, ordkey])
            merged += 1
        else:
            seq += 1
            w2.writerow([grp, seq, d, d, '', ordkey])

f2.close()

# ---------- 统计 ----------
g2 = {r[0] for r in list(csv.reader(open(os.path.join(KB, '02_group_member.csv'), encoding='utf-8-sig')))[1:]}
dis = {r[2] for r in list(csv.reader(open(os.path.join(KB, '02_group_member.csv'), encoding='utf-8-sig')))[1:] if r[2]}
print('01_entry: %d 条' % n1)
print('02_group_member: %d 组 / %d 个不同疾病 / 合并 %d 条' % (len(g2), len(dis), merged))
print('  疾病数（合并后）:', len(dis))
