# -*- coding: utf-8 -*-
"""S15 二次补别名（保守）
来源：性质标准词表的同义写法、低频挂载记录、dict_fragment/dict_feature
校验：每个候选都用引擎的匹配器模拟一遍，只有"命中且不串到别的性质"才接收
输出：追加 program/dict_alias_add.csv；拒绝项写 kb_v3/S15_别名拒绝清单.csv
"""
import csv, os, re, sys, collections

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FC = os.path.join(BASE, 'final_csv')
PROG = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, 'engine'))
from engine import KB

kb = KB()
SYM = [r for r in kb.nodes.values() if r['节点类型'] == '症状']
feat_nodes = collections.defaultdict(list)
for r in SYM:
    feat_nodes[r['标准性质']].append(r)
ALLFEAT = set(feat_nodes)
NODEFEAT = {nid: r['标准性质'] for nid, r in kb.nodes.items() if r['节点类型'] == '症状'}

exist = set()
for r in SYM:
    for a in re.split(r'[/、;；]', r['口语别名'] or ''):
        a = a.strip()
        if a:
            exist.add((r['标准部位'], r['标准性质'], a))
old = list(csv.DictReader(open(os.path.join(PROG, 'dict_alias_add.csv'), encoding='utf-8-sig')))
for r in old:
    exist.add((r['部位'], r['性质'], r['别名']))

# ---------- 候选收集 ----------
cand = collections.defaultdict(set)   # 别名 -> {性质}
src = collections.defaultdict(set)

for r in csv.DictReader(open(os.path.join(BASE, 'kb_v3', 'S3b_性质标准词表.csv'), encoding='utf-8-sig')):
    f = (r['标准性质'] or '').strip()
    if f not in feat_nodes:
        continue
    for a in re.split(r'[/、]', r['同义写法'] or ''):
        a = a.strip()
        if a and a != f:
            cand[a].add(f)
            src[a].add('标准词表')

for r in csv.DictReader(open(os.path.join(BASE, 'kb_v3', 'S3b_低频挂载记录.csv'), encoding='utf-8-sig')):
    a = (r['低频标准值'] or '').strip()
    tgt = (r['挂载到'] or '').strip()
    if not a or not tgt:
        continue
    if tgt in feat_nodes:
        cand[a].add(tgt)
        src[a].add('低频挂载')
    else:
        # 挂载到的是某个节点写法，取其后半段作性质
        t = re.split(r'[-｜|]', tgt)[-1].strip()
        if t in feat_nodes:
            cand[a].add(t)
            src[a].add('低频挂载')

for fn in ('dict_fragment.csv', 'dict_feature.csv'):
    p = os.path.join(PROG, fn)
    if not os.path.exists(p):
        continue
    for r in csv.DictReader(open(p, encoding='utf-8-sig')):
        a = (r.get('分项原文') or r.get('原始性质') or '').strip()
        t = (r.get('目标原始性质') or r.get('标准性质') or '').strip()
        if a and t and t in feat_nodes and a != t:
            cand[a].add(t)
            src[a].add(fn)

# 低频别名池里未被映射的：去掉部位前缀后再试
PART_PRE = re.compile(r'^(口腔|口唇|口腔黏膜|口|鼻|眼|耳|蹄|乳房|子宫|阴道|瘤胃|瓣胃|皱胃|粪便|皮肤|被毛|关节|淋巴结|头颈|四肢|全身)\s*[-—｜|]?')
DEGREE = re.compile(r'(轻度|严重|明显|少量|大量|轻微|极度|稍|略|较)$')
for r in csv.DictReader(open(os.path.join(BASE, 'kb_v3', 'S3b_低频性质别名.csv'), encoding='utf-8-sig')):
    a = (r['低频原表述'] or '').strip()
    if not a or len(a) < 2:
        continue
    b = PART_PRE.sub('', a)
    b2 = DEGREE.sub('', b)
    for x in (b, b2):
        if x and x != a and x in feat_nodes:
            cand[a].add(x)
            src[a].add('去部位/程度')

PART_HINT = [('口腔黏膜', '五官-口腔黏膜'), ('口唇', '五官-口唇'), ('口腔', '五官-口腔黏膜'),
             ('瘤胃', '消化-瘤胃'), ('瓣胃', '消化-瓣胃'), ('皱胃', '消化-皱胃'), ('粪便', '消化-粪便'),
             ('乳房', '泌尿生殖-乳房'), ('子宫', '泌尿生殖-子宫'), ('阴道', '泌尿生殖-阴道'),
             ('关节', '运动-关节'), ('蹄', '运动-蹄部'), ('头颈', '运动-头颈'), ('淋巴结', '全身-淋巴结'),
             ('皮肤', '皮肤-皮肤'), ('被毛', '皮肤-被毛'), ('鼻', '五官-鼻'), ('眼', '五官-眼'),
             ('耳', '五官-耳'), ('舌', '五官-舌')]

# ---------- 校验 ----------
OK, REJ = [], []
for a, feats in sorted(cand.items()):
    if len(feats) > 1:
        REJ.append([a, '跨性质冲突', ' / '.join(sorted(feats))])
        continue
    if len(a) < 2 or len(a) > 12:
        REJ.append([a, '长度不符', ''])
        continue
    if re.search(r'[、/|｜→]|^[\d\.\-~～]+$', a) or a in ALLFEAT:
        REJ.append([a, '含符号/与标准名同形', ''])
        continue
    f = next(iter(feats))
    # 部位感知：别名里带部位词时，只挂到该部位；不带则要求该性质节点 ≤3 个
    hint = ''
    for ph, pn in PART_HINT:
        if ph in a:
            hint = ph
            break
    if hint:
        targets = [n for n in feat_nodes[f] if hint in n['标准部位']]
        if not targets:
            REJ.append([a, '部位与目标不符', f])
            continue
    else:
        if len(feat_nodes[f]) > 3:
            REJ.append([a, '目标过泛（无部位线索）', f])
            continue
        targets = feat_nodes[f]
    if re.search(r'[在的是了]', a) and len(a) > 6:
        REJ.append([a, '疑句子片段', f])
        continue
    # 冲突判定：别名里若包含"另一种性质"的字样，且没有部位线索区分，就会串味
    other = sorted({f2 for f2 in ALLFEAT if f2 != f and len(f2) >= 2 and f2 in a})
    if other and not hint:
        REJ.append([a, '含其它性质且无部位线索', ' / '.join(other[:3])])
        continue
    hits, _ = kb.match(a)
    hf = {NODEFEAT.get(h) for h in hits}
    if hf - {f} and not hint:
        REJ.append([a, '现有词表下会串到其它性质', ' / '.join(sorted(x for x in hf if x))])
        continue
    for nd in targets:
        if (nd['标准部位'], f, a) in exist:
            continue
        OK.append([nd['标准部位'], f, a, '同义/%s' % '/'.join(sorted(src[a]))])

# 去重
seen, out = set(), []
for x in OK:
    k = (x[0], x[1], x[2])
    if k in seen:
        continue
    seen.add(k)
    out.append(x)

with open(os.path.join(PROG, 'dict_alias_add.csv'), 'a', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerows(out)

with open(os.path.join(BASE, 'kb_v3', 'S15_别名拒绝清单.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['别名', '拒绝原因', '说明'])
    w.writerows(REJ)

print('候选 %d，接收 %d，拒绝 %d' % (len(cand), len(out), len(REJ)))
print('拒绝原因：', dict(collections.Counter(x[1] for x in REJ)))
print('接收样例：', out[:6])
