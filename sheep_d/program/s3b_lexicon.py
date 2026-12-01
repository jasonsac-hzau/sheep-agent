# -*- coding: utf-8 -*-
"""
S3b 性质标准词表（应用 D11 程度两档规则）
=========================================
用户决策：
  D11（2026-11-18）「减退」与「不振」→ **不振**；「少」与「慢」→ **慢**；
       程度型维度只保留 **两档**（轻档 + 消失档）；其余按推荐口径。
  推荐口径：纯写法差异合并；临床可分者保留；档位不跨维合并。

核心结构决定（本轮审核新增）：
  1) 部位与性质是**正交**两个维度。性质维度指性质的语义类型（形态/功能/色泽…），
     发生部位由「部位」表达。否则「溃疡」会被错误归到某个器官维度。
  2) **程度型性质必须带部位维度限定**。同一个「不振」在食欲=食欲不振、在精神=精神沉郁；
     同一个「慢」在反刍=反刍慢、在瘤胃=蠕动慢。所以标准值的键是 (标准性质, 限定部位维度)，
     不是单纯的性质字符串。这是「性质必须结合部位理解」的最终落地。

输出：
  program/dict_grade.csv            程度分档规则（可人工维护）
  ../kb_v3/S3b_性质标准词表.csv      标准性质 ID / 语义维度 / 档位 / 限定部位维度 / 同义写法
  ../kb_v3/S3b_性质到节点映射.csv    原子 × 标准部位 → 标准性质（建边直接可用）
  ../kb_v3/S3b_低频性质别名.csv      低频原表述（不建节点，只作检索别名，供 RAG 召回）
  ../kb_v3/S3b_低置信原子.csv        需人工复核的原子（长句/错字/歧义）
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT = os.path.join(ROOT, 'kb_v3')

# ============ 0. 工具 ============
def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

# ============ 1. 部位：原始写法 → 标准部位（读 S2c 成果） ============
PARTS = {}
path_part = os.path.join(OUT, 'S2c_写法分类.csv')
if os.path.exists(path_part):
    for r in list(csv.reader(open(path_part, encoding='utf-8-sig')))[1:]:
        if len(r) < 5 or r[2] != 'PART':
            continue
        raw, sysn, organ, sub = r[0], r[3], r[4], (r[5] if len(r) > 5 else '')
        PARTS[canon(raw)] = '%s-%s%s' % (sysn, organ, ('/' + sub.strip()) if sub.strip() else '')

def std_part(raw):
    return PARTS.get(canon(raw), canon(raw))

# ============ 2. 程度分档规则（D11） ============
TWO_GRADE = {
    '食欲':     ('不振', '废绝', '亢进'),
    '饮欲':     ('不振', '废绝', '亢进'),
    '反刍':     ('减慢', '停止', None),
    '瘤胃蠕动': ('减慢', '停止', None),
    '嗳气':     ('减慢', '停止', None),
    '排粪':     ('减慢', '停止', None),
    '排尿':     ('迟缓', '停止', None),   # 排尿用「迟缓」更符合临床表述
}
GRADE_WORD = {
    '不振': 'light', '减退': 'light', '减少': 'light', '减缓': 'light', '减慢': 'light',
    '减弱': 'light', '降低': 'light', '下降': 'light', '少': 'light', '慢': 'light',
    '弱': 'light', '差': 'light', '欠佳': 'light', '轻微': 'light', '减轻': 'light',
    '废绝': 'gone', '消失': 'gone', '停止': 'gone', '停': 'gone', '无': 'gone', '绝': 'gone',
    '增多': 'high', '增加': 'high', '升高': 'high', '增强': 'high', '增快': 'high',
    '加快': 'high', '亢进': 'high', '多': 'high', '快': 'high', '强': 'high',
}
DIM_KW = [
    ('食欲', ['食欲']), ('饮欲', ['饮水', '饮欲']), ('反刍', ['反刍']), ('嗳气', ['嗳气']),
    ('瘤胃蠕动', ['瘤胃', '前胃', '瓣胃', '皱胃']), ('排粪', ['粪便', '肛门']),
    ('排尿', ['尿']), ('精神', ['意识状态', '精神']), ('体温', ['体温']),
    ('呼吸', ['呼吸节律', '呼出气', '咳嗽', '肺', '胸部']),
    ('运动', ['步态', '四肢', '蹄部', '腰背', '姿态', '肌肉', '关节', '头颈', '尾部']),
    ('皮肤', ['皮肤', '被毛']), ('黏膜', ['黏膜色']), ('体况', ['整体']),
    ('乳房', ['乳房']), ('生殖', ['流产', '胎衣', '胎儿', '子宫', '阴道', '阴门']),
    ('眼', ['眼']), ('鼻', ['鼻']),
    ('口腔', ['口唇', '口腔黏膜', '舌', '牙齿', '咀嚼', '流涎', '吞咽']),
    ('耳', ['耳']), ('叫声', ['叫声']), ('淋巴结', ['淋巴结']),
    ('腹部', ['腹部', '腹壁', '腹痛']),
]
def dim_of(stdp):
    for d, kws in DIM_KW:
        if any(k in stdp for k in kws):
            return d
    return '其它'

# ============ 3. 性质语义维度 ============
FEAT_DIM = [
    ('功能消失', ['废绝', '消失', '停止', '闭塞', '闭合', '麻痹', '瘫痪', '尿闭', '无',
                '失禁', '拒', '厌', '绝']),
    ('功能减弱', ['减退', '不振', '减少', '减弱', '降低', '下降', '迟缓', '无力', '柔软',
                '弱', '慢', '少', '不佳', '差']),
    ('功能增强', ['增多', '增加', '升高', '增强', '增快', '加快', '亢进', '促迫', '频',
                '快', '强', '多', '困难', '促', '迫']),
    ('体况改变', ['消瘦', '瘦弱', '脱水', '肥胖', '发育不良', '营养不良', '贫血', '恶病质',
                '生长受阻', '体重', '渐瘦', '消瘦']),
    ('消化功能异常', ['腹泻', '下痢', '便秘', '积食', '反流', '呕吐', '异食', '臌气', '肠鸣']),
    ('形态改变', ['肿', '胀', '臌', '大', '小', '溃疡', '糜烂', '溃烂', '结节', '丘疹', '脓疱',
                '水疱', '痂', '瘢痕', '坏死', '萎缩', '增生', '变形', '脱出', '破裂', '创',
                '裂', '硬', '凹陷', '突起', '积液', '积食', '膨大', '下垂', '脱毛',
                '障碍', '异常', '硬结', '增厚', '波动', '炎', '软', '硬']),
    ('色泽改变', ['苍白', '黄染', '黄疸', '发绀', '紫绀', '潮红', '色泽', '褪色', '色']),
    ('分泌物性状', ['脓', '黏', '浆液', '水样', '水性', '浆性', '血性', '稀', '干硬', '臭',
                '泡沫', '带血', '混血', '血', '分泌物', '渗出', '黏稠', '稀薄', '漏', '流']),
    ('行为姿态', ['兴奋', '沉郁', '不安', '转圈', '卧', '站', '姿势', '跛', '共济', '呻吟',
                '鸣叫', '叫', '磨牙', '舔', '啃', '摇晃', '僵', '震颤', '痉挛', '抽搐',
                '弓背', '伸腰', '后仰', '高举', '望腹', '蹒跚', '倒地', '不起', '蜷',
                '起卧', '踢腹', '空嚼', '低头', '抬头', '昏睡', '昏迷', '抽', '刨地', '不稳',
                '掉群', '离群', '呆立', '晃', '旋转', '抬起', '高仰', '跳', '奔']),
    ('疼痛反应', ['疼痛', '痛', '敏感']),
    ('体温改变', ['发热', '热', '凉', '寒战', '体温']),
    ('呼吸改变', ['呼吸', '咳', '喘', '啰音', '喷嚏', '鼾']),
    ('时间特征', ['急', '突发', '持续', '间歇', '反复', '渐进']),
]
def feat_dim(x):
    for d, kws in FEAT_DIM:
        if any(k in x for k in kws):
            return d
    return '其它'

# ============ 4. 同义簇（纯写法差异 / 错字） ============
SYN = {
    '精神沉郁': ['沉郁', '抑郁', '委顿', '萎靡', '萎靡不振', '委靡不振', '委摩不振',
                 '委麾不振', '精神差', '精神不振', '倦怠', '嗜睡', '懒动'],
    '兴奋':     ['兴奋', '不安', '狂躁', '烦躁', '激动', '亢奋'],
    '昏迷':     ['昏迷', '昏睡', '意识丧失', '神志不清'],
    '发热':     ['发热', '高热', '微热', '稽留热', '弛张热'],
    '体温低落': ['体温下降', '体温低', '低体温', '体温低于正常'],
    '呼吸困难': ['呼吸困难', '呼吸促迫', '呼吸费力', '呼吸浅表', '气喘'],
    '呼吸增快': ['呼吸增快', '呼吸加快', '呼吸频数', '呼吸急促'],
    '呼吸减慢': ['呼吸减慢', '呼吸缓慢', '呼吸深慢'],
    '腹式呼吸': ['腹式呼吸', '腹式为主'],
    '咳嗽':     ['咳嗽', '干咳', '湿咳', '痛咳', '频咳', '阵咳'],
    '鼻漏':     ['鼻漏', '鼻涕', '鼻液', '流鼻', '鼻分泌物'],
    '喷嚏':     ['喷嚏', '打喷嚏'],
    '腹泻':     ['腹泻', '下痢', '拉稀', '稀粪', '泻', '水样便'],
    '便秘':     ['便秘', '排粪困难', '粪干硬', '粪球'],
    '臌气':     ['臌气', '胀气', '瘤胃臌胀', '腹胀', '肚胀'],
    '腹痛':     ['腹痛', '腹部疼痛', '疝痛'],
    '流涎':     ['流涎', '流口水', '唾液增多', '口流清涎'],
    '咀嚼困难': ['咀嚼困难', '咀嚼障碍', '采食困难', '进食困难'],
    '吞咽困难': ['吞咽困难', '吞咽障碍', '咽下困难'],
    '跛行':     ['跛行', '瘸行', '运步跛'],
    '共济失调': ['共济失调', '运动失调', '步态不稳', '走路摇晃'],
    '瘫痪':     ['瘫痪', '麻痹', '截瘫', '不能站立'],
    '强直':     ['强直', '肌强直', '僵硬'],
    '震颤':     ['震颤', '颤抖', '发抖', '肌肉震颤'],
    '抽搐':     ['抽搐', '惊厥', '痉挛发作'],
    '痉挛':     ['痉挛', '肌肉痉挛'],
    '转圈':     ['转圈', '圆圈运动'],
    '水肿':     ['水肿', '浮肿', '皮下水肿'],
    '脱水':     ['脱水', '失水'],
    '消瘦':     ['消瘦', '瘦弱', '羸瘦', '进行性消瘦'],
    '贫血':     ['贫血', '黏膜苍白', '血色淡'],
    '黄疸':     ['黄疸', '黄染', '黏膜黄染'],
    '发绀':     ['发绀', '紫绀', '黏膜发绀', '青紫'],
    '丘疹':     ['丘疹', '痘疹', '痘疱'],
    '脓疱':     ['脓疱', '脓疮'],
    '溃疡':     ['溃疡', '糜烂', '溃烂'],
    '结痂':     ['结痂', '痂皮', '痂'],
    '脱毛':     ['脱毛', '掉毛', '毛脱落'],
    '血尿':     ['血尿', '尿血', '血红蛋白尿'],
    '流产':     ['流产', '小产', '胎死'],
    '胎衣不下': ['胎衣不下', '胎衣滞留', '胎盘滞留'],
    '呻吟':     ['呻吟', '咩叫', '痛苦鸣叫'],
    '淋巴结肿大': ['淋巴结肿大', '淋巴结肿胀'],
}
SYN_OF = {m: s for s, ms in SYN.items() for m in ms}

# 需与部位合成节点名的短词（单看不可解释，节点名 = 部位器官 + 该性质）
QUALIFY = {'血', '困难', '大', '小', '停', '闭', '干', '痛', '肿', '色', '量', '抽', '软', '硬',
           '无', '多', '少', '快', '慢', '强', '弱', '促', '浅', '热', '凉', '血性', '水性',
           '浆性', '臭', '稀', '障碍', '异常'}

# 部位维度 × 原子 → 指定标准值（解决跨维歧义，程度词优先于本表）
CTX_SYN = {
    ('精神', '不振'): '精神沉郁', ('精神', '减退'): '精神沉郁', ('精神', '减少'): '精神沉郁',
    ('精神', '差'): '精神沉郁', ('精神', '弱'): '精神沉郁',
    ('体况', '少'): '消瘦', ('体况', '差'): '消瘦',
    ('皮肤', '干'): '皮肤干燥', ('口腔', '干'): '口腔干燥',
    ('眼', '闭'): '眼睑闭合', ('鼻', '闭'): '鼻孔闭塞',
    ('运动', '僵'): '强直', ('黏膜', '色'): '黏膜色泽异常',
    ('体温', '高'): '发热', ('体温', '低'): '体温低落',
}

# ============ 5. 读数据：原子 × 标准部位 ============
rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]
pair = collections.Counter()
for r in rows:
    if not r[3].strip():
        continue
    sp = std_part(r[2])
    for a in canon(r[3]).split('|'):
        if a:
            pair[(a, sp)] += 1
TOTAL = sum(pair.values())

# ============ 6. 映射：原子×部位 → 标准性质 ============
STD = {}
MAP = []
LOW = []

def put(std, dim, grade, atom, sp, n):
    k = (std, dim)
    d = STD.setdefault(k, dict(grade=grade, members=set(), n=0, parts=collections.Counter()))
    d['members'].add(atom)
    d['n'] += n
    d['parts'][sp] += n
    if grade and not d['grade']:
        d['grade'] = grade

for (a, sp), n in sorted(pair.items()):
    dim = dim_of(sp)
    std, grade, why = None, '', ''
    if a in GRADE_WORD and dim in TWO_GRADE:
        light, gone, high = TWO_GRADE[dim]
        slot = GRADE_WORD[a]
        std = {'light': light, 'gone': gone, 'high': high}[slot]
        if std:
            grade = slot
            why = '程度词按「%s」维度落%s档' % (dim, {'light': '轻', 'gone': '消失', 'high': '增强'}[slot])
    if not std and (dim, a) in CTX_SYN:
        std, why = CTX_SYN[(dim, a)], '部位上下文指定'
    if not std and a in SYN_OF:
        std, why = SYN_OF[a], '同义簇'
    if not std and (len(a) >= 12 or len(a) == 1):
        std = a
        why = '长句，建议拆分' if len(a) >= 12 else '单字，需人工补全'
        LOW.append([a, sp, n, dim, why])
    if not std:
        std, why = a, '保留原表述'
    qdim = dim if grade else ''
    put(std, qdim, grade, a, sp, n)
    MAP.append([a, sp, ('%s·%s' % (qdim, std)) if qdim else std, grade, why, n])

# ============ 7. 定型：高频入词表，低频入别名池 ============
MIN_N, SIM_TH = 4, 0.60
CORE = {k: v for k, v in STD.items() if v['n'] >= MIN_N}
def bigrams(x):
    y = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', x)
    return set(y[i:i + 2] for i in range(len(y) - 1)) or {y}

MOUNT, TAIL = [], collections.Counter()
for (std, qd), v in list(STD.items()):
    if (std, qd) in CORE:
        continue
    A = bigrams(std)
    best, bs = None, 0.0
    for (cs, cq) in CORE:
        if cq != qd:
            continue
        B = bigrams(cs)
        j = len(A & B) / len(A | B) if A | B else 0
        if j > bs:
            best, bs = (cs, cq), j
    if best and bs >= SIM_TH:
        CORE[best]['members'] |= v['members']
        CORE[best]['n'] += v['n']
        CORE[best]['parts'].update(v['parts'])
        MOUNT.append([std, qd, v['n'], best[0], '%.2f' % bs, '自动挂载', ''])
        del STD[(std, qd)]
    else:
        TAIL[std] += v['n']
        MOUNT.append([std, qd, v['n'], '', '', '入低频别名池', ''])
        del STD[(std, qd)]

# ============ 8. 输出 ============
w0 = csv.writer(open(os.path.join(BASE, 'dict_grade.csv'), 'w', encoding='utf-8-sig', newline=''))
w0.writerow(['部位维度', '轻档标准值', '消失档标准值', '增强档标准值', '轻档同义写法',
             '消失档同义写法', '说明'])
for dim, (l, g, h) in TWO_GRADE.items():
    w0.writerow([dim, l, g, h or '', '减退/不振/减少/减缓/减慢/减弱/降低/下降/少/慢/弱/差',
                 '废绝/停止/消失/停/无', 'D11：只保留两档；轻档按维度取名（食欲→不振、节律→慢）'])

order = sorted(CORE.items(), key=lambda x: (-x[1]['n'], x[0][0]))
w1 = csv.writer(open(os.path.join(OUT, 'S3b_性质标准词表.csv'), 'w', encoding='utf-8-sig', newline=''))
w1.writerow(['标准性质ID', '标准性质', '限定部位维度', '档位', '性质语义维度', '需与部位合成',
             '主要发生部位（前3）', '同义写法数', '覆盖次数', '同义写法', '人工确认', '备注'])
for i, ((std, qd), d) in enumerate(order, 1):
    gtxt = {'light': '轻档', 'gone': '消失档', 'high': '增强档'}.get(d['grade'], '')
    w1.writerow(['F%04d' % i, std, qd, gtxt, feat_dim(std), '是' if std in QUALIFY else '',
                 ' / '.join('%s(%d)' % (p, c) for p, c in d['parts'].most_common(3)),
                 len(d['members']), d['n'], ' / '.join(sorted(d['members'])[:20]), '', ''])

w2 = csv.writer(open(os.path.join(OUT, 'S3b_性质到节点映射.csv'), 'w', encoding='utf-8-sig', newline=''))
w2.writerow(['原子', '标准部位', '标准性质（限定维度·性质）', '档位', '依据', '次数'])
for r in sorted(MAP, key=lambda x: (x[1], -x[5])):
    w2.writerow(r)

w3 = csv.writer(open(os.path.join(OUT, 'S3b_低频性质别名.csv'), 'w', encoding='utf-8-sig', newline=''))
w3.writerow(['低频原表述', '覆盖次数', '处理', '审核结论'])
for k, v in TAIL.most_common():
    w3.writerow([k, v, '不建节点，仅作检索别名（RAG 召回用）', ''])

w4 = csv.writer(open(os.path.join(OUT, 'S3b_低频挂载记录.csv'), 'w', encoding='utf-8-sig', newline=''))
w4.writerow(['低频标准值', '限定维度', '次数', '挂载到', '相似度', '处理', '审核结论'])
for r in sorted(MOUNT, key=lambda x: -x[2]):
    w4.writerow(r)

w5 = csv.writer(open(os.path.join(OUT, 'S3b_低置信原子.csv'), 'w', encoding='utf-8-sig', newline=''))
w5.writerow(['原子', '标准部位', '次数', '部位维度', '问题', '建议处理', '审核结论'])
for r in sorted(LOW, key=lambda x: -x[2])[:500]:
    w5.writerow(r + [''])

cov = 100 * sum(d['n'] for d in CORE.values()) / TOTAL
print('标准性质 %d 个（覆盖 %d / %d 次 = %.1f%%）' % (len(CORE), sum(d['n'] for d in CORE.values()), TOTAL, cov))
print('  程度分档 %d 维度；带限定维度的标准值 %d 个' % (len(TWO_GRADE), sum(1 for (s, q) in CORE if q)))
print('  低频入别名池 %d 个 / %d 次' % (len(TAIL), sum(TAIL.values())))
print('  低置信记录 %d 条' % len(LOW))
print('  语义维度：', dict(collections.Counter(feat_dim(s) for (s, q) in CORE).most_common()))
print('  部位未映射（沿用原写法）%d 种' % sum(1 for m in MAP if m[1] not in PARTS.values()))
