# -*- coding: utf-8 -*-
"""
S2c 部位判定细化（第 4~6 轮审核）
================================
两条新依据：
  1) 人工审核已写在 S2b_写法分类.csv 的「亚部位」列 —— 以人工为准
  2) 判定部位时必须结合 zlfz 中该部位**同时出现的性质**来理解
     （例：「血」+ 性质「贫血-渐进性」→ 其实是贫血状态，不是"血颜色"；
       「展一色」+ 性质「血红蛋白尿/血尿」→ 其实是尿色）

输出：
  ../kb_v3/S2c_写法分类.csv       最终判定（人工 + 共现性质）
  ../kb_v3/S2c_部位性质搭配.csv   每个部位的常见性质清单（S3 的输入）
  ../kb_v3/S2c_冲突清单.csv       部位判定与性质语义矛盾的条目
  ../kb_v3/S2c_审核记录.md        第 4~6 轮审核记录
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

# ---------- 读入 S2b（含人工批注） ----------
b = list(csv.reader(open(os.path.join(OUT, 'S2b_写法分类.csv'), encoding='utf-8-sig')))[1:]
recs = [dict(raw=r[0], n=int(r[1]), type=r[2], sys=r[3], organ=r[4], sub=r[5], note=r[6]) for r in b]

# ---------- 部位-性质 共现 ----------
rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]
co = collections.defaultdict(collections.Counter)
for r in rows:
    if r[3].strip():
        co[r[2].strip()][r[3].strip()] += 1

# ---------- 人工意见解释 ----------
BG_MAP = [
    ('新生后代', '病龄'), ('起始病变', '待定-病变起始'), ('诊断操作', '确诊-操作'),
    ('流行特征', '流行'), ('寄生虫寄生部位', '病因-病原体'), ('寄生虫足部', '病性'),
    ('寄生虫特征', '病性'), ('病原', '病因-病原体'), ('血颜色', '待定-血颜色'),
]

def apply_manual(x):
    """人工批注优先；返回新的 (type, sys, organ, sub, note) 或 None 表示不改"""
    m = x['sub'].strip()
    if not m:
        return None
    if m == '删除该写法':
        return ('NOISE', '', '', '', '人工：删除该写法')
    if m == '已人工':
        return None
    if m.startswith('背景') or m.startswith('消化：'):
        for k, v in BG_MAP:
            if k in m:
                if v == '待定-病变起始' or v == '待定-血颜色':
                    return ('UNKNOWN', '', '', m, '人工：%s，仍需定类' % m)
                return ('BACKGROUND', '背景', v, '', '人工：%s' % m)
        return ('BACKGROUND', '背景', '待定', '', '人工：%s' % m)
    if m.startswith('性质') or '性质' in m:
        return ('UNKNOWN', '', '', m, '人工：%s' % m)
    if '新生羔羊' in m:
        return ('STATE', '全身', '贫血', '', '人工：%s（羔羊贫血属状态）' % m)
    if x['type'] == 'PART':
        return ('PART', x['sys'], x['organ'], m, '人工指定亚部位：%s' % m)
    return ('UNKNOWN', '', '', m, '人工：%s，需补系统/器官' % m)

# ---------- 结合性质的定向修正（第 5 轮） ----------
CO_FIX = {
    '病始于':   ('BACKGROUND', '背景', '待定', '', '人工：起始病变部位，性质不足以定类'),
    '羔-新羔': ('BACKGROUND', '背景', '病龄', '', '人工：新生后代情况'),
    '运-肘':   ('PART', '运动', '关节', '肘', '人工：肘部'),
    '消-消化': ('VAGUE', '', '消化', '', '人工：消化情况'),
    '诊-半阻': ('OPER', '', '食管半阻探查', '', '人工：诊断操作'),
    '血':      ('STATE', '全身', '贫血', '', '性质为「贫血-渐进性」，实为贫血状态，非"血颜色"'),
    '羔一血':  ('STATE', '全身', '贫血', '', '性质为「贫血-渐进性」，同上'),
    '展一色':  ('MEASURE', '', '尿色', '', '性质为「血红蛋白尿/血尿」，实为尿色（错字：展→尿）'),
    '羔-站立': ('PART', '运动', '姿态', '', '性质为「困难」→ 站立困难，部位=姿态'),
    '闭':      ('PART', '五官', '鼻', '鼻腔', '性质为「炎烂痂血红肿」「黏脓性分泌物」→ 鼻孔闭塞，待复核'),
    '鼻色':    ('PART', '五官', '鼻', '鼻涕', '性质为「涕铁锈色/出血」→ 实为鼻涕颜色，部位取鼻涕'),
    '鼻声':    ('PART', '五官', '鼻', '鼻声', '性质为「鼾声/塞音/喷嚏」→ 鼻声为独立亚部位'),
    '眼分泌物': ('PART', '五官', '眼', '眼分泌物', '性质为「水样/脓性/结干」→ 分泌物为独立亚部位'),
    '鼻出血':  ('PART', '五官', '鼻', '鼻腔', '性质为出血'),
    '鼻痒':    ('PART', '五官', '鼻', '一般', '痒为性质，部位取鼻'),
    '鼻膜':    ('PART', '五官', '鼻', '鼻黏膜', '性质为「糜烂出血/脓血痂」→ 鼻黏膜'),
    '羔-新羔': ('BACKGROUND', '背景', '病龄', '', '人工：新生后代情况 → 病龄'),
    '羔一新羔': ('BACKGROUND', '背景', '病龄', '', '人工：同上'),
    '消-消化': ('VAGUE', '', '消化', '', '人工：消化情况 → 笼统，需细化'),
    '消一消化': ('VAGUE', '', '消化', '', '人工：同上'),
    '诊-全阻': ('OPER', '', '食管阻塞探查', '', '人工：诊断操作'),
    '诊用手':  ('OPER', '', '手法触诊', '', '人工：诊断操作（手=用手）'),
    '诊':      ('OPER', '', '诊断操作', '', '人工：诊断操作'),
    '病-流行': ('BACKGROUND', '背景', '流行', '', '人工：流行特征'),
    '虫一寄':  ('BACKGROUND', '背景', '病因', '', '人工：寄生虫寄生部位'),
    '虫足':    ('BACKGROUND', '背景', '病性', '', '人工：寄生虫足部特征'),
    '虫-蛆':   ('BACKGROUND', '背景', '病性', '', '人工：寄生虫特征'),
    '病原一霉': ('BACKGROUND', '背景', '病因', '', '人工：病原'),
    '消-含':   ('NOISE', '', '', '', '人工：删除该写法'),
    '消一类味': ('PART', '消化', '粪便', '', '人工：应为消化-粪便'),
    '运-肘':   ('PART', '运动', '关节', '肘', '人工：肘部'),
    '运一肘':  ('PART', '运动', '关节', '肘', '人工：肘部'),
    '血':      ('STATE', '全身', '贫血', '', '性质为「贫血-渐进性」'),
}

# ---------- 执行 ----------
for x in recs:
    m = apply_manual(x)
    if m:
        x['type'], x['sys'], x['organ'], x['sub'], x['note'] = m
    if canon(x['raw']) in CO_FIX:
        x['type'], x['sys'], x['organ'], x['sub'], x['note'] = CO_FIX[canon(x['raw'])]

# ---------- 冲突检查：性质串里出现"别的器官" ----------
ORGAN_WORDS = {
    '眼': ['眼', '结膜', '角膜', '瞳孔', '视力', '泪'],
    '鼻': ['鼻', '涕', '鼾', '喷嚏'],
    '耳': ['耳'],
    '口唇': ['口', '唇'], '舌': ['舌'], '口腔黏膜': ['口膜', '黏膜', '溃烂'],
    '牙齿': ['齿', '龈'],
    '乳房': ['乳房', '乳'], '乳头': ['乳头', '乳'],
    '蹄部': ['蹄'], '四肢': ['肢', '跛'], '关节': ['关节'], '肌肉': ['肌'],
    '腹部': ['腹', '肷'], '粪便': ['粪', '泻'], '瘤胃': ['瘤胃'], '肠道': ['肠'],
    '尿': ['尿'], '子宫': ['子宫'], '阴道': ['阴道'], '阴门': ['阴门', '阴户'],
    '意识状态': ['精神', '意识', '兴奋', '沉郁', '昏睡'],
    '皮肤': ['皮', '疹', '痂', '脓疱'], '被毛': ['毛'],
    '呼吸节律': ['呼吸'], '咳嗽': ['咳'], '肺部听诊': ['啰音', '捻发', '肺泡'],
    '胸部': ['胸'], '咽喉': ['咽喉', '咽'],
    '腰背': ['腰', '背'], '头颈': ['头', '颈'], '尾部': ['尾'],
    '食欲': ['食欲', '采食'], '流涎': ['涎'], '咀嚼': ['咀嚼', '磨牙'],
    '整体': ['全身', '消瘦', '脱水'], '淋巴结': ['淋巴'], '黏膜色': ['黏膜', '苍白', '黄染'],
}
ORGAN_ALIAS = {'一般': '', '眼分泌物': '眼', '鼻涕': '鼻', '鼻声': '鼻', '泪水': '眼'}

def conflict(x):
    if x['type'] != 'PART':
        return ''
    fs = co.get(x['raw']) or collections.Counter()
    own_organ = ORGAN_ALIAS.get(x['sub'], x['organ'])
    own = ORGAN_WORDS.get(own_organ, [])
    hit = []
    for f, c in fs.most_common(6):
        for org, kws in ORGAN_WORDS.items():
            if org == own_organ:
                continue
            if any(k in f for k in kws) and not any(o in f for o in own):
                hit.append('%s(%dx)' % (f[:14], c))
    return '；'.join(sorted(set(hit))[:3])

# ---------- 输出 ----------
NAME = {'PART': '解剖部位', 'VAGUE': '笼统系统词', 'STATE': '状态体征', 'MEASURE': '测量指标',
        'PATHO': '病理所见', 'OPER': '检查操作', 'DISEASE': '病名混入', 'BACKGROUND': '背景类',
        'UNKNOWN': '待人工', 'NOISE': '噪声'}

w1 = csv.writer(open(os.path.join(OUT, 'S2c_写法分类.csv'), 'w', encoding='utf-8-sig', newline=''))
w1.writerow(['原始部位', '行数', '类型', '系统', '器官', '亚部位', '去向/说明',
             '常见性质（zlfz 共现，前5）', '性质种类数'])
for x in sorted(recs, key=lambda y: (y['type'] != 'PART', -y['n'])):
    fs = co.get(x['raw']) or collections.Counter()
    top = ' / '.join('%s(%dx)' % (k[:16], v) for k, v in fs.most_common(5))
    w1.writerow([x['raw'], x['n'], x['type'], x['sys'], x['organ'], x['sub'], x['note'],
                 top, len(fs)])

w2 = csv.writer(open(os.path.join(OUT, 'S2c_部位性质搭配.csv'), 'w', encoding='utf-8-sig', newline=''))
w2.writerow(['定位', '部位写法数', '行数', '常见性质（前8，含次数）'])
agg = collections.defaultdict(lambda: {'n': 0, 'ways': 0, 'fs': collections.Counter()})
for x in recs:
    if x['type'] != 'PART':
        continue
    k = '%s-%s%s' % (x['sys'], x['organ'], ('/' + x['sub']) if x['sub'] else '')
    agg[k]['n'] += x['n']; agg[k]['ways'] += 1
    agg[k]['fs'].update(co.get(x['raw']) or {})
for k, d in sorted(agg.items(), key=lambda kv: -kv[1]['n']):
    w2.writerow([k, d['ways'], d['n'],
                 ' / '.join('%s(%dx)' % (a[:20], b) for a, b in d['fs'].most_common(8))])

w3 = csv.writer(open(os.path.join(OUT, 'S2c_冲突清单.csv'), 'w', encoding='utf-8-sig', newline=''))
w3.writerow(['原始部位', '行数', '当前定位', '性质里出现的"别人器官"', '建议'])
n_cf = 0
for x in sorted(recs, key=lambda y: -y['n']):
    c = conflict(x)
    if c:
        n_cf += 1
        w3.writerow([x['raw'], x['n'], '%s-%s' % (x['sys'], x['organ']), c,
                     '核对该部位与性质是否来自不同行，避免串行'])

tn = collections.Counter()
for x in recs:
    tn[x['type']] += x['n']
tot = sum(x['n'] for x in recs)
print('类型分布（行数 / 占比）：')
for t, n in sorted(tn.items(), key=lambda y: -y[1]):
    print('   %-10s %-6s %5d  %5.1f%%' % (t, NAME[t], n, 100 * n / tot))
print('解剖部位定位：%d ｜ 待人工：%d 个写法 ｜ 冲突条目：%d' %
      (len(agg), sum(1 for x in recs if x['type'] == 'UNKNOWN'), n_cf))
