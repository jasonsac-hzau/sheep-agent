# -*- coding: utf-8 -*-
"""
羊病元数据 · 规范化草案生成器
==============================
输入：../羊病元数据_最终版.csv（疾病名称 / 元数据类别 / 内容 / 权重）
输出：../kb_v3/元数据_规范草案.csv、../kb_v3/元数据_问题清单.csv

做的事：
1) 25 个原始类别 → 12 个一级类 + 二级类（含语义归并）
2) 复合类别拆行（病势/病理剖检、死因/病势、病因/传播途径、病因/诱因、病危害/死亡率）
3) 同病同类多条 → 标为「合并候选」，不静默删，附相似度
4) 权重非标（20/50）→ 标「待定」，不静默改
5) 病特征 → 单独标记为「特征组合」，走 07/08 流程，不进本表打分
6) 表内疾病但元数据缺失 → 输出缺口清单
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT = os.path.join(ROOT, 'kb_v3')
os.makedirs(OUT, exist_ok=True)

# ---------- 类别体系 ----------
# 原始类别 -> [(一级类, 二级类)]；复合类别拆成多条
CAT = {
    '病性':      [('病性', '')],
    '病势':      [('病势', '')],
    '病程':      [('病程', '')],
    '病龄':      [('病龄', '')],
    '发病年龄':  [('病龄', '')],
    '病时':      [('病时', '时机')],
    '发病季节':  [('病时', '季节')],
    '病因':      [('病因', '直接病因')],
    '病原':      [('病因', '病原体')],
    '发病诱因':  [('诱因', '')],
    '感染途径':  [('传播', '感染途径')],
    '发病态势':  [('流行', '态势')],
    '分布':      [('流行', '分布')],
    '发病率':    [('流行', '发病率')],
    '病危害':    [('危害预后', '危害')],
    '死因':      [('危害预后', '死因')],
    '预后':      [('危害预后', '预后')],
    '确诊指标':  [('确诊', '')],
    '病理/剖检': [('病理', '')],
    '病又名':    [('别名', '')],
    '病特征':    [('特征组合', '')],       # 单独处理
    '病损':      [('特征组合', '')],       # 内容为症状簇描述，与病特征同路
    # 复合类别 → 拆行
    '病势/病理剖检': [('病势', ''), ('病理', '')],
    '死因/病势':     [('危害预后', '死因'), ('病势', '')],
    '病因/传播途径': [('病因', '直接病因'), ('传播', '感染途径')],
    '病因/诱因':     [('病因', '直接病因'), ('诱因', '')],
    '病危害/死亡率': [('危害预后', '危害')],
}
DIAG = {'病性', '病势', '病程', '病龄', '病时', '病因', '诱因'}   # 进诊断打分
AUX = {'确诊', '病理', '别名'}                                    # 不进打分
EPI = {'传播', '流行', '危害预后'}                                # 流行病学/风险提示

rows = list(csv.reader(open(os.path.join(ROOT, '羊病元数据_最终版.csv'), encoding='utf-8-sig')))[1:]
rows = [r for r in rows if len(r) >= 4 and r[0].strip()]

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】]', '', s)
    s = re.sub(r'[，。；、\s]', '', s)
    return s

# ---------- 展开 ----------
recs = []
for r in rows:
    dis, cat, content, w = r[0].strip(), r[1].strip(), r[2].strip(), r[3].strip()
    targets = CAT.get(cat)
    if not targets:
        targets = [('未分类', cat)]
    for c1, c2 in targets:
        note = []
        if len(targets) > 1:
            note.append('复合类别拆分')
        if w not in ('5', '10', '15', '35'):
            note.append('权重非标(%s)' % w)
        if c1 == '特征组合':
            note.append('走07/08组合流程，不进本表打分')
        if c1 in AUX:
            note.append('辅助信息，不进诊断打分')
        recs.append(dict(dis=dis, raw_cat=cat, c1=c1, c2=c2, content=content, w=w,
                         note='；'.join(note)))

# ---------- 同病同(一级类,二级类) 多条 → 合并候选 ----------
def bigram(s):
    s = canon(s)
    return {s[i:i + 2] for i in range(len(s) - 1)} or {s}

def jac(a, b):
    A, B = bigram(a), bigram(b)
    return len(A & B) / len(A | B) if A | B else 0

groups = collections.defaultdict(list)
for x in recs:
    groups[(x['dis'], x['c1'], x['c2'])].append(x)

for i, ((d, c1, c2), lst) in enumerate(groups.items(), 1):
    if len(lst) < 2:
        lst[0]['grp'] = ''
        lst[0]['act'] = '保留'
        continue
    gid = 'M%03d' % i
    for a in lst:
        best, bv = None, 0
        for b in lst:
            if a is b:
                continue
            v = jac(a['content'], b['content'])
            if v > bv:
                best, bv = b, v
        a['grp'] = gid
        a['sim'] = '%.2f' % bv
        if bv >= 0.6:
            a['act'] = '合并候选（与同类高度相似）'
        elif c1 == '病时' and c2 == '季节':
            a['act'] = '保留（季节可多条并列）'
        else:
            a['act'] = '保留（同病同类多条，需人工裁）'

# 权重档位建议
def w_suggest(w, c1):
    if not w.isdigit():
        return w, '无法解析'
    n = int(w)
    if c1 in AUX:
        return w, '辅助类，建议不计分'
    if n in (5, 10, 15, 35):
        return w, ''
    if n == 20:
        return '15', '非标档位：20→15（或按临床升为35）'
    if n == 50:
        return '35', '非标档位：50→35'
    return str(min(max(n, 5), 35)), '超范围，已夹到 5~35'

# ---------- 输出 ----------
wr = csv.writer(open(os.path.join(OUT, '元数据_规范草案.csv'), 'w', encoding='utf-8-sig', newline=''))
wr.writerow(['疾病名称', '一级类', '二级类', '是否进诊断打分', '内容（原文）', '内容（规范化）',
             '权重', '建议权重', '处理动作', '合并组', '相似度', '原始类别', '备注'])
for x in sorted(recs, key=lambda y: (y['dis'], y['c1'], y['c2'])):
    sw, wnote = w_suggest(x['w'], x['c1'])
    note = '；'.join([n for n in [x['note'], wnote] if n])
    wr.writerow([x['dis'], x['c1'], x['c2'],
                 '是' if x['c1'] in DIAG else ('否（辅助）' if x['c1'] in AUX else '否（风险提示）'),
                 x['content'], x['content'], x['w'], sw, x.get('act', ''), x.get('grp', ''),
                 x.get('sim', ''), x['raw_cat'], note])

# ---------- 问题清单 ----------
prob = csv.writer(open(os.path.join(OUT, '元数据_问题清单.csv'), 'w', encoding='utf-8-sig', newline=''))
prob.writerow(['问题类型', '疾病', '类别', '说明', '涉及条数'])

# 1 权重非标
bad = [x for x in recs if x['w'] not in ('5', '10', '15', '35')]
for x in bad:
    prob.writerow(['权重非标', x['dis'], '%s/%s' % (x['c1'], x['c2']),
                   '权重=%s，不在 5/10/15/35 档内' % x['w'], 1])

# 2 重复候选
for (d, c1, c2), lst in groups.items():
    if len(lst) < 2:
        continue
    if any('合并候选' in (a.get('act') or '') for a in lst):
        prob.writerow(['同病同类重复', d, '%s/%s' % (c1, c2),
                       ' / '.join(a['content'][:30] for a in lst), len(lst)])
    elif len(lst) >= 2:
        prob.writerow(['同病同类多条', d, '%s/%s' % (c1, c2),
                       ' / '.join(a['content'][:26] for a in lst), len(lst)])

# 3 覆盖缺口
grp = {}
for r in list(csv.reader(open(os.path.join(ROOT, 'fzname_202607021514.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) >= 3:
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]
alld = {d for v in grp.values() for d in v}
mdn = {x['dis'] for x in recs}
for d in sorted(alld - mdn):
    prob.writerow(['疾病无元数据', d, '', '表内存在但元数据表无任何条目', 0])
for d in sorted(mdn - alld):
    prob.writerow(['元数据疾病名不在表内', d, '', '疑似占位或错名', 0])

# 4 每病条数过少
cnt = collections.Counter(x['dis'] for x in recs if x['c1'] in DIAG)
for d, n in sorted(cnt.items(), key=lambda x: x[1]):
    if n <= 1:
        prob.writerow(['诊断类元数据不足', d, '', '诊断类（病性/病势/病程/病龄/病时/病因/诱因）仅 %d 条' % n, n])

# 5 缺基础三项
base = {'病势', '病因', '病龄'}
for d in sorted(alld & mdn):
    have = {x['c1'] for x in recs if x['dis'] == d}
    miss = base - have
    if miss:
        prob.writerow(['缺基础元数据', d, '/'.join(sorted(miss)), '建议至少补齐 病势/病因/病龄', len(miss)])

print('草案行数', len(recs))
print('一级类分布', dict(collections.Counter(x['c1'] for x in recs)))
print('权重非标', len(bad), '｜同病同类多条的组', sum(1 for v in groups.values() if len(v) > 1))
print('疾病无元数据', len(alld - mdn), '｜元数据疾病不在表内', sorted(mdn - alld))
print('输出目录', OUT)
