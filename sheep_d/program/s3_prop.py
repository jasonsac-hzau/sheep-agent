# -*- coding: utf-8 -*-
"""
S3 性质规范化 · 第一批
=====================
关键认识：
  1) 性质不是孤立字符串，**同一原子在不同部位下含义不同**：
     「无」在 食欲→废绝、在 反刍→停止、在 精神→无异常；
     「大」在 腹围→增大、在 步→步幅大/小需看原串；
     「血」在 口流涎→带血、在 粪→混血、在 尿→血尿。
  2) 所以必须先拆原子（2,233 串 → 1,792 原子），再做「原子 × 部位」的上下文归一。

输出：
  ../kb_v3/S3_性质原子清单.csv        1,792 个原子（频次/所在部位/建议/维度/是否需上下文）
  ../kb_v3/S3_缩写展开表.csv          缩写与符号展开（↑↓/T↑/单字补全）
  ../kb_v3/S3_单字原子_部位上下文.csv  高频单字 × 部位 → 建议标准性质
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

rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]

# ---------- 部位 → 维度 ----------
DIM = [
    ('精神状态', ['精神']), ('眼部表现', ['眼', '结膜', '角膜', '瞳孔', '眼球', '视力', '泪水']),
    ('鼻部表现', ['鼻']), ('口腔表现', ['口唇', '口腔黏膜', '舌', '牙齿']),
    ('摄食行为', ['咀嚼', '采食', '流涎', '吞咽', '反刍', '嗳气', '呕吐', '饮水']),
    ('食欲', ['食欲']), ('呼吸式样', ['呼吸']), ('咳嗽性质', ['咳嗽']),
    ('听诊与叩诊', ['肺部听诊', '胸部']), ('咽喉表现', ['咽喉']),
    ('粪便性状', ['粪']), ('瘤胃体征', ['瘤胃', '前胃', '瓣胃', '皱胃']),
    ('腹部体征', ['腹']), ('腹痛表现', ['腹痛']), ('肠道表现', ['肠']),
    ('排尿与尿性状', ['尿']), ('乳房与乳汁', ['乳房', '乳头']),
    ('繁殖表现', ['流产', '胎儿', '胎衣', '分娩', '子宫', '阴道', '阴门']),
    ('运动功能', ['姿态', '步态', '卧姿', '四肢', '肌肉', '关节', '头颈', '腰背', '尾部', '骨骼']),
    ('蹄部病变', ['蹄']), ('皮肤病变', ['皮肤']), ('被毛状态', ['被毛']),
    ('体况', ['整体']), ('黏膜色泽', ['黏膜色']), ('淋巴结', ['淋巴结']),
    ('体温', ['体温']), ('叫声', ['叫声']), ('耳部表现', ['耳']),
]
def dim_of(part):
    for d, kws in DIM:
        if any(k in part for k in kws):
            return d
    return '其它'

part_dim = {}
for r in rows:
    if r[3].strip():
        part_dim[r[2].strip()] = dim_of(r[2].strip())

# ---------- 拆原子 ----------
atoms = collections.Counter()
ctx = collections.defaultdict(collections.Counter)
dimc = collections.defaultdict(collections.Counter)
for r in rows:
    if not r[3].strip():
        continue
    p = r[2].strip()
    for a in canon(r[3]).split('|'):
        if not a:
            continue
        atoms[a] += 1
        ctx[a][p] += 1
        dimc[a][part_dim.get(p, '其它')] += 1

# ---------- 缩写/符号展开 ----------
ABBR = [
    ('T↑', '体温升高'), ('T↓', '体温下降'), ('T', '体温'),
    ('>20次/分', '>20次/分'), ('↑', '升高'), ('↓', '降低'),
    ('v', '或'), ('V', '或'), ('∨', '或'),
    ('减', '减退'), ('增', '增多'), ('拒', '拒食'), ('废', '废绝'),
    ('厌', '厌食'), ('无', '无（需按部位定：废绝/停止/未见）'),
]
GENERIC = {
    '肿': '肿胀', '干': '干燥', '软': '柔软', '硬': '坚实', '弱': '减弱', '强': '增强',
    '快': '增快', '慢': '减慢', '大': '增大', '小': '缩小', '多': '增多', '少': '减少',
    '痛': '疼痛', '停': '停止', '抽': '抽搐', '卧': '卧地', '晃': '摇晃',
    '烂': '糜烂', '炎': '炎症', '疱': '水疱或脓疱', '凹': '凹陷', '闭': '闭塞或闭合',
    '促': '促迫', '浅': '表浅', '血': '带血', '无': '无（按部位定）',
    '瘦': '消瘦', '鸣': '鸣叫', '叫': '鸣叫', '热': '发热', '凉': '发凉',
}
# 需按部位定的原子（同一字不同部位含义不同）
CTX_ATOMS = {'无', '血', '大', '小', '快', '慢', '多', '少', '停', '闭', '干', '痛', '肿', '分'}
CTX_MAP = {
    ('无', '食欲'): '废绝', ('无', '反刍'): '停止', ('无', '精神'): '无异常',
    ('无', '嗳气'): '停止', ('无', '呼吸'): '无异常',
    ('血', '粪'): '混血', ('血', '尿'): '血尿', ('血', '流涎'): '带血', ('血', '鼻'): '带血',
    ('大', '腹围'): '增大', ('大', '肚胀'): '增大', ('大', '步'): '步幅大',
    ('小', '步'): '步幅小', ('小', '腹围'): '缩小',
    ('快', '呼吸'): '增快', ('快', '病势'): '急', ('慢', '病势'): '慢', ('慢', '反刍'): '减慢',
    ('停', '反刍'): '停止', ('停', '食欲'): '废绝', ('停', '瘤胃'): '蠕动停止',
    ('闭', '眼睑'): '闭合', ('闭', '鼻'): '鼻孔闭塞', ('闭', '尿'): '尿闭',
    ('干', '口'): '干燥', ('干', '粪'): '干硬', ('干', '皮肤'): '干燥',
    ('痛', '眼睑'): '疼痛', ('痛', '蹄'): '疼痛', ('肿', '乳房'): '肿胀',
    ('分', '呼吸'): '次/分',
}

def suggest(atom):
    """返回 (建议标准性质, 依据, 是否需上下文)"""
    if atom in CTX_ATOMS:
        return ('', '需按部位定（见上下文表）', '是')
    if atom in GENERIC:
        return (GENERIC[atom], '单字补全', '否')
    if len(atom) == 1:
        return (atom, '单字，必须按部位补全', '是')
    if re.search(r'[↑↓]', atom) or re.search(r'[A-Za-z]', atom):
        x = atom.replace('↑', '升高').replace('↓', '降低')
        return (x, '符号展开', '否')
    if len(atom) >= 14:
        return (atom, '长句，建议拆分', '是')
    return (atom, '保留（词义自足）', '否')

# ---------- 输出 1：原子清单 ----------
w1 = csv.writer(open(os.path.join(OUT, 'S3_性质原子清单.csv'), 'w', encoding='utf-8-sig', newline=''))
w1.writerow(['原子', '出现次数', '主要部位（前3）', '主要维度', '建议标准性质', '依据', '是否需部位上下文'])
for a, n in atoms.most_common():
    sug, why, need = suggest(a)
    w1.writerow([a, n, ' / '.join('%s(%d)' % (p, c) for p, c in ctx[a].most_common(3)),
                 ' / '.join(d for d, _ in dimc[a].most_common(2)), sug, why, need])

# ---------- 输出 2：缩写展开表 ----------
w2 = csv.writer(open(os.path.join(OUT, 'S3_缩写展开表.csv'), 'w', encoding='utf-8-sig', newline=''))
w2.writerow(['原文', '展开为', '类型', '备注'])
seen = set()
for o, e in ABBR:
    if o in seen:
        continue
    seen.add(o)
    w2.writerow([o, e, '符号/缩写', ''])
for o, e in GENERIC.items():
    w2.writerow([o, e, '单字补全', '仅当无部位歧义时直接替换；否则查上下文表'])

# ---------- 输出 3：单字原子 × 部位 上下文 ----------
w3 = csv.writer(open(os.path.join(OUT, 'S3_单字原子_部位上下文.csv'), 'w', encoding='utf-8-sig', newline=''))
w3.writerow(['原子', '部位', '出现次数', '建议标准性质', '处理方式'])
for a in sorted(CTX_ATOMS, key=lambda x: -atoms.get(x, 0)):
    if a not in atoms:
        continue
    for p, c in ctx[a].most_common(6):
        hit = next((v for (k1, k2), v in CTX_MAP.items() if k1 == a and k2 in p), '')
        w3.writerow([a, p, c, hit or '（需人工定）',
                     '按上下文表替换' if hit else '待人工'])

# ---------- 统计 ----------
top300 = sum(n for _, n in atoms.most_common(300))
print('性质原子 %d ｜ 原子总次数 %d' % (len(atoms), sum(atoms.values())))
print('前 300 原子覆盖 %.1f%% 次数' % (100 * top300 / sum(atoms.values())))
print('需部位上下文的原子 %d 个（其中单字/短词 %d）' %
      (sum(1 for a in atoms if suggest(a)[2] == '是'),
       sum(1 for a in atoms if len(a) <= 2)))
print('上下文表已给出映射 %d 组' % len(CTX_MAP))
