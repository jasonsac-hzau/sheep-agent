# -*- coding: utf-8 -*-
"""
S4 节点定型 + df / IDF
======================
输入：S2c（部位分类）、S3b（性质映射）、S2d（病名混入判定）
输出：
  ../kb_v3/04_symptom_dict.csv      节点字典（含 RAG 预留列）
  ../kb_v3/04b_指标节点.csv          测量指标单列（R03）
  ../kb_v3/04c_性质最终名.csv        标准性质 → 最终语义名（R10 合并语义）
  ../kb_v3/05_global_weight.csv      条件权值 vs 全局 IDF 对照

本轮应用的审核结论：
  R03 指标单列，参与症状打分（S9-16 起，并保留"指标"标签作操作提示）
  R06 病理所见分档（创面/创口/创缘/创腔/伤口/腹水 参与打分，腹膜/间质/大叶 不参与）
  R08 程度轻档值 慢 → 减慢
  R10 标准性质不保留短词，按合并语义记录（粪便带血 / 呼吸困难），另挂 feat_tag 供跨部位聚合
  防偏移：节点表预留 definition / aliases / modality / confidence 四列
"""
import csv, os, re, collections, math

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT = os.path.join(ROOT, 'kb_v3')

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    # R27 修复：数字之间的 ~ 〜 - 是「区间号」，不是分隔符，先换成 ～ 保护起来
    s = re.sub(r'(?<=\d)\s*[~〜\-－]\s*(?=\d)', '～', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

# ===== R26：背景 12 类映射 / 疾病名合并 =====
BG12 = {
    '病特征': '特征组合', '病损': '特征组合', '病症': '待定',
    '病因': '病因', '病促因': '诱因', '病诱因': '诱因',
    '病势': '病势', '病性': '病性', '病时': '病时', '病季': '病时', '病期': '病时',
    '病程': '病程', '病龄': '病龄',
    '病危害': '危害预后', '病死率': '危害预后', '死率': '危害预后', '死因': '危害预后',
    '死时': '危害预后', '预后': '危害预后', '转归': '危害预后', '危害预后': '危害预后',
    '传播': '传播', '病感途径': '传播',
    '流行': '流行', '病布': '流行', '分布': '流行', '病分布': '流行', '病暴': '流行',
    '病率': '流行', '发病率': '流行',
    '确诊': '确诊', '病理': '病理',
    '病又名': '别名', '病又': '别名', '别名': '别名',
    '数值/时间': '待定', '病因-病原体': '病因', '发病': '病时', '潜伏期': '病势',
    '病巨损': '病理', '病原体': '病因',
}
DIS_MERGE = {'痛胃积食': '瘤胃积食', '肠胃炎': '胃肠炎', '腹泻型': None,
             '山羊痘': None,   # S9-2 用户决定：删除山羊痘（与绵羊痘画像高度重叠，保留绵羊痘）
             '待定病（13-1group-4）': None}   # 占位符，按用户决定直接剔除
DIS_RENAME = {'19': '待定病（13-1group-4）'}   # 13-1group 第4病为录入占位符

# ---------- 1. 部位分类 ----------
PMAP = {}       # 原写法 → dict(std, sys, organ, sub, type)
for r in list(csv.reader(open(os.path.join(OUT, 'S2c_写法分类.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) < 5:
        continue
    t = r[2]
    sysn, organ, sub = r[3], r[4], (r[5] if len(r) > 5 else '')
    std = '%s-%s%s' % (sysn, organ, ('/' + sub.strip()) if sub.strip() else '')
    PMAP[canon(r[0])] = dict(std=std, sys=sysn, organ=organ, sub=sub.strip(), type=t)

# R06：病理所见分档
PATH_SCORE = {'创面', '创腔', '创缘', '创口', '伤口', '腹水', '创伤'}
OTHER_SCORE = {'NOT': {'腹膜', '间质', '间质性', '大叶性', '小叶性'}}

# R03：指标
MEASURE = {'腹围', '尿量', '尿色', '体温', '呼吸式', '脉搏', '心律', '心音', '心率', '体重'}
# 状态 → 统一挂全身-整体
STATE_STD = '全身-整体'

# 病名混入判定（S2d）
BAD = {}
p_s2d = os.path.join(OUT, 'S2d_病名混入判定.csv')
if os.path.exists(p_s2d):
    for r in list(csv.reader(open(p_s2d, encoding='utf-8-sig')))[1:]:
        BAD[(r[0], r[1], r[2], r[3], r[4])] = (r[5], r[6], r[7])

# ---------- 2. 性质映射（原子 × 标准部位 → 标准性质） ----------
FMAP = collections.defaultdict(str)
p_s3b = os.path.join(OUT, 'S3b_性质到节点映射.csv')
for r in list(csv.reader(open(p_s3b, encoding='utf-8-sig')))[1:]:
    atom, sp, std, grade, why, n = r[0], r[1], r[2], r[3], r[4], r[5]
    FMAP[(atom, sp)] = std          # std 形如 "食欲·不振" 或 "不振"

# R13 自然化：符号/缩写 → 自然精确表述（主循环前定义）
NATURALIZE = {
    'PH值低<6': '瘤胃pH值降低', 'ph值低<6': '瘤胃pH值降低', 'PH值低': '瘤胃pH值降低',
    'PH傎低﹤6': '瘤胃pH值降低', 'T↑': '体温升高', 'T↓': '体温下降',
    '体温↑': '体温升高', '体温↓': '体温下降', '体重↓': '体重下降', '酸高': '瘤胃pH值降低',
}

# 映射未命中时的兜底（同义/错字）
FALLBACK = {'不良': '功能障碍', '障碍': '功能障碍', '紊乱': '功能障碍',
            '眼贫血': '贫血', '贫血-渐进性': '贫血', '贫血渐进性': '贫血',
            '黏膜坏死': '黏膜坏死', '程度不-': '程度不显'}

# ---------- 3. 性质最终名（R10：合并语义） ----------
# 短词：必须带器官才成立
SHORT = {'血', '困难', '大', '小', '停', '闭', '干', '痛', '肿', '色', '量', '抽', '软', '硬',
         '无', '多', '少', '快', '减慢', '强', '弱', '促', '浅', '热', '凉', '血性', '水性',
         '浆性', '臭', '稀', '障碍', '异常', '不振', '废绝', '停止', '亢进'}
# 短词 → 自然的后缀表达
SUFFIX = {
    '血': '带血', '困难': '异常', '大': '增大', '小': '缩小', '停': '停止', '闭': '闭合',
    '干': '干燥', '痛': '疼痛', '肿': '肿胀', '色': '色泽异常', '量': '异常', '抽': '抽搐',
    '软': '柔软', '硬': '坚实', '无': '未见异常', '多': '增多', '少': '减少', '快': '增快',
    '加剧': '加剧', '强': '增强', '弱': '减弱', '促': '促迫', '浅': '变浅', '热': '发热',
    '凉': '发凉', '血性': '血性', '水性': '水性', '浆性': '浆性', '臭': '恶臭', '稀': '稀薄',
    '障碍': '功能障碍', '异常': '异常', '缩短': '缩短',
}
DIMNAME = {'食欲': '食欲', '饮欲': '饮欲', '反刍': '反刍', '瘤胃蠕动': '瘤胃蠕动',
           '嗳气': '嗳气', '排粪': '排粪', '排尿': '排尿'}

def organ_name(pd):
    """器官名：优先亚部位，其次器官"""
    if pd['sub']:
        return pd['sub']
    return pd['organ']

# 部位维度内的高频同义/错字修正（在 S3b 映射之后、合成之前生效）
CMAP = {
    ('精神-意识状态', '不佳'): '精神沉郁', ('精神-意识状态', '较差'): '精神沉郁',
    ('精神-意识状态', '欠佳'): '精神沉郁', ('精神-意识状态', '不隹'): '精神沉郁',
    ('精神-意识状态', '差'): '精神沉郁', ('精神-意识状态', '减退'): '精神沉郁',
    ('全身-整体', '不佳'): '体况差', ('全身-整体', '较差'): '体况差',
    ('全身-整体', '落后'): '发育落后', ('全身-整体', '不隹'): '体况差',
    ('消化-食欲', '减退'): '食欲不振', ('消化-食欲', '差'): '食欲不振',
    ('消化-食欲', '不佳'): '食欲不振', ('消化-食欲', '少'): '食欲不振',
    ('精神-意识状态', '萎靡'): '精神沉郁', ('精神-意识状态', '委靡'): '精神沉郁',
    ('精神-意识状态', '委靡不振'): '精神沉郁', ('精神-意识状态', '萎靡不振'): '精神沉郁',
    ('精神-意识状态', '委摩不振'): '精神沉郁', ('精神-意识状态', '委麾不振'): '精神沉郁',
}
def fix_std(std, pd):
    return CMAP.get((pd['std'], std), std)

# 非症状内容：数值、时间、比例、转归 —— 混在性质字段里，必须分流出去
import re as _re
TIME_KW = ['康复', '痊愈', '恢复', '转归', '死亡', '死前', '耐过', '留观']
UNIT = _re.compile(r'(\d+(\.\d+)?\s*(%|厘米|cm|天|周|月|年|小时|分钟|kg|毫升|ml))|^(\d+(\.\d+)?)$')
EPI_KW = ['主要表现', '他症', '同群', '部分', '多数', '少数', '不显']

def is_non_symptom(x):
    """返回 (类别, 说明)；类别为空表示是正常症状"""
    if not x:
        return ('噪声', '空')
    if UNIT.search(x.replace(' ', '')):
        return ('非症状·数值/时间', '数值或时间比例，非症状性质')
    if any(k in x for k in TIME_KW):
        return ('非症状·转归', '康复/转归描述，属危害预后')
    if any(k in x for k in EPI_KW):
        return ('非症状·流行', '群体比例/大多少数，属流行或概率')
    return ('', '')

# 部位词表（用于检测"性质其实是部位"的错配）
PART_WORDS = set()
for _k, _v in PMAP.items():
    PART_WORDS.add(_v['organ'])
    if _v['sub']:
        PART_WORDS.add(_v['sub'])
PART_WORDS |= {'下颌', '后躯', '前躯', '上唇', '下唇', '耳根', '腹下', '尾根', '肩前', '膝前',
               '颊部', '额部', '鼻镜', '口角', '齿龈', '蹄冠', '蹄叉', '趾间', '会阴', '包皮'}

# R19 四类判定：性质与部位的关系
POS_ONLY = {'下颌', '后躯', '前躯', '尾部', '肩前', '膝前', '耳根', '腹下', '尾根', '鼻',
            '包皮', '关节', '鼻镜', '口角', '齿龈', '蹄冠', '蹄叉', '趾间', '会阴', '颊部',
            '额部', '上唇', '下唇', '肘', '腕', '跗', '掌', '颈', '背', '腰'}
SYMPTOM_WORDS = {'咳嗽', '震颤', '呕吐', '流产', '脱水', '鼻痂', '流涎', '咀嚼', '肠鸣',
                 '喘息', '呻吟', '抽搐', '痉挛', '瘫痪', '腹泻', '便秘', '臌气', '发热',
                 '消瘦', '贫血', '黄疸', '发绀', '水肿', '跛行', '共济失调', '磨牙', '空嚼'}
DISEASE_WORDS = {'蹄叶炎', '子宫炎', '肠炎', '肺炎', '乳房炎', '关节炎', '胃炎', '口炎'}
# 部位不精确但不算错（可归到更准确的部位）
PART_REFINE = {
    ('五官-耳/一般', '震颤'): '运动-肌肉', ('五官-眼/眼球', '震颤'): '运动-肌肉',
    ('五官-口唇', '震颤'): '运动-肌肉', ('运动-头颈', '震颤'): '运动-肌肉',
    ('皮肤-皮肤', '脱水'): '全身-整体', ('口腔-流涎', '呕吐'): '消化-呕吐',
    ('五官-口腔黏膜', '流涎'): '口腔-流涎', ('五官-鼻/一般', '鼻痂'): '五官-鼻/鼻痂',
    ('五官-鼻/鼻痂', '鼻镜'): '五官-鼻镜',
}
# R19 改判表（B/C 类）：(原标准部位, 原性质) → (新标准部位, 新性质)
# 依据：查原串确认性质来源，不臆测
R19_FIX = {
    # B 类：症状对、部位抄错
    ('口腔-流涎', '呕吐'): ('消化-呕吐', '呕吐'),
    ('五官-耳/一般', '震颤'): ('运动-肌肉', '震颤'),
    ('五官-眼/眼球', '震颤'): ('运动-肌肉', '眼球震颤'),
    ('五官-口唇', '震颤'): ('运动-肌肉', '口唇震颤'),
    ('运动-头颈', '震颤'): ('运动-肌肉', '震颤'),
    ('皮肤-皮肤', '脱水'): ('全身-整体', '脱水'),
    ('五官-鼻/一般', '鼻痂'): ('五官-鼻/鼻痂', '鼻痂'),
    ('五官-口腔黏膜', '流涎'): ('口腔-流涎', '流涎'),
    # C 类：性质是纯位置词 —— 分两种
    #  ① 有明确来源（同串还有"神经麻痹/肿痛"）→ 部位改位置，性质取那个词
    ('精神-意识状态', '后躯'): ('运动-后躯', '神经麻痹'),
    ('精神-意识状态', '下颌'): ('运动-下颌', '神经麻痹'),
    ('运动-蹄部', '关节'): ('运动-关节', '肿痛'),
    #  ② 病变分布类（"水肿蔓延到颊耳颈胸腹""在眼唇鼻颊尾肢内侧"）→ 部位不动，性质改为分布
    ('五官-口唇', '尾部'): ('五官-口唇', '病变累及多部位'),
    ('皮肤-皮肤', '鼻'): ('皮肤-皮肤', '病变累及多部位'),
    ('皮肤-皮肤', '包皮'): ('皮肤-皮肤', '病变累及多部位'),
    ('五官-鼻/鼻痂', '鼻镜'): ('五官-鼻镜', '糜烂出血'),
    # 亚部位细化（不是错，只补亚部位）
    ('全身-淋巴结', '肩前'): ('全身-淋巴结/肩前', '肿大'),
    ('全身-淋巴结', '颈'): ('全身-淋巴结/颈部', '肿大'),
    ('运动-关节', '跗'): ('运动-关节/跗', '肿痛'),
}
# D 类：性质是病名 —— 同串已有症状描述，直接丢该原子（不丢整行）
R19_DROP = {'蹄叶炎', '子宫炎', '肠炎'}

def judge_part19(part, feat):
    """返回 (类别, 说明)；空表示无需处理"""
    if feat in DISEASE_WORDS:
        return ('D 病名', '性质是病名，应转症状或病理（如 蹄｜热肿）')
    if feat in SYMPTOM_WORDS:
        if (part, feat) in PART_REFINE:
            return ('B 部位可细化', '性质是真症状，建议部位改到「%s」' % PART_REFINE[(part, feat)])
        return ('A 合法', '性质本身是症状名，部位可承载该症状')
    if feat in POS_ONLY:
        return ('C 部位错配', '性质是纯位置词，应把部位改为「%s」，性质另取' % feat)
    return ('', '')

# 部位系统允许的性质语义维度（仅作参考，不强制改判 —— R20）
ALLOW = {
    '精神': {'行为姿态'},
    '五官': {'形态改变', '分泌物性状', '色泽改变', '行为姿态', '功能消失', '功能减弱',
             '功能增强', '疼痛反应', '体况改变'},
    '口腔': {'形态改变', '分泌物性状', '功能增强', '行为姿态', '疼痛反应', '消化功能异常',
             '功能减弱', '功能消失'},
    '呼吸': {'呼吸改变', '功能增强', '功能减弱', '功能消失', '分泌物性状', '形态改变',
             '疼痛反应', '行为姿态'},
    '消化': {'消化功能异常', '分泌物性状', '形态改变', '功能减弱', '功能消失', '功能增强',
             '疼痛反应', '体况改变', '行为姿态', '时间特征'},
    '泌尿生殖': {'分泌物性状', '形态改变', '功能减弱', '功能消失', '功能增强', '体况改变',
                '时间特征', '行为姿态'},
    '运动': {'行为姿态', '形态改变', '功能减弱', '功能消失', '功能增强', '疼痛反应',
             '体况改变'},
    '皮肤': {'形态改变', '色泽改变', '分泌物性状', '功能减弱', '疼痛反应'},
    '全身': {'体况改变', '色泽改变', '功能增强', '功能减弱', '形态改变', '体温改变',
             '行为姿态', '疼痛反应'},
    '体温': {'体温改变', '功能增强', '功能减弱'},
    '发声': {'行为姿态', '功能增强'},
}
def feat_dim(x):
    FD = [('功能消失', ['废绝', '消失', '停止', '闭塞', '闭合', '麻痹', '瘫痪', '无', '失禁']),
          ('功能减弱', ['减退', '不振', '减少', '减弱', '降低', '下降', '迟缓', '无力', '柔软',
                      '弱', '慢', '少', '不佳', '差']),
          ('功能增强', ['增多', '增加', '升高', '增强', '增快', '加快', '亢进', '促迫', '频',
                      '快', '强', '多', '困难', '促']),
          ('体况改变', ['消瘦', '瘦弱', '脱水', '肥胖', '发育', '营养不良', '贫血', '恶病质',
                      '体重', '渐瘦']),
          ('形态改变', ['肿', '胀', '臌', '大', '小', '溃疡', '糜烂', '溃烂', '结节', '丘疹',
                      '脓疱', '水疱', '痂', '瘢痕', '坏死', '萎缩', '增生', '变形', '脱出',
                      '破裂', '创', '裂', '硬', '凹陷', '突起', '积液', '积食', '膨大',
                      '下垂', '脱', '障碍', '异常', '炎', '软', '干', '肿痛', '肿大', '发炎',
                      '充血', '角弓反张', '逆立', '倒立']),
          ('色泽改变', ['苍白', '黄染', '黄疸', '发绀', '紫绀', '潮红', '色泽', '褪色', '色']),
          ('分泌物性状', ['脓', '黏', '浆液', '水样', '水性', '浆性', '血性', '稀', '干硬',
                       '臭', '泡沫', '带血', '混血', '血', '分泌物', '渗出', '漏', '流', '含',
                       '液状', '乳块']),
          ('行为姿态', ['兴奋', '沉郁', '不安', '转圈', '卧', '站', '姿势', '跛', '共济', '失调',
                      '后弯', '头后弯', '仰头', '回头', '震颤', '盲目', '冲撞',
                      '呻吟', '鸣叫', '叫', '磨牙', '舔', '啃', '摇晃', '僵', '震颤', '痉挛',
                      '抽搐', '弓背', '伸腰', '后仰', '高举', '望腹', '蹒跚', '倒地', '不起',
                      '蜷', '起卧', '踢腹', '空嚼', '低头', '抬头', '昏睡', '昏迷', '抽',
                      '刨地', '不稳', '掉群', '离群', '呆立', '晃', '旋转', '抬起', '高仰']),
          ('疼痛反应', ['疼痛', '痛', '敏感']),
          ('体温改变', ['发热', '热', '凉', '寒战', '体温']),
          ('呼吸改变', ['呼吸', '咳', '喘', '啰音', '喷嚏', '鼾']),
          ('消化功能异常', ['腹泻', '下痢', '便秘', '积食', '反流', '呕吐', '异食', '臌气',
                       '肠鸣']),
          ('时间特征', ['急', '突发', '持续', '间歇', '反复', '渐进'])]
    for d, kws in FD:
        if any(k in x for k in kws):
            return d
    return '其它'

def final_feat(std, pd):
    """把 S3b 的标准值 + 部位 合成为语义完整的性质名；返回 (最终名, feat_tag)"""
    qdim, _, base = std.partition('·')
    if qdim:                                  # 程度型：维度+档位
        return qdim + base, base
    if std in SHORT:
        org = organ_name(pd)
        suf = SUFFIX.get(std, std)
        if std == '困难' and '呼吸' in pd['std']:
            return '呼吸困难', '困难'
        return org + suf, std
    return std, ''

# ---------- 3.5 R27/R28/R29 原子级修正表 ----------
# 一、部位归并（R29 前三组）：同部位两种写法并入主用形态
PART_MERGE = {
    '五官-鼻': '五官-鼻/一般',
    '五官-鼻镜': '五官-鼻/鼻镜',
    '五官-鼻/鼻黏膜': '五官-鼻/鼻腔',
}

# 二、同义/程度并列合并（R27-2/3）：原本是一句描述，合并为通用表述
ATOM_ALIAS = {
    # 眼睑：肿 + 水肿 → 肿胀（疼痛、闭合是另一回事，保留）
    ('五官-眼/眼睑', '肿'): ('五官-眼/眼睑', '肿胀'),
    ('五官-眼/眼睑', '水肿'): ('五官-眼/眼睑', '肿胀'),
    # 粪便：稀水 / 稀粥 / 软 → 稀软（程度并列合并为通用描述）
    ('消化-粪便', '稀水'): ('消化-粪便', '稀软'),
    ('消化-粪便', '稀粥'): ('消化-粪便', '稀软'),
    ('消化-粪便', '软'): ('消化-粪便', '稀软'),
    # 食欲
    ('消化-食欲', '厌'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '废'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '拒'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '拒废'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '厌食'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '拒食'): ('消化-食欲', '食欲废绝'),
    ('消化-食欲', '减'): ('消化-食欲', '食欲不振'),
    ('消化-食欲', '不思'): ('消化-食欲', '食欲不振'),
    ('消化-食欲', '不愿采食'): ('消化-食欲', '食欲不振'),
    # 眼球
    ('五官-眼/眼球', '凹'): ('五官-眼/眼球', '眼窝凹陷'),
    ('五官-眼/眼球', '眼凹'): ('五官-眼/眼球', '眼窝凹陷'),
    # 呼吸：快/促/频数>20次/分/分 → 增快（"浅"单独保留，浅表呼吸是有鉴别力的）
    ('呼吸-呼吸节律', '快'): ('呼吸-呼吸节律', '增快'),
    ('呼吸-呼吸节律', '促'): ('呼吸-呼吸节律', '增快'),
    ('呼吸-呼吸节律', '分'): ('呼吸-呼吸节律', '增快'),
    ('呼吸-呼吸节律', '频数>20次'): ('呼吸-呼吸节律', '增快'),
    ('呼吸-呼吸节律', '频数〉'): ('呼吸-呼吸节律', '增快'),
    # 卧姿
    ('运动-卧姿', '卧'): ('运动-卧姿', '卧地'),
    ('运动-卧姿', '喜卧'): ('运动-卧姿', '卧地'),
    ('运动-卧姿', '轻瘫'): ('运动-卧姿', '瘫痪'),
    # 步态
    ('运动-步态', '不稳'): ('运动-步态', '步态不稳'),
    ('运动-步态', '蹒跚'): ('运动-步态', '步态不稳'),
    ('运动-步态', '晃'): ('运动-步态', '步态不稳'),
    ('运动-步态', '晃倒'): ('运动-步态', '步态不稳'),
    ('运动-步态', '失调'): ('运动-步态', '共济失调'),
    ('运动-步态', '失调失衡'): ('运动-步态', '共济失调'),
    # 鼻涕：浆性/水性 → 浆液性
    ('五官-鼻/鼻涕', '水性'): ('五官-鼻/鼻涕', '浆液性'),
    ('五官-鼻/鼻涕', '浆性'): ('五官-鼻/鼻涕', '浆液性'),
    # 头颈
    ('运动-头颈', '弯-侧'): ('运动-头颈', '头颈歪斜'),
    ('运动-头颈', '歪斜'): ('运动-头颈', '头颈歪斜'),
    ('运动-头颈', '偏向一侧'): ('运动-头颈', '头颈歪斜'),
    # 精神：反应弱∨无 → 反应迟钝
    ('精神-意识状态', '反应弱'): ('精神-意识状态', '反应迟钝'),
    ('精神-意识状态', '无'): ('精神-意识状态', '反应迟钝'),
    # 姿态 / 全身
    ('运动-姿态', '不愿动'): ('运动-姿态', '不愿走动'),
    ('运动-姿态', '不愿走'): ('运动-姿态', '不愿走动'),
    ('全身-整体', '不起'): ('全身-整体', '起立困难'),
    ('全身-整体', '难站'): ('全身-整体', '起立困难'),
    ('运动-卧姿', '不起'): ('运动-卧姿', '起立困难'),
    # 跨部位同义（同一概念被挂在两个部位）
    ('运动-姿态', '卧'): ('运动-卧姿', '卧地'),
    ('运动-姿态', '喜卧'): ('运动-卧姿', '卧地'),
    ('运动-姿态', '不起'): ('运动-卧姿', '起立困难'),
    ('运动-姿态', '难站'): ('运动-卧姿', '起立困难'),
    ('运动-姿态', '轻瘫'): ('运动-卧姿', '瘫痪'),
    ('运动-姿态', '蹒跚'): ('运动-步态', '步态不稳'),
    ('运动-姿态', '不稳'): ('运动-步态', '步态不稳'),
    ('运动-姿态', '晃倒'): ('运动-步态', '步态不稳'),
    ('运动-姿态', '失调'): ('运动-步态', '共济失调'),
    ('运动-姿态', '步失调失衡'): ('运动-步态', '共济失调'),
    ('运动-姿态', '步失调'): ('运动-步态', '共济失调'),
    ('运动-姿态', '倒地'): ('运动-步态', '倒地'),
    ('全身-整体', '卧地'): ('运动-卧姿', '卧地'),
    ('全身-整体', '起立困难'): ('运动-卧姿', '起立困难'),
    ('全身-整体', '精神沉郁'): ('精神-意识状态', '精神沉郁'),
    # 语义修正：原句「消瘦∨瘦弱∨营养不良∨障碍」中的"障碍"指生长障碍
    ('全身-整体', '障碍'): ('全身-整体', '生长受阻'),
    ('运动-卧姿', '难站'): ('运动-卧姿', '起立困难'),
    ('运动-四肢', '1～4肢麻痹'): ('运动-四肢', '四肢麻痹'),
    ('运动-四肢', '1～2侧无力'): ('运动-四肢', '单侧或双侧无力'),
    ('泌尿生殖-乳房', '间质性乳房炎可算4乳房型'): ('泌尿生殖-乳房', '发炎'),
    # 侧别 / 肢数（R27-3）
    ('五官-眼/一般', '1侧'): ('五官-眼/一般', '单侧或双侧患病'),
    ('五官-眼/一般', '2侧患病'): ('五官-眼/一般', '单侧或双侧患病'),
    ('运动-四肢', '4肢麻痹'): ('运动-四肢', '四肢麻痹'),
    ('运动-四肢', '1肢病'): ('运动-四肢', '单肢患病'),
    ('运动-四肢', '2侧无力'): ('运动-四肢', '双侧无力'),
    # R28 疑病名 → 合并到已有「炎」节点 / 改性质
    ('五官-眼/一般', '结膜炎'): ('五官-眼/结膜', '炎'),
    ('泌尿生殖-乳房', '间质性乳房炎'): ('泌尿生殖-乳房', '发炎'),
    ('运动-关节', '滑液囊炎'): ('运动-关节', '炎'),
    ('运动-关节', '多发关节炎'): ('运动-关节', '炎'),
    ('运动-蹄部', '蹄叶发炎'): ('运动-蹄部', '发炎'),
    ('呼吸-肺', '异物性肺炎'): ('呼吸-肺', '炎'),
    ('呼吸-胸部', '-侧胸膜肺炎'): ('呼吸-胸部', '炎'),
    ('消化-瓣胃', '小叶发炎'): ('消化-瓣胃', '炎'),
    ('运动-蹄部', '全部蹄病'): ('运动-蹄部', '广泛病变'),
    ('消化-粪便', '肛挂虫'): ('消化-肛门', '肛挂虫'),
    ('呼吸-咳嗽', '咳出统虫成虫'): ('呼吸-咳嗽', '咳出线虫成虫'),
}

# 三、整原子直接丢弃（R27 残片 / R28 笼统）
ATOM_DROP = {
    ('五官-口唇', '上唇1'),
    ('全身-整体', '2'),
    ('全身-整体', '面神经麻痹'),      # 上面另有病龄拆分规则，此处兜底防重
    ('全身-整体', '6月龄-面神经麻痹'),
    ('全身-整体', '6月龄脑脊髓炎-面神经麻痹'),
    ('泌尿生殖-阴道', '脱羊全身现症-体温高40℃'),
    ('全身-整体', '局部炎'),
    ('运动-步态', '驴肉'),
}

# 反向索引：合并后的节点 → 原写法（写入 04 的 aliases 列，供检索与回溯）
ALIAS_BACK = collections.defaultdict(list)
EXTRA_ALIAS = {
    ('病程', '流产次数'): ['流1次', '只1次', '流-次'],
    ('病程', '反复流产'): ['流-停-流（1～2年）', '流-停-流（间1～2年）'],
}
# S14：别名池挂载 + 口语入口（键=(部位,性质)）
ALIAS_EXT = collections.defaultdict(set)
_gpe = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_alias_add.csv')
if os.path.exists(_gpe):
    for r in csv.DictReader(open(_gpe, encoding='utf-8-sig')):
        if r['部位'] and r['性质'] and r['别名']:
            ALIAS_EXT[(r['部位'].strip(), r['性质'].strip())].add(r['别名'].strip())
ALIAS_KOUYU = collections.defaultdict(set)
_gpk = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_kouyu.csv')
if os.path.exists(_gpk):
    for r in csv.DictReader(open(_gpk, encoding='utf-8-sig')):
        if r['口语'] and r['部位'] and r['性质']:
            ALIAS_KOUYU[(r['部位'].strip(), r['性质'].strip())].add(r['口语'].strip())

# S18：指标取值归一（尿色等，按症状侧同一流程）
MEAS_NORM = {}
_gpmn = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_measure_norm.csv')
if os.path.exists(_gpmn):
    for r in csv.DictReader(open(_gpmn, encoding='utf-8-sig')):
        if r['指标'] and r['旧取值'] and r['新取值']:
            MEAS_NORM[(r['指标'].strip(), r['旧取值'].strip())] = r['新取值'].strip()
MEAS_HIT = collections.Counter()

for (_p, _src), (_pt, _tf) in ATOM_ALIAS.items():
    if _src != _tf:
        ALIAS_BACK[(_pt, _tf)].append(_src)

def resolve_atom(part, feat, tag):
    """把一个原子解析为目标节点列表；返回 [(kind, a, b, tag)]，kind∈SYM/META/MEASURE/DROP"""
    al = ATOM_ALIAS.get((part, feat))
    if al:
        part, feat = al
        tag = feat
    if (part, feat) in ATOM_DROP:
        return [('DROP', '', '', '')]
    fx2 = ATOM_FIX2.get((part, feat))
    if fx2:
        return [fx2 + ('',)] if len(fx2) == 3 else [fx2]
    if re.fullmatch(r'\d{1,3}', feat):      # 裸数字（百分比被拆出的残片）
        return [('DROP', '', '', '')]
    # 病龄混入：X月龄-Y → 病龄 + 症状
    if '月龄' in feat and part == '全身-整体':
        m = re.match(r'^(.+?月龄)[-—]?(.+)$', feat)
        if m:
            return [('META', '病龄', m.group(1), ''), ('SYM', part, m.group(2), m.group(2))]
    # 妊娠时间 / 胎次（流产、生殖器两个部位）
    if part in ('泌尿生殖-流产', '泌尿生殖-生殖器'):
        if re.search(r'孕|娠|娩|受胎|产后|月', feat):
            return [('META', '病时', feat, '')]
        if '流-停' in feat or '流停' in feat:
            return [('META', '病程', '反复流产', '')]
        if '次' in feat:
            return [('META', '病程', '流产次数', '')]
    # 纯数值阈值 → 指标
    if part == '循环-心脏' and re.search(r'\d', feat):
        return [('MEASURE', '心率', feat, '')]
    if part == '呼吸-呼吸节律' and re.fullmatch(r'.*\d+\s*次.*', feat):
        return [('MEASURE', '呼吸次数', feat, '')]
    # R28 转背景
    if feat == '支气管炎':
        return [('META', '别名', feat, '')]
    return [('SYM', part, feat, tag)]


# ---------- 3.6 长症状 / 倒装词 逐条映射（二次审核后确定，不做拆解） ----------
# '-' 在源表有 5 种用法：倒装(震颤-眼球)、限定(黄染-轻)、因果(摔跤-失明致行)、
# 列举(红斑-小-散在)、病名(绵羊患-绵羊天花)。不能统一倒装还原，故逐条指定目标。
ATOM_FIX2 = {
    # ① 合并到已有节点（同义/更规范）
    ('运动-头颈', '偏向-侧'): ('SYM', '运动-头颈', '头颈歪斜'),
    ('运动-头颈', '偏向-旁'): ('SYM', '运动-头颈', '头颈歪斜'),
    ('运动-姿态', '头弯-侧'): ('SYM', '运动-头颈', '头颈歪斜'),
    ('运动-步态', '头弯-侧'): ('SYM', '运动-头颈', '头颈歪斜'),
    ('精神-意识状态', '惊恐-对声'): ('SYM', '精神-意识状态', '对声惊恐'),
    ('全身-整体', '虚脱-迅速'): ('SYM', '全身-整体', '虚脱'),
    ('运动-姿态', '游泳-划动'): ('SYM', '运动-姿态', '游泳状'),
    ('运动-姿态', '肢-麻痹'): ('SYM', '运动-四肢', '四肢麻痹'),
    ('运动-姿态', '关节-肿痛'): ('SYM', '运动-关节', '肿痛'),
    ('运动-姿态', '骨-下颌骨肿大'): ('SYM', '运动-骨骼', '下颌骨肿大'),
    ('运动-姿态', '卧-轻瘫'): ('SYM', '运动-卧姿', '卧地'),
    ('运动-姿态', '摔跤-失明致行'): ('SYM', '运动-姿态', '易跌倒'),
    ('皮肤-皮肤', '红斑-小-散在'): ('SYM', '皮肤-皮肤', '红斑'),
    ('五官-鼻/鼻镜', '红斑-小-散在'): ('SYM', '五官-鼻/鼻镜', '红斑'),
    ('五官-鼻/一般', '鼻镜红斑-小'): ('SYM', '五官-鼻/鼻镜', '红斑'),
    ('泌尿生殖-乳房', '硬结-丧失泌乳'): ('SYM', '泌尿生殖-乳房', '局灶硬结'),
    ('泌尿生殖-乳头', '痂垢-病羔吸乳致'): ('SYM', '泌尿生殖-乳头', '痂垢'),
    ('消化-瘤胃', '蠕动力减弱次数减少'): ('SYM', '消化-瘤胃', '蠕动减慢'),
    ('呼吸-咳嗽', '咳-卧地'): ('SYM', '呼吸-咳嗽', '咳嗽'),
    ('呼吸-咳嗽', '越困难越呈现低弱痛咳'): ('SYM', '呼吸-咳嗽', '低弱痛咳'),
    ('运动-步态', '遇沟坡等障碍跌倒'): ('SYM', '运动-步态', '遇障碍跌倒'),
    ('运动-步态', '遇沟坡跌倒'): ('SYM', '运动-步态', '遇障碍跌倒'),
    ('运动-步态', '遇沟坡遇障跌倒'): ('SYM', '运动-步态', '遇障碍跌倒'),
    ('运动-步态', '遇坡等跌倒'): ('SYM', '运动-步态', '遇障碍跌倒'),
    ('运动-姿态', '遇沟坡等障碍跌倒'): ('SYM', '运动-步态', '遇障碍跌倒'),
    # ② 改名（语义还原，不合并）
    ('精神-意识状态', '烦躁不安-因啃咬擦痒'): ('SYM', '精神-意识状态', '烦躁不安（因瘙痒）'),
    ('精神-意识状态', '烦躁不安-啃咬或擦痒'): ('SYM', '精神-意识状态', '烦躁不安（因瘙痒）'),
    ('精神-意识状态', '烦隰不安-因啃咬擦痒'): ('SYM', '精神-意识状态', '烦躁不安（因瘙痒）'),
    ('精神-意识状态', '惊恐-对声易'): ('SYM', '精神-意识状态', '对声惊恐'),
    ('五官-口唇', '红斑-小-散在'): ('SYM', '五官-口唇', '红斑'),
    ('五官-眼/结膜', '眼球震颤'): ('SYM', '五官-眼/眼球', '眼球震颤'),
    ('五官-眼/一般', '震颤-眼球'): ('SYM', '五官-眼/眼球', '眼球震颤'),
    ('运动-尾部', '弯-侧'): ('SYM', '运动-尾部', '尾弯向一侧'),
    ('运动-尾部', '尾弯向-侧'): ('SYM', '运动-尾部', '尾弯向一侧'),
    ('运动-尾部', '尾向-侧摆动'): ('SYM', '运动-尾部', '尾向一侧摆动'),
    ('泌尿生殖-阴门', '流恶露含灰白碎片'): ('SYM', '泌尿生殖-阴门', '流恶露（含灰白碎片）'),
    ('病时', '增厚经几月形成5厘米单'): ('SYM', '皮肤-皮下', '增厚'),
    ('病时', '增厚经几月形成5厘米硬结'): ('SYM', '皮肤-皮下', '增厚'),
    ('运动-尾部', '向-侧摆动'): ('SYM', '运动-尾部', '尾向一侧摆动'),
    ('五官-眼/结膜', '黄染-轻'): ('SYM', '五官-眼/结膜', '轻度黄染'),
    ('消化-腹部', '臌胀-严重'): ('SYM', '消化-腹部', '严重臌胀'),
    ('五官-眼/角膜', '小点-白'): ('SYM', '五官-眼/角膜', '白色小点'),
    ('皮肤-皮肤', '痒甚-夜'): ('SYM', '皮肤-皮肤', '夜间痒甚'),
    ('皮肤-皮肤', '脓包干缩→痂脱留瘢痕'): ('SYM', '皮肤-皮肤', '结痂脱落后留瘢痕'),
    ('运动-姿态', '圆圈运动-向病侧'): ('SYM', '运动-姿态', '圆圈运动（向病侧）'),
    ('运动-姿态', '站立失衡-蚴在小脑'): ('SYM', '运动-姿态', '站立失衡'),
    ('口腔-采食', '吃难-失明致行'): ('SYM', '口腔-采食', '采食困难'),
    ('泌尿生殖-流产', '轻-少阴道分泌物'): ('SYM', '泌尿生殖-流产', '少量阴道分泌物'),
    ('泌尿生殖-生殖器', '轻-少量阴道分泌物'): ('SYM', '泌尿生殖-生殖器', '少量阴道分泌物'),
    ('泌尿生殖-阴道', '羊分泌物-黏液性'): ('SYM', '泌尿生殖-阴道', '黏液性分泌物'),
    ('运动-关节', '肿-腕'): ('SYM', '运动-关节', '腕部肿胀'),
    ('运动-关节', '周围软组织水肿发热波动痛'): ('SYM', '运动-关节', '关节周围肿胀发热波动痛'),
    ('消化-瘤胃', '腹听诊瘤胃蠕动音强'): ('SYM', '消化-瘤胃', '瘤胃蠕动音增强'),
    ('泌尿生殖-阴门', '流恶露污红腐败恶臭'): ('SYM', '泌尿生殖-阴门', '流恶露（污红腐臭）'),
    ('泌尿生殖-阴门', '流恶露杂有灰白碎片'): ('SYM', '泌尿生殖-阴门', '流恶露（含灰白碎片）'),
    ('运动-腰背', '支配后躯运动障碍'): ('SYM', '运动-腰背', '后躯运动障碍'),
    ('精神-意识状态', '突然声响刺激痉挛'): ('SYM', '精神-意识状态', '声响刺激后痉挛'),
    ('五官-口唇', '水中蔓延到颊耳颈胸腹'): ('SYM', '五官-口唇', '水肿'),
    ('五官-口唇', '水肿蔓延到颊耳颈胸腹'): ('SYM', '五官-口唇', '水肿'),
    ('泌尿生殖-阴道', '羊分泌物-粘液性'): ('SYM', '泌尿生殖-阴道', '黏液性分泌物'),
    ('口腔-口腔气味', '水中蔓延到颊耳颈胸腹'): ('SYM', '五官-口唇', '水肿'),
    ('口腔-口腔气味', '口唇水肿蔓延到颊耳颈胸腹'): ('SYM', '五官-口唇', '水肿'),
    # ③ 转背景 / 转病理（病机、病名、剖检所见、流行）
    ('皮肤-皮肤', '绵羊患-绵羊天花'): ('META', '别名', '绵羊天花'),
    ('消化-肠道', '肠炎-溃疡性'): ('META', '别名', '溃疡性肠炎'),
    ('泌尿生殖-流产', '缓慢-症状有'): ('META', '病势', '缓慢'),
    ('泌尿生殖-流产', '突然-症状无'): ('META', '病势', '突然'),
    ('运动-蹄部', '病-多'): ('META', '流行', '患病多'),
    ('五官-口唇', '继发感染可蔓延到喉肺皱胃'): ('META', '危害预后', '继发感染蔓延至喉肺皱胃'),
    ('消化-瓣胃', '阻塞因胃力弱食聚瓣叶间变干'): ('META', '病因', '胃蠕动弱致食糜聚积瓣叶间变干'),
    ('呼吸-肺部听诊', '结节含淡黄色干酪样物'): ('META', '病理', '结节含淡黄色干酪样物'),
    ('其它-肝脏', '结节含淡绿色干酪样物'): ('META', '病理', '结节含淡绿色干酪样物'),
    ('泌尿生殖-胎儿', '娩儿畸形如脑积水等'): ('META', '病理', '胎儿畸形（如脑积水）'),
}

# 背景文本归一（病程"或选串"→ 短/中/长，避免拆概念导致权值翻倍）
BG_TEXT = {
    ('病程', '短促|急'): '短（<3天）',
    ('病程', '短促或急'): '短（<3天）',
    ('病程', '短|急|突死'): '短（<3天）',
    ('病程', '缓慢|缠绵'): '长（>14天）',
    ('病程', '缓慢|缠绵-慢性肠胃炎'): '长（>14天）',
    ('病程', '长|较急性轻微'): '长（>14天）',
    ('病程', '5～15天'): '中（5~15天）',
    ('病程', '病程6至18小时'): '短（<3天）',
}

# ---------- 4. 遍历 zlfz，建 (组, 疾病, 节点, 权值) ----------
grp = {}
for r in list(csv.reader(open(os.path.join(ROOT, 'fzname_202607021514.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) >= 3:
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]
rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]

EDGES = []          # (组, 疾病, 节点key, 权值, 类型)
DROP = collections.Counter()
UNMAP_PART = collections.Counter()
DROPW = collections.Counter()
SUSPECT = collections.defaultdict(list)
PARTMISMATCH = collections.defaultdict(list)
GAO = collections.Counter()

def judge_gao(f):
    """「羔」下的性质 → 背景类别 or 症状（R04）"""
    if '率' in f:
        return ('META', '流行')
    if '死' in f:
        return ('META', '危害预后')
    if '病重' in f or '症全' in f or '明显' in f or '重' in f:
        return ('META', '病势')
    if '败血' in f:
        return ('META', '病性')
    return ('SYM', '')
UNMAP_FEAT = collections.Counter()

# ---------- 3.7 背景重分类与多因素拆分（dict_bg_reclass.csv） ----------
# 处理：DEL=删除 / ONE=转为单一目标 / SPLIT=拆成多因素（拆分后以共现单元计分）
RECLASS = {}
_rp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_bg_reclass.csv')
if os.path.exists(_rp):
    for _r in list(csv.reader(open(_rp, encoding='utf-8-sig')))[1:]:
        if not _r or not _r[0]:
            continue
        _facs = []
        for _x in (_r[3] if len(_r) > 3 else '').split(' && '):
            _q = _x.split('@')
            if len(_q) == 3 and _q[0] in ('SYM', 'META', 'MEASURE') and _q[1] and _q[2]:
                _facs.append((_q[0], _q[1], _q[2]))
            elif _x:
                print('WARN 配置因子格式异常，已跳过：%r' % _x)
        _cat = (_r[0] or '').replace('背景-', '').replace('背景', '').strip()
        RECLASS[(_cat, _r[1])] = (_r[2], _facs, _r[4] if len(_r) > 4 else '')

# 病特征/病损行 → (组, 疾病, 文本)，用于 03 与 07 的跨类别去重（同组同病同文只留组合）
BGP = set()
for _r in rows:
    if _r[2].strip() not in ('病特征', '病损') or not _r[3].strip():
        continue
    _L = grp.get(_r[-1], [])
    _t = canon(_r[3]).rstrip('。.;；,，、')
    for _k in range(min(len(_L), 20)):
        _j = 4 + _k
        if _j < len(_r) - 1 and _r[_j].strip().isdigit():
            BGP.add((_r[-1], _L[_k], _t))

COOC = []                       # 共现明细（每 (共现,组,疾病) 每因素一行，最后统一编号）
COOC_ID = {}                    # (原文, 因素元组) -> 共现ID
ALIAS_ADD = collections.defaultdict(list)   # 重分类后的别名回填
RECLASS_STAT = collections.Counter()
_SEEN = set()

for r in rows:
    rawp, rawf = r[2].strip(), r[3].strip()
    L = grp.get(r[-1], [])
    ws = [(k, r[4 + k].strip()) for k in range(min(len(L), 20)) if 4 + k < len(r) - 1 and r[4 + k].strip().isdigit()]
    if not ws:
        continue
    _wv = sum(int(v) for _, v in ws)
    # 「或」逻辑判定：只有显式或符（∨ v V ∧ ^ ／ / 或）才算择一；
    # 顿号/逗号/加号/直接粘连 一律视为「且」（同时具备）
    _s0 = re.sub(r'(?<=\d)\s*[~〜\-－]\s*(?=\d)', '～', rawf)
    _has_or = bool(re.search(r'[∨vV∧^／/或]', _s0))
    # 病名混入的逐条判定
    key = (canon(rawp), rawf, L[0] if L else '', r[-1], '')
    pd = PMAP.get(canon(rawp))
    if pd and pd['type'] == 'DISEASE':
        acted = False
        for (rp, rf, dis, gname, w), (act, org, feat) in BAD.items():
            if rp == canon(rawp) and rf == rawf and gname == r[-1]:
                for k, wv in ws:
                    if L[k] == dis and wv == w:
                        if act == '删除':
                            DROP['病名混入·删除'] += 1; DROPW['病名混入·删除'] += int(wv)
                        elif act == '转背景':
                            EDGES.append((r[-1], L[k], ('META', org, canon(feat)), int(wv), '背景'))
                        elif act == '转病理':
                            EDGES.append((r[-1], L[k], ('PATH', '病理所见', canon(feat)), int(wv), '病理'))
                        else:  # 转症状（原子必须拆开，否则 '泌乳少|乳汁混血|混脓' 会变成一个节点）
                            pd2 = PMAP.get(canon(org), dict(std=org, sys=org.split('-')[0],
                                                            organ=org.split('-')[-1], sub='', type='PART'))
                            a2 = [a for a in canon(feat).split('|') if a]
                            n2 = max(len(a2), 1)
                            for atom2 in a2:
                                f2, tag = final_feat(atom2, pd2)
                                for kind2, b1, b2, tg2 in resolve_atom(pd2['std'], f2, tag):
                                    if kind2 == 'DROP':
                                        DROP['原子修正·丢弃'] += 1
                                    elif kind2 == 'META':
                                        EDGES.append((r[-1], L[k], ('META', b1, b2),
                                                      round(int(wv) / n2, 1), '背景'))
                                    elif kind2 == 'MEASURE':
                                        EDGES.append((r[-1], L[k], ('MEASURE', b1, b2),
                                                      round(int(wv) / n2, 1), '指标'))
                                    else:
                                        EDGES.append((r[-1], L[k], ('SYM', b1, b2, tg2),
                                                      round(int(wv) / n2, 1), '症状'))
                acted = True
        if acted:
            continue

    if not pd:
        UNMAP_PART[rawp] += 1
        pd = dict(std=canon(rawp), sys='其它', organ=canon(rawp), sub='', type='PART')
    t = pd['type']

    # 非症状类分流
    if t == 'NOISE' or not rawf:
        DROP['噪声/空'] += 1; DROPW['噪声/空'] += _wv
        continue
    # 背景/指标/病理：必须挂到疾病上，且保留原权值（否则丢掉"病因15分"这类证据）
    if t == 'BACKGROUND':
        raw_cat = pd['organ'].replace('背景-', '').replace('背景', '') or '待定'
        cat = BG12.get(raw_cat, raw_cat)
        if cat == '特征组合':
            DROP['组合（走07）'] += len(ws); DROPW['组合（走07）'] += _wv    # R26：病特征/病损 只走 07，不在 03 建边
            continue
        _content = BG_TEXT.get((cat, canon(rawf)), canon(rawf))
        # ① 跨类别去重：该 (组,疾病,文本) 已作为特征组合进 07，则 03 不再计一条
        _cmp = _content.rstrip('。.;；,，、')
        _uniq = [k for k, _ in ws if (r[-1], L[k], _cmp) not in BGP]
        if len(_uniq) < len(ws):
            DROP['与07组合重复'] += len(ws) - len(_uniq)
            DROPW['与07组合重复'] += sum(int(v) for k, v in ws if k not in _uniq)
            ws = [(k, v) for k, v in ws if k in _uniq]
            if not ws:
                continue
        for k, wv in ws:
            EDGES.append((r[-1], L[k], ('META', cat, _content), int(wv), '背景'))
        continue
    if t == 'MEASURE':
        for k, wv in ws:
            EDGES.append((r[-1], L[k], ('MEASURE', pd['organ'], canon(rawf)), int(wv), '指标'))
        continue
    if t == 'PATHO':
        scorable = any(x in pd['organ'] + rawf for x in PATH_SCORE)
        for k, wv in ws:
            EDGES.append((r[-1], L[k], ('PATH', pd['organ'], canon(rawf)), int(wv),
                          '病理·参与' if scorable else '病理·不参与'))
        continue
    if t == 'STATE':
        pd = dict(std=STATE_STD, sys='全身', organ='整体', sub='', type='PART')
    if t == 'VAGUE':
        cp = canon(rawp)
        # R04 用户意见：消化指的是消化系统 → 保留为系统级部位，不丢
        if cp in ('消-消化', '消化', '消化道', '消一消化', '消—消化', '羔-消化'):
            pd = dict(std='消化-消化系统', sys='消化', organ='消化系统', sub='', type='PART')
            t = 'PART'
        elif cp == '羔':
            # R04：「羔」需分清是否指后代症状。实测 23 行性质全是羔羊群体的病情描述
            # → 一律标病龄=羔羊，性质按内容分流到背景或全身症状
            ag = [a for a in canon(rawf).split('|') if a]
            ng = max(len(ag), 1)
            for k, wv in ws:
                for atomg in ag:
                    g_act, g_cat = judge_gao(atomg)
                    if g_act == 'META':
                        EDGES.append((r[-1], L[k], ('META', g_cat, atomg),
                                      round(int(wv) / ng, 1), '背景'))
                        continue
                    # 与主路径同样走原子级修正（病龄拆分 / 同义合并）
                    for kind, a1, a2, tg in resolve_atom('全身-整体', atomg, '羔羊'):
                        if kind == 'DROP':
                            DROP['原子修正·丢弃'] += 1; DROPW['原子修正·丢弃'] += round(int(ws[0][1]) / n_atom, 1)
                        elif kind == 'META':
                            EDGES.append((r[-1], L[k], ('META', a1, a2),
                                          round(int(wv) / ng, 1), '背景'))
                        elif kind == 'MEASURE':
                            EDGES.append((r[-1], L[k], ('MEASURE', a1, a2),
                                          round(int(wv) / ng, 1), '指标'))
                        else:
                            EDGES.append((r[-1], L[k], ('SYM', a1, a2, tg),
                                          round(int(wv) / ng, 1), '症状'))
            # 同源并列：羔群描述拆成多因素同样登记共现
            _gf = []
            for atomg in ag:
                g_act, g_cat = judge_gao(atomg)
                if g_act == 'META':
                    k3 = ('META', g_cat, atomg)
                    if k3 not in _gf:
                        _gf.append(k3)
                    continue
                for kind, a1, a2, tg in resolve_atom('全身-整体', atomg, '羔羊'):
                    if kind in ('META', 'MEASURE'):
                        k3 = (kind, a1, a2)
                    elif kind == 'SYM':
                        k3 = ('SYM', a1, a2)
                    else:
                        continue
                    if k3 not in _gf:
                        _gf.append(k3)
            if len(_gf) >= 2:
                _lg2 = '或' if _has_or else '且'
                for k, wv in ws:
                    COOC.append(dict(cid='', g=r[-1], dis=L[k], w=int(wv), raw=rawf,
                                     why='羔群描述拆多因素（%s）' % ('择一' if _has_or else '共现'),
                                     facs=_gf, logic=_lg2))
            GAO['羔'] += len(ws)
            continue
        else:
            DROP['笼统系统词'] += 1; DROPW['笼统系统词'] += _wv
            continue
    if t in ('OPER', 'DISEASE', 'UNKNOWN'):
        DROP['操作/病名/待人工'] += 1; DROPW['操作/病名/待人工'] += _wv
        continue

    # 体温专用：整串判定档位（避免 41℃/43℃升高/发热 拆成三个原子重复计分）
    if pd['std'] == '全身-体温':
        ftxt = canon(rawf)
        tcat = ''
        # 判定顺序：热型 → 战栗 → 正常/降低 → 微热 → 发热
        # 先判"不高/正常"再判"41℃"，否则「38.5℃|40℃-正常|不高」会被误判为发热
        for name, kws in (('稽留热', ['稽留']), ('弛张热', ['弛张', '驰张']),
                          ('间歇热', ['间歇']), ('战栗', ['战栗', '寒战']),
                          ('体温正常', ['不高', '正常', '未见升高']),
                          ('体温降低', ['降低', '略低', '低下', '低于正常']),
                          ('微热', ['微热', '微升', '略高']),
                          ('发热', ['发热', '升高', '高热', '41℃', '42℃', '43℃'])):
            if any(k in ftxt for k in kws):
                tcat = name
                break
        if tcat:
            for k, wv in ws:
                EDGES.append((r[-1], L[k], ('SYM', '全身-体温', tcat, tcat), int(wv), '症状'))
        else:
            for k, wv in ws:
                EDGES.append((r[-1], L[k], ('MEASURE', '体温', ftxt), int(wv), '指标'))
        continue

    # R29：部位归并（同部位两种写法）
    if pd['std'] in PART_MERGE:
        _ns = PART_MERGE[pd['std']]
        pd = dict(std=_ns, sys=_ns.split('-')[0], organ=_ns.split('-')[-1].split('/')[0],
                  sub=(_ns.split('/')[-1] if '/' in _ns else ''), type='PART')

    # 性质拆原子：先解析每个原子的目标，再按「去重后的目标」落边
    # 权值口径（R27-2 求和）：每个原子分得 w/n_atom；同一目标被 c 个原子命中时给 c*w/n_atom，
    # 等价于"还原原句"，不会因合并同义原子而丢分。
    atoms = [a for a in canon(rawf).split('|') if a]
    n_atom = max(len(atoms), 1)
    RES = collections.Counter()
    for atom in atoms:
        std = FMAP.get((atom, pd['std']))
        if not std:
            std = FALLBACK.get(atom)
            if not std:
                UNMAP_FEAT[atom] += 1
                std = atom
        std = fix_std(std, pd)
        pdx = pd
        fname, tag = final_feat(std, pd)
        if fname in NATURALIZE:
            if fname.startswith(('PH', 'ph')):
                if '瘤胃' in pdx['std']:
                    fname = '瘤胃pH值降低'
            else:
                fname = NATURALIZE[fname]
        # R19 改判：先按 (部位, 性质) 查表，命中则换部位/性质
        if (pd['std'], fname) in R19_FIX:
            np_, nf = R19_FIX[(pd['std'], fname)]
            pdx = dict(std=np_, sys=np_.split('-')[0],
                       organ=np_.split('-')[-1].split('/')[0],
                       sub=(np_.split('/')[-1] if '/' in np_ else ''), type='PART')
            fname, tag = nf, nf
        elif fname in R19_DROP:
            DROP['R19 病名原子'] += 1; DROPW['R19 病名原子'] += _wv
            continue
        cls19, why19 = judge_part19(pd['std'], fname)
        if cls19:
            PARTMISMATCH[(pdx['std'], fname, cls19)].append((r[-1], L[0] if L else '', why19))
        # R27/R28：原子级修正（同义合并 / 转背景 / 转指标 / 丢弃 / 病龄拆分）
        for kind, a1, a2, tg in resolve_atom(pdx['std'], fname, tag):
            if kind == 'DROP':
                DROP['原子修正·丢弃'] += 1; DROPW['原子修正·丢弃'] += round(int(ws[0][1]) / n_atom, 1)
                continue
            if kind == 'META':
                RES[('META', a1, a2, '')] += 1
            elif kind == 'MEASURE':
                RES[('MEASURE', a1, a2, '')] += 1
            else:
                cls, why = is_non_symptom(a2)
                if cls:
                    DROP[cls] += 1
                    _c = cls.split('·')[-1]
                    if _c in ('数值/时间',):
                        _c = '流行' if ('%' in a2 or '率' in a2) else '病时'
                    RES[('META', _c, a2, '')] += 1
                    continue
                _sys = a1.split('-')[0] if '-' in a1 else a1
                _fd = feat_dim(a2)
                if _sys in ALLOW and _fd != '其它' and _fd not in ALLOW[_sys]:
                    SUSPECT[(a1, a2, _fd)].append((r[-1], L[0] if L else ''))
                RES[('SYM', a1, a2, tg)] += 1

    for (kind, a1, a2, tg), c in RES.items():
        share = round(int(ws[0][1]) * c / n_atom, 1) if len(ws) == 1 else None
        for k, wv in ws:
            # 或（择一）：每个因素给整权，命中其一即得分，多个命中由 09 封顶取最高
            # 且（同时具备）：按因素数均分，全部命中才还原整权
            sh = float(int(wv)) if _has_or else round(int(wv) * c / n_atom, 1)
            if kind == 'META':
                EDGES.append((r[-1], L[k], ('META', a1, a2), sh, '背景'))
            elif kind == 'MEASURE':
                EDGES.append((r[-1], L[k], ('MEASURE', a1, a2), sh, '指标'))
            else:
                EDGES.append((r[-1], L[k], ('SYM', a1, a2, tg), sh, '症状'))

    # 同源并列：该行被拆成 ≥2 个因素 → 记录共现关系（或）
    _facs3 = []
    for (kind_, a1_, a2_, tg_) in RES:
        k3 = (kind_, a1_, a2_)
        if k3 not in _facs3:
            _facs3.append(k3)
    if len(_facs3) >= 2:
        _lg = '或' if _has_or else '且'
        _why = ('同源择一（一行多因素，命中其一即计）' if _has_or
                else '同源共现（一行多因素，需同时具备）')
        for k, wv in ws:
            COOC.append(dict(cid='', g=r[-1], dis=L[k], w=int(wv), raw=rawf,
                             why=_why, facs=_facs3, logic=_lg))

# ---------- 4.4 元数据入图（R26） ----------
def rd_kb(name):
    p = os.path.join(OUT, name)
    for e in ('utf-8-sig', 'gbk'):
        try:
            return list(csv.reader(open(p, encoding=e)))
        except Exception:
            continue
    return []

dis2grp = collections.defaultdict(set)
for g_, lst in grp.items():
    for d_ in lst:
        dis2grp[d_].add(g_)

META_ADD = 0
draft = rd_kb('元数据_规范草案.csv')
if draft:
    h = draft[0]
    for r in draft[1:]:
        if len(r) < len(h):
            continue
        dis, c1, c2, scorable = r[0], r[1], r[2], r[3]
        content, norm = r[4], r[5]
        w, sugw = r[6], r[7]
        if dis not in dis2grp:                 # 脏病名/无对应
            continue
        if not scorable.startswith('是'):       # 不进打分的（确诊/病理/别名/特征组合）
            continue
        cat = BG12.get(c1, c1)
        if cat in ('特征组合', '确诊', '病理', '别名'):
            continue
        try:
            wt = int(float(sugw or w or 0))
        except Exception:
            wt = 0
        if wt <= 0:
            continue
        body = norm or content
        if not body:
            continue
        for g_ in dis2grp[dis]:
            EDGES.append((g_, dis, ('META', cat, canon(body)), wt, '背景'))
            META_ADD += 1

supp = rd_kb('元数据_补充_缺病.csv')
if supp:
    h = supp[0]
    for r in supp[1:]:
        if len(r) < len(h):
            continue
        dis, c1, c2 = r[0], r[1], r[2]
        content, sugw, fixedw = r[3], r[4], r[5]
        if dis not in dis2grp:
            continue
        cat = BG12.get(c1, c1)
        if cat in ('特征组合', '确诊', '病理', '别名'):
            continue
        try:
            wt = int(float(fixedw or sugw or 0))
        except Exception:
            wt = 0
        if wt <= 0 or not content:
            continue
        for g_ in dis2grp[dis]:
            EDGES.append((g_, dis, ('META', cat, canon(content)), wt, '背景'))
            META_ADD += 1

# ---------- 4.44 背景重分类与多因素拆分（全量后处理，覆盖 zlfz 与元数据两个来源） ----------
NEWRC = []
for _g, _d, _k, _w, _e in EDGES:
    if _k[0] != 'META':
        NEWRC.append((_g, _d, _k, _w, _e))
        continue
    _cat = (_k[1] or '').replace('背景-', '').replace('背景', '').strip() or '待定'
    _cat = BG12.get(_cat, _cat)
    _content = _k[2]
    # 与 07 组合同组同病的文本，一律不在 03 计分（含元数据来源）
    if (_g, _d, (_content or '').rstrip('。.;；,，、')) in BGP:
        DROP['与07组合重复'] += 1
        DROPW['与07组合重复'] += float(_w)
        continue
    rc = RECLASS.get((_cat, _content))
    if not rc:
        NEWRC.append((_g, _d, _k, _w, _e))
        continue
    act, facs, why = rc
    if act == 'DEL':
        RECLASS_STAT['删除'] += 1
        DROP['背景重分类·删除'] += 1
        DROPW['背景重分类·删除'] += float(_w)
        continue
    if act == 'ONE' and facs:
        kind, part, cont = facs[0]
        kk = (kind, canon(part), canon(cont), canon(cont)) if kind == 'SYM' \
            else (kind, canon(part), canon(cont))
        NEWRC.append((_g, _d, kk, _w, {'SYM': '症状', 'MEASURE': '指标'}.get(kind, '背景')))
        if kind == 'SYM':
            ALIAS_ADD[(canon(part), canon(cont))].append(_content)
        RECLASS_STAT['转类'] += 1
        continue
    if act == 'SPLIT' and len(facs) >= 2:
        cid = COOC_ID.setdefault((_content, tuple(facs)), 'K%04d' % (len(COOC_ID) + 1))
        _sw = round(float(_w) / len(facs), 2)
        for kind, part, cont in facs:
            kk = (kind, canon(part), canon(cont), canon(cont)) if kind == 'SYM' \
                else (kind, canon(part), canon(cont))
            NEWRC.append((_g, _d, kk, _sw, {'SYM': '症状', 'MEASURE': '指标'}.get(kind, '背景')))
        COOC.append(dict(cid=cid, g=_g, dis=_d, w=int(_w), raw=_content, why=why,
                         facs=[(k2, p2, canon(c2)) for k2, p2, c2 in facs], logic='且'))
        RECLASS_STAT['拆分共现'] += 1
        continue
    NEWRC.append((_g, _d, _k, _w, _e))
EDGES = NEWRC

# ---------- 4.45 疾病名合并（R17/R26） ----------
NEW_E = []
for g_, dis, key, w, et in EDGES:
    if dis in DIS_RENAME:
        dis = DIS_RENAME[dis]
    if dis in DIS_MERGE:
        nd_ = DIS_MERGE[dis]
        if nd_ is None:
            DROP['疾病名剔除'] += 1; DROPW['疾病名剔除'] += int(w)
            continue
        dis = nd_
    NEW_E.append((g_, dis, key, w, et))
EDGES = NEW_E

# ---------- 4.47 背景文本二次归一（按内容，不依赖类别归属） ----------
META_TEXT = {
    '短促或急': '短（<3天）', '短|急|突死': '短（<3天）', '短促|急': '短（<3天）',
    '病程6至18小时': '短（<3天）', '6～18小时': '短（<3天）',
    '长|较急性轻微': '长（>14天）', '缓慢|缠绵': '长（>14天）',
    '缓慢|缠绵-慢性肠胃炎': '长（>14天）', '5～15天': '中（5~15天）',
}
NEWT = []
for _g, _d, _k, _w, _e in EDGES:
    if _k[0] == 'META' and _k[2] in META_TEXT:
        _k = ('META', _k[1], META_TEXT[_k[2]])
    NEWT.append((_g, _d, _k, _w, _e))
EDGES = NEWT

# ---------- 4.48 非标权值降档（D10：515 疑为 5 与 15 误连；55/50 归特征性档 35） ----------
_nfix = 0
NEWW = []
for _g, _d, _k, _w, _e in EDGES:
    if isinstance(_w, (int, float)) and _w > 40:
        _w = 15 if _w >= 100 else 35
        _nfix += 1
    NEWW.append((_g, _d, _k, _w, _e))
EDGES = NEWW

# ---------- 4.5 边聚合：同一 (组, 疾病, 节点) 只保留一条，取最大权值 ----------
AGG = {}
for g, dis, key, w, etype in EDGES:
    kk = (g, dis, key[0], key[1], key[2])      # 去重键：忽略 tag
    if kk in AGG:
        w0, et0, key0 = AGG[kk]
        AGG[kk] = (max(w0, w), et0, key0)      # 同一 (组,疾病,节点) 取最大权值
    else:
        AGG[kk] = (w, etype, key)
EDGES = [(kk[0], kk[1], v[2], v[0], v[1]) for kk, v in AGG.items()]

# ---------- 4.55 受保护词对（S9-5 用户口径） ----------
# 「黏X」与「X」是两种不同性状，不得因近义/包含规则合并：
#   脓性 ≠ 黏脓性；脓血痂 ≠ 黏脓血痂
PROTECT_PAIRS = [{'脓性', '黏脓性'}, {'脓血痂', '黏脓血痂'}]


def is_protected(a, b):
    return a != b and any(a in p and b in p for p in PROTECT_PAIRS)

# ---------- 4.6 同部位内近义合并（错字归一 + 二元组相似） ----------
CHAR_FIX = {'希': '稀', '粘': '黏', '合泡沫': '含泡沫', '合粘': '含黏', '合黏': '含黏',
            '隹': '佳', '傎': '值', '燥': '躁', '溶': '融', '帐': '胀', '嗩': '嗽',
            '咳嗷': '咳嗽', '眼脸': '眼睑', '干躁': '干燥', '暖气': '嗳气'}

def char_fix(x):
    for a, b in CHAR_FIX.items():
        x = x.replace(a, b)
    return x

def bigrams(x):
    y = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', x)
    return set(y[i:i + 2] for i in range(len(y) - 1)) or {y}

# 先做字符归一
NEW = []
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM':
        key = ('SYM', key[1], char_fix(key[2]), key[3])
    NEW.append((g, dis, key, w, et))
EDGES = NEW

# 再按部位聚类合并
bypart = collections.defaultdict(collections.Counter)
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM':
        bypart[key[1]][key[2]] += 1
REPMAP = {}
MERGE_LOG = []
for part, cnts in bypart.items():
    reps = []
    for name, n in cnts.most_common():
        A = bigrams(name)
        hit = None
        for rn, rA in reps:
            j = len(A & rA) / len(A | rA) if A | rA else 0
            if j >= 0.60 or (len(name) >= 3 and (name in rn or rn in name)):
                hit = (rn, j)
                break
        if hit:
            if is_protected(name, hit[0]):
                MERGE_LOG.append([part, name, n, hit[0], '%.2f' % hit[1], '受保护词对·不合并'])
                reps.append((name, A))
                continue
            REPMAP[(part, name)] = hit[0]
            MERGE_LOG.append([part, name, n, hit[0], '%.2f' % hit[1], '同部位近义合并'])
        else:
            reps.append((name, A))

NEW = []
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM':
        rep = REPMAP.get((key[1], key[2]))
        if rep:
            key = ('SYM', key[1], rep, key[3])
    NEW.append((g, dis, key, w, et))
EDGES = NEW

# 合并后再次按 (组,疾病,节点) 去重（忽略 tag）
AGG2 = {}
for g, dis, key, w, et in EDGES:
    kk = (g, dis, key[0], key[1], key[2])
    if kk in AGG2:
        w0, et0, key0 = AGG2[kk]
        AGG2[kk] = (max(w0, w), et0, key0)
    else:
        AGG2[kk] = (w, et, key)
EDGES = [(kk[0], kk[1], v[2], v[0], v[1]) for kk, v in AGG2.items()]

# ---------- 4.65 症状词表归一（S9：残词/错位/同义，人工词表） ----------
# 痛点：分词残尾（疡/障/晃/抽…）、部位枚举残片（口唇｜股/尾/腹）、同义多写法
#       （溃烂/烂斑/溃疡、混血/带血、弛缓/驰缓）会把同一体征拆成多个低 df 节点，
#       既破坏检索对齐，也让同一句话命中多个节点而重复计分。
def meta_norm(x):
    """背景自由文本归一：去前导符号、竖线改顿号、去句末句号"""
    t = (x or '').strip()
    # 源表把“一”打成“-”（如“-次采食过量”“-侧胸膜肺炎”），按“一”还原
    t = re.sub(r'^[-—–](?=[次侧般直起旦些部过向定])', '一', t)
    t = re.sub(r'^[-—–·、,，;；|/\s]+', '', t)
    t = re.sub(r'[|｜]', '、', t)
    t = re.sub(r'[。\s]+$', '', t)
    return t


SYMNORM = {}
NORM_DEL = []
_gp2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_sym_norm.csv')
for r in csv.DictReader(open(_gp2, encoding='utf-8-sig')):
    _old = (r['部位'].strip(), r['性质'].strip())
    _act = r['动作'].strip()
    if not _old[0] or not _old[1]:
        continue
    if _act == '删除':
        SYMNORM[_old] = None
        NORM_DEL.append(_old)
    else:
        _np, _nf = r['新部位'].strip(), r['新性质'].strip()
        if _np == _old[0] and is_protected(_old[1], _nf):
            print('WARN 词表试图合并受保护词对，已跳过：%s｜%s → %s' % (_old[0], _old[1], _nf))
            continue
        SYMNORM[_old] = (_np, _nf, _act)

NORM_HIT = collections.Counter()


def norm_sym(part, feat):
    """症状 (部位,性质) → 归一名；支持链式映射（A→B→C），返回 (part,feat) 或 None"""
    cur = (part, feat)
    for _ in range(4):
        t = SYMNORM.get(cur)
        if t is None:
            if cur in SYMNORM:          # 显式删除
                NORM_HIT['删除'] += 1
                return None
            break
        NORM_HIT[t[2]] += 1
        cur = (t[0], t[1])
    return cur


NEW = []
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM':
        _n = norm_sym(key[1], key[2])
        if _n is None:
            continue
        key = ('SYM', _n[0], _n[1], _n[1])
    NEW.append((g, dis, key, w, et))
EDGES = NEW

# 共现因素同步归一（否则 09 会解析回已删除的旧节点）
for c in COOC:
    _nf = []
    for k2, p2, c2 in c['facs']:
        if k2 == 'SYM':
            _n = norm_sym(p2, c2)
            if _n is None:
                continue
            k2, p2, c2 = 'SYM', _n[0], _n[1]
        _nf.append((k2, p2, c2))
    c['facs'] = _nf

_k=[ (k, repr(k[1]), repr(k[2])) for g,dis,k,w,et in EDGES if k[0]=='SYM' and '丘疹' in str(k[2]) and '乳房' in str(k[1])][:2]
# ---------- 4.66 长症状拆分（S9：并列体征 → 多因素 + 且关系） ----------
SYMSPLIT = {}
_gp3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_sym_split.csv')
if os.path.exists(_gp3):
    for r in csv.DictReader(open(_gp3, encoding='utf-8-sig')):
        _facs = []
        for x in r['因素'].split('&&'):
            x = x.strip()
            if not x:
                continue
            _k, _p, _c = x.split('@')
            _facs.append((_k, _p, _c))
        SYMSPLIT[(r['部位'].strip(), r['性质'].strip())] = (r['逻辑'].strip(), _facs)

SPLIT_LOG = []
SYMSPLIT_DONE = set()
NEW = []
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM' and (key[1], key[2]) in SYMSPLIT:
        lg, facs = SYMSPLIT[(key[1], key[2])]
        SYMSPLIT_DONE.add((key[1], key[2]))
        SPLIT_LOG.append([key[1], key[2], lg, len(facs), g, dis, w])
        _sw = round(float(w) / len(facs), 2) if lg == '且' else float(w)
        for k2, p2, c2 in facs:
            _kk = (k2, p2, c2, c2) if k2 == 'SYM' else (k2, p2, c2)
            NEW.append((g, dis, _kk, _sw, {'SYM': '症状', 'META': '背景', 'MEASURE': '指标'}.get(k2, '症状')))
        COOC.append(dict(cid='', g=g, dis=dis, w=int(w), raw='%s｜%s' % (key[1], key[2]),
                         why='长症状拆分（并列体征）', facs=facs, logic=lg))
        continue
    NEW.append((g, dis, key, w, et))
EDGES = NEW

# ---------- 4.7 关系因素补边（09 与 03 必须一致） ----------
# 拆出来的因素若在该 (组,疾病) 下没有独立边，打分时无法命中，故按关系权值补边。
ENODEKEYS = {(k[0], k[1], k[2]) for g, dis, k, w, et in EDGES}


def final_key(kind, part, cont):
    """因素键 → 最终节点键（与 resolve_factor 同一归一链）"""
    cont = canon(cont)
    if kind == 'SYM':
        _n = norm_sym(part, cont)
        if _n is None:
            return None
        part, cont = _n
        if ('SYM', part, cont) in ENODEKEYS:   # 已存在的标准节点，不再套别名（与 resolve 一致）
            return ('SYM', part, cont)
        cont = char_fix(cont)
        _al = ATOM_ALIAS.get((part, cont))
        if _al:
            part, cont = _al
        _fx = ATOM_FIX2.get((part, cont))
        if _fx and _fx[0] == 'SYM':
            part, cont = _fx[1], _fx[2]
        cont = REPMAP.get((part, cont), cont)
        _n2 = norm_sym(part, cont)
        if _n2 is None:
            return None
        return ('SYM', _n2[0], _n2[1])
    if kind == 'META':
        cat = (part or '').replace('背景-', '').replace('背景', '').strip() or '待定'
        return ('META', BG12.get(cat, cat), meta_norm(cont))
    return (kind, part, cont)


AGG3 = {}
for g, dis, key, w, et in EDGES:
    kk = (g, dis, key[0], key[1], key[2])
    if kk in AGG3:
        w0, et0, key0 = AGG3[kk]
        AGG3[kk] = (max(w0, w), et0, key0)
    else:
        AGG3[kk] = (w, et, key)
EDGES = [(kk[0], kk[1], v[2], v[0], v[1]) for kk, v in AGG3.items()]

_ESET = {(g, dis or '', k[0], k[1], k[2]) for g, dis, k, w, et in EDGES}
ADDED = 0
for c in COOC:
    if len(c['facs']) < 2:
        continue
    _dis = DIS_RENAME.get(c['dis'], c['dis'])
    if _dis in DIS_MERGE:
        _dis = DIS_MERGE[_dis]
    if _dis is None or _dis in ('待定病（13-1group-4）', '腹泻型'):
        continue
    _w = round(float(c['w']) / len(c['facs']), 2) if c['logic'] == '且' else float(c['w'])
    for k2, p2, c2 in c['facs']:
        kk = final_key(k2, p2, c2)
        if kk is None:
            continue
        _k5 = (_dis, kk[0], kk[1], kk[2])
        if (c['g'],) + _k5 in _ESET:
            continue
        _key = (kk[0], kk[1], kk[2], kk[2]) if kk[0] == 'SYM' else kk
        EDGES.append((c['g'], _dis, _key, _w,
                      {'SYM': '症状', 'META': '背景', 'MEASURE': '指标'}.get(kk[0], '症状')))
        _ESET.add((c['g'],) + _k5)
        ADDED += 1

# 补边后统一聚合，保证 (组,疾病,节点) 唯一
AGG4 = {}
for g, dis, key, w, et in EDGES:
    kk = (g, dis, key[0], key[1], key[2])
    if kk in AGG4:
        w0, et0, key0 = AGG4[kk]
        AGG4[kk] = (max(w0, w), et0, key0)
    else:
        AGG4[kk] = (w, et, key)
EDGES = [(kk[0], kk[1], v[2], v[0], v[1]) for kk, v in AGG4.items()]

# ---------- 4.9 人工补边（S9-8：经确认新增的体征/诱因，逐条注明依据） ----------
_gpa = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_sym_add.csv')
ADDED_MANUAL = 0
if os.path.exists(_gpa):
    for r in csv.DictReader(open(_gpa, encoding='utf-8-sig')):
        _p, _f = r['部位'].strip(), r['性质'].strip()
        _g, _d = r['组'].strip(), r['疾病'].strip()
        _w = float(r['权值'])
        if not (_p and _f and _g and _d):
            continue
        if r['类型'].strip() == '背景':
            _cat = _p.replace('背景-', '').replace('背景', '').strip() or '待定'
            EDGES.append((_g, _d, ('META', BG12.get(_cat, _cat), _f), _w, '背景'))
        else:
            EDGES.append((_g, _d, ('SYM', _p, _f, _f), _w, '症状'))
        ADDED_MANUAL += 1
print('人工补边 %d 条' % ADDED_MANUAL)

# ---------- 4.85 终检归一（保险：任何后续补边/拆分产生的旧写法在此再归一次） ----------
NEW = []
_RESPLIT = 0
for g, dis, key, w, et in EDGES:
    if key[0] == 'SYM':
        _n = norm_sym(key[1], key[2])
        if _n is None:
            continue
        key = ('SYM', _n[0], _n[1], _n[1])
        # 4.66 之后由补边/关系再次引入的合写体征，在此再拆一次
        if (key[1], key[2]) in SYMSPLIT:
            lg, facs = SYMSPLIT[(key[1], key[2])]
            _sw = round(float(w) / len(facs), 2) if lg == '且' else float(w)
            for k2, p2, c2 in facs:
                _kk = (k2, p2, c2, c2) if k2 == 'SYM' else (k2, p2, c2)
                NEW.append((g, dis, _kk, _sw,
                            {'SYM': '症状', 'META': '背景', 'MEASURE': '指标'}.get(k2, '症状')))
            _RESPLIT += 1
            continue
    elif key[0] == 'META':
        key = ('META', key[1], meta_norm(key[2]))
    elif key[0] == 'MEASURE':
        _nv = MEAS_NORM.get((key[1], key[2]))
        if _nv:
            MEAS_HIT['%s｜%s→%s' % (key[1], key[2], _nv)] += 1
            key = ('MEASURE', key[1], _nv)
    NEW.append((g, dis, key, w, et))
EDGES = NEW
if _RESPLIT:
    print('4.85 补充拆分合写体征 %d 条' % _RESPLIT)
AGG5 = {}
for g, dis, key, w, et in EDGES:
    kk = (g, dis, key[0], key[1], key[2])
    if kk in AGG5:
        w0, et0, key0 = AGG5[kk]
        AGG5[kk] = (max(w0, w), et0, key0)
    else:
        AGG5[kk] = (w, et, key)
EDGES = [(kk[0], kk[1], v[2], v[0], v[1]) for kk, v in AGG5.items()]

# ---------- 5. 节点定型 ----------
NODE = {}
for g, dis, key, w, etype in EDGES:
    if key[0] == 'SYM':
        _, sp, fname, tag = key
        nk = ('SYM', sp, fname)
        d = NODE.setdefault(nk, dict(type='症状', part=sp, feat=fname, tag=tag,
                                     diseases=set(), w=[]))
    elif key[0] == 'META':
        _, cat, content = key
        cat = (cat or '').replace('背景-', '').replace('背景', '').strip() or '待定'
        cat = BG12.get(cat, cat)
        d_part_override = True
        nk = ('META', cat, content)
        d = NODE.setdefault(nk, dict(type='背景', part='背景-'+cat, feat=content, tag=cat,
                                     diseases=set(), w=[]))
    elif key[0] == 'MEASURE':
        _, organ, val = key
        nk = ('MEASURE', organ, val)
        d = NODE.setdefault(nk, dict(type='指标', part=organ, feat=val, tag='',
                                     diseases=set(), w=[]))
    else:
        _, organ, val = key
        nk = ('PATH', organ, val)
        d = NODE.setdefault(nk, dict(type='病理', part='病理-'+organ, feat=val, tag='',
                                     diseases=set(), w=[]))
    if dis:
        d['diseases'].add(dis)
    d['w'].append(w)

# ---------- 5.5 上位概念层（S8 通用性质） ----------
# 结构：具体节点 --is_a--> 上位概念节点。上位概念不建 03 边、不参与打分，
# 只用于 ①检索归一（"口腔炎症"能召回溃烂/糜烂/脓疱）②组合命中（父命中=任一子命中）。
GEN_CFG = []
_gp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dict_generic.csv')
if os.path.exists(_gp):
    for r in list(csv.reader(open(_gp, encoding='utf-8-sig')))[1:]:
        if r and r[0]:
            GEN_CFG.append(dict(g=r[0], name=r[1] or r[0],
                                kws=[x for x in r[2].split('|') if x],
                                systems=set(x for x in r[3].split('|') if x),
                                excl=set(x for x in r[4].split('|') if x),
                                score=r[5] or '否'))

HEAD_ALIAS = {'炎症': ['炎症', '发炎', '炎'], '肿胀': ['肿胀', '肿大', '水肿'],
              '疼痛': ['疼痛', '痛'], '功能障碍': ['功能障碍', '障碍'],
              '出血': ['出血', '渗血'], '坏死': ['坏死', '坏疽']}

# 病名式性质：不能当"表现"挂到通用概念下（如 呼吸-肺｜异物性肺炎 = 部位+病名重复）
DISEASE_LIKE = {'结膜炎', '支气管炎', '异物性肺炎', '-侧胸膜肺炎', '1肢病', '全部蹄病',
                '局部炎', '间质性乳房炎', '多发关节炎', '滑液囊炎', '小叶发炎', '蹄叶发炎'}
MIN_CHILD = 2          # 只有 1 个子节点的父概念没有归一价值

# R29-4 方案 B：亚部位不另立父节点，is_a 指向父部位的通用概念
# （肘是关节的亚部位，位置保留，但"肘｜炎症"与"关节｜炎"是同一概念）
GEN_REDIRECT = {
    ('运动-关节/肘', '炎症'): '运动-关节',
}

HEAD_IDX = {}
for nk2, d2 in NODE.items():
    if nk2[0] != 'SYM':
        continue
    for g, al in HEAD_ALIAS.items():
        if d2['feat'] in al:
            HEAD_IDX.setdefault((d2['part'], g), nk2)

CAND = {}        # (part, g) -> [子节点 key]
REUSE = {}       # (part, g) -> [子节点 key]，复用已有的通用头节点
PARENT = {}      # 子节点 key -> 父节点 key
CHOSEN = {}      # 子节点 key -> 已认领的通用概念（一个子节点只能有一个父）
GEN_NODE = {}
GEN_LOG = []
for nk, d in list(NODE.items()):
    if nk[0] != 'SYM':
        continue
    sysn = d['part'].split('-')[0]
    for c in GEN_CFG:
        g = c['g']
        # S9：不再复用同名症状节点作父节点（父节点参与打分，子命中后父边会重复计分）；
        # 统一新建不计分的 G 节点，原同名症状（如"炎"）作为子节点保留自身边。
        if not any(k in d['feat'] for k in c['kws']):
            continue
        if d['feat'] in DISEASE_LIKE:
            GEN_LOG.append([d['part'], d['feat'], g, '否·疑病名，不当表现'])
            continue
        if sysn not in c['systems']:
            GEN_LOG.append([d['part'], d['feat'], g, '否·系统不承载该通用概念'])
            continue
        if d['part'] in c['excl']:
            GEN_LOG.append([d['part'], d['feat'], g, '否·部位不承载该通用概念'])
            continue
        if nk in CHOSEN:                 # 已归属前一通用概念，避免一个子节点挂两个父
            continue
        CHOSEN[nk] = g
        _hp = GEN_REDIRECT.get((d['part'], g), d['part'])
        CAND.setdefault((_hp, g), []).append(nk)

for key, kids in CAND.items():
    if len(kids) < MIN_CHILD:
        for k in kids:
            GEN_LOG.append([NODE[k]['part'], NODE[k]['feat'], key[1], '否·仅1个子节点，无归一价值'])
        continue
    gn = dict(type='上位概念', part=key[0], feat=key[1], tag=key[1],
              diseases=set(), w=[], children=list(kids))
    for k in kids:
        gn['diseases'] |= NODE[k]['diseases']
        PARENT[k] = key
    gn['n_edge'] = 0
    gn['wavg'] = 0
    GEN_NODE[key] = gn
    NODE[key] = gn
    for k in kids:
        GEN_LOG.append([NODE[k]['part'], NODE[k]['feat'], key[1], '新建上位概念'])

NDIS = float(len({e[1] for e in EDGES if e[1]})) or 91.0
for nk, d in NODE.items():
    df = len(d['diseases'])
    d['df'] = df
    d['idf'] = round(math.log(NDIS / df), 3) if df else 0.0
    _pos = [x for x in d['w'] if x]
    d['n_edge'] = len(d['w'])
    d['wavg'] = round(sum(_pos) / len(_pos), 1) if _pos else 0

# ---------- 6. 排序与 ID ----------
SYSORD = {'精神': 10, '五官': 20, '口腔': 30, '呼吸': 40, '鼻': 50, '消化': 60, '泌尿生殖': 70,
          '运动': 80, '皮肤': 90, '全身': 100, '体温': 110, '发声': 120, '背景': 900, '病理': 910}
TRANK = {'上位概念': 0, '症状': 1, '背景': 2, '指标': 3, '病理': 4}
def sortkey(item):
    nk, d = item
    sysn = d['part'].split('-')[0] if '-' in d['part'] else d['part']
    return (SYSORD.get(sysn, 500), d['part'], TRANK.get(d['type'], 9), -d['df'], d['feat'])

ordered = sorted(NODE.items(), key=sortkey)

def nid(t, i):
    pre = {'症状': 'S', '背景': 'M', '指标': 'I', '病理': 'P', '上位概念': 'G'}[t]
    return '%s%04d' % (pre, i)

# ---------- 7. 输出 ----------
cnt = collections.Counter()
w1 = open(os.path.join(OUT, '04_symptom_dict.csv'), 'w', encoding='utf-8-sig', newline='')
w1w = csv.writer(w1)
w1w.writerow(['节点ID', '节点类型', '标准部位', '标准性质', '显示名', '性质语义标签',
              '父节点ID', '子节点数', '节点等级', 'df（覆盖疾病数）', 'IDF', '边数',
              '平均权值', '参与打分', 'modality（采集方式）', 'definition（画像摘句）',
              'aliases（口语别名）', 'confidence', '备注'])
win = open(os.path.join(OUT, '04b_指标节点.csv'), 'w', encoding='utf-8-sig', newline='')
winw = csv.writer(win)
winw.writerow(['节点ID', '指标名', '取值', '覆盖疾病数', '边数', '平均权值', '处理口径', '口语别名'])
wp = open(os.path.join(OUT, '04c_性质最终名.csv'), 'w', encoding='utf-8-sig', newline='')
wpw = csv.writer(wp)
wpw.writerow(['标准性质（S3b原值）', '最终语义名', 'feat_tag', '是否合成', '出现部位数'])

feat_seen = {}
MODAL = [
    ('听诊', ['瘤胃', '蠕动', '肺部听诊', '心音', '肠鸣', '啰音']),
    ('触诊', ['淋巴结', '乳房', '关节', '腹部', '腹壁', '皮肤', '瘤胃', '蹄']),
    ('测温', ['体温']),
    ('问诊', ['食欲', '饮欲', '反刍', '精神', '意识', '嗳气', '排粪']),
    ('剖检', ['病理']),
]
def modality(part, ftype):
    if ftype == '病理':
        return '剖检'
    for m, kws in MODAL:
        if any(k in part for k in kws):
            return m
    return '视诊'

IDMAP = {}
for i0, (nk0, d0) in enumerate(ordered, 1):
    IDMAP[nk0] = nid(d0['type'], i0)

# 别名唯一化（S9）：同一别名指向多节点会造成检索歧义，只保留给 df 最高的节点
STDFEAT = {(d0['part'], d0['feat']) for d0 in NODE.values() if d0['type'] == '症状'}
ALLFEAT = {f for _, f in STDFEAT}   # 全库性质名，别名不得与之同名
PARTW = ['被毛', '蹄', '乳房', '口腔黏膜', '口唇', '鼻腔', '鼻', '眼睑', '眼', '耳廓', '耳',
         '瘤胃', '瓣胃', '皱胃', '粪便', '皮肤', '关节', '淋巴结', '子宫', '阴道', '阴门', '舌', '头颈']
ALDUP = {}
for nk0, d0 in ordered:
    if d0['type'] != '症状':
        continue
    _s0 = set(ALIAS_BACK.get((d0['part'], d0['feat']), [])) | set(ALIAS_ADD.get((d0['part'], d0['feat']), [])) \
        | set(EXTRA_ALIAS.get((d0['part'].replace('背景-', ''), d0['feat']), []))
    for _a in _s0:
        if _a and (_a not in ALDUP or d0['df'] > NODE[ALDUP[_a]]['df']):
            ALDUP[_a] = nk0

# ---------- 6.5 因素共现表（拆分后的多因素单元） ----------
# S9 口径：09 是"且/或"计分的唯一权威表。
#  · 病名先合并/剔除，避免关系挂在已删除病种上；
#  · 同一 (组,疾病,原文) 只保留因素最全的一条；
#  · 组内若同时含子节点与其上位概念，去掉上位概念（子命中即代表父）；
#  · 全部因素都是背景（病龄/诱因等）时不适用"择一"，统一按共现。
REL_DROP = collections.Counter()
COOC2 = []
for c in COOC:
    dis = DIS_RENAME.get(c['dis'], c['dis'])
    if dis in DIS_MERGE:
        dis = DIS_MERGE[dis]
    if dis is None or dis in ('待定病（13-1group-4）', '腹泻型'):
        REL_DROP['病名剔除'] += 1
        continue
    c = dict(c, dis=dis)
    if all(k == 'META' for k, p, q in c['facs']):
        c['logic'] = '且'
    COOC2.append(c)

CID = {}
for c in COOC2:
    ck = (c['logic'], c['raw'], tuple(c['facs']))
    if ck not in CID:
        CID[ck] = ('K%04d' if c['logic'] == '且' else 'D%04d') % (
            sum(1 for v in CID.values() if v[0] == ('K' if c['logic'] == '且' else 'D')) + 1)

BYTXT = {}
for c in COOC2:
    k = (c['g'], c['dis'], c['logic'], c['raw'])
    old = BYTXT.get(k)
    if old is None or (len(c['facs']), c['w']) > (len(old['facs']), old['w']):
        if old is not None:
            REL_DROP['同原文重复'] += 1
        BYTXT[k] = c
    else:
        REL_DROP['同原文重复'] += 1


def resolve_factor(kind, part, cont):
    """把共现记录里的因素解析到已建节点（兼容重分类/原子修正/同部位合并后的新名）"""
    cont = canon(cont)
    if kind == 'SYM':
        _n = norm_sym(part, cont)
        if _n is None:
            return None
        part, cont = _n
    if (kind, part, cont) in IDMAP:          # 原样命中（最常见）
        return (kind, part, cont)
    if kind == 'META':
        cont = meta_norm(cont)
        if ('META', part, cont) in IDMAP:
            return ('META', part, cont)
        rc = RECLASS.get((part, cont))
        if rc and rc[1]:
            k2, p2, c2 = rc[1][0]
            kk2 = (k2, p2, canon(c2))
            if kk2 in IDMAP:
                return kk2
        for cat2 in ('病时', '危害预后', '病性', '病因', '病龄', '病程', '病势', '流行',
                     '传播', '诱因', '别名', '病理', '确诊', '待定'):
            if ('META', cat2, cont) in IDMAP:
                return ('META', cat2, cont)
        return None
    if kind == 'MEASURE':
        c0 = canon(cont)
        c0 = MEAS_NORM.get((part, c0), c0)      # S9-20：先按指标归一表改名，再找节点
        for p2 in ('病灶直径', '呼吸次数', '心率', '尿色', '尿量', '体温', '腹围', '呼吸式', '心律', '心音', '脉搏'):
            if ('MEASURE', p2, c0) in IDMAP:
                return ('MEASURE', p2, c0)
        cont = c0
        fx0 = ATOM_FIX2.get((part, cont))
        if fx0 and fx0[0] == 'SYM':
            return fx0[1:] if ('SYM', fx0[1], fx0[2]) in IDMAP else None
        return None
    c2 = char_fix(cont)
    if kind == 'SYM' and part == '病时' and re.fullmatch(r'\d+厘米', c2):
        if ('MEASURE', '病灶直径', c2) in IDMAP:
            return ('MEASURE', '病灶直径', c2)
    al = ATOM_ALIAS.get((part, c2))
    if al:
        part, c2 = al
    fx = ATOM_FIX2.get((part, c2))
    if fx and fx[0] == 'SYM':
        part, c2 = fx[1], fx[2]
    c2 = REPMAP.get((part, c2), c2)
    _n2 = norm_sym(part, c2)
    if _n2 is None:
        return None
    part, c2 = _n2
    if ('SYM', part, c2) in IDMAP:
        return ('SYM', part, c2)
    return None


PID = {}
for _k, _v in PARENT.items():
    if _k in IDMAP and _v in IDMAP:
        PID[IDMAP[_k]] = IDMAP[_v]

wco = open(os.path.join(OUT, '09_因素关系.csv'), 'w', encoding='utf-8-sig', newline='')
wcow = csv.writer(wco)
wcow.writerow(['关系ID', '逻辑', '组', '疾病', '组合权值', '因素数', '因素节点ID', '因素名',
               '原文', '计分规则'])
MISS = 0
OR_MEMBERS = set()
CO_MEMBERS = set()
E2REL = {}          # (组,疾病,节点ID) -> [(关系ID, 计分方式)]
REL_ROWS = 0
for (g_, dis, logic, raw), c in sorted(BYTXT.items(), key=lambda x: (x[0][0], x[0][1], x[0][3])):
    ids, names, miss = [], [], 0
    for kind, part, cont in c['facs']:
        if kind == 'SYM' and (part, canon(cont)) in SYMSPLIT:
            continue        # 合写体征已拆为多因素独立计分，不重复作为单一因素
        kk = resolve_factor(kind, part, cont)
        if not kk:
            miss += 1
            names.append('%s｜%s（未解析）' % (part, canon(cont)))
            continue
        _id = IDMAP[kk]
        if _id in ids:
            continue
        ids.append(_id)
        names.append(('背景-%s｜%s' % (kk[1], kk[2])) if kk[0] == 'META'
                     else ('%s｜%s' % (kk[1], kk[2])))
    MISS += miss
    if len(ids) > 2:
        _keep = [i for i in ids if not (i in PID and PID[i] in ids)]
        if len(_keep) != len(ids):
            REL_DROP['父子同组去父'] += 1
            names = [n for i, n in zip(ids, names) if i in _keep]
            ids = _keep
    if len(ids) < 2:
        REL_DROP['有效因素<2'] += 1
        continue
    rule = ('全部因素命中时按组合权值计（替代因素分，不叠加）' if logic == '且'
            else '任一因素命中即按组合权值计；多因素同时命中只计一次（取最高，不累加）')
    _lab = '且（共现：全部命中）' if logic == '且' else '或（择一：命中其一）'
    _cid = CID[(logic, raw, tuple(c['facs']))]
    wcow.writerow([_cid, _lab, g_, dis, c['w'], len(ids),
                   ';'.join(ids), ';'.join(names), raw, rule])
    REL_ROWS += 1
    for _id in ids:
        E2REL.setdefault((g_, dis, _id), []).append((_cid, logic))
        if logic == '或':
            OR_MEMBERS.add((g_, dis, _id))
        else:
            CO_MEMBERS.add((g_, dis, _id))
wco.close()
print('因素关系：%d 条（且 %d / 或 %d）/ 未解析因素 %d / 剔除 %s'
      % (REL_ROWS, sum(1 for c in BYTXT.values() if c['logic'] == '且'),
         sum(1 for c in BYTXT.values() if c['logic'] == '或'), MISS, dict(REL_DROP)))

for nk, d in ordered:
    t = d['type']
    myid = IDMAP[nk]
    if t == '症状':
        display = '%s｜%s' % (d['part'], d['feat'])
        judge = '是'
    elif t == '背景':
        display = d['feat'].replace('|', '、')
        judge = '是（背景边）'
    elif t == '指标':
        display = '%s｜%s' % (d['part'], d['feat'])
        judge = '是（并作操作提示）'
    elif t == '上位概念':
        display = '%s｜%s' % (d['part'], d['feat'])
        judge = '否（仅检索与组合命中，不建边）'
    else:
        display = '%s｜%s' % (d['part'], d['feat'])
        judge = '是' if '参与' in d['tag'] else '否'
    cnt[t] += 1
    if t == '指标':
        _mal = (set(ALIAS_EXT.get((d['part'], d['feat']), []))
                | set(ALIAS_KOUYU.get((d['part'], d['feat']), []))
                | set(EXTRA_ALIAS.get((d['part'], d['feat']), [])))
        _mal = {x for x in _mal if x and len(x) >= 2 and x not in ALLFEAT}
        winw.writerow([myid, d['part'], d['feat'], d['df'], d['n_edge'], d['wavg'],
                      '参与症状打分；同时作为操作提示（如"需测体温/呼吸次数"）',
                      ' / '.join(sorted(_mal))])
        continue
    lv = ('低频特异' if d['df'] == 1 else '稀有' if d['df'] <= 3 else
          '背景型' if d['df'] >= 30 else '常规')
    if t == '上位概念':
        lv = '上位概念'
    pid = IDMAP.get(PARENT.get(nk), '')
    nch = len(d['children']) if t == '上位概念' else ''
    _al = set(ALIAS_BACK.get((d['part'], d['feat']), [])) if t == '症状' else set()
    if t == '症状':
        _al |= set(ALIAS_ADD.get((d['part'], d['feat']), []))
    _al |= set(EXTRA_ALIAS.get((d['part'].replace('背景-', ''), d['feat']), []))
    _al = {x for x in _al if x and ALDUP.get(x) == nk}      # 别名唯一化
    _al = {x for x in _al if (d['part'], x) not in STDFEAT}   # 别名不得与他人标准名同名
    _al |= ALIAS_EXT.get((d['part'], d['feat']), set())        # S14 别名池
    _al |= ALIAS_KOUYU.get((d['part'], d['feat']), set())      # S14 口语入口
    _al = {x for x in _al if x and len(x) >= 2}            # 单字别名会到处误命中，一律不要
    _al = {x for x in _al if x not in ALLFEAT}             # 别名不得等于任何标准性质名
    # 部位一致性：别名里出现别的部位词（如"被毛"）却挂在不相关节点上 → 丢弃
    _drop = set()
    _generic_part = d['part'].startswith('全身-')   # 全身性表现可出现在任何部位，别名含部位词属正常
    if not _generic_part:
        for x in _al:
            for wd in PARTW:
                if wd in x and wd not in d['part']:
                    _drop.add(x)
                    break
    _al -= _drop
    _al = {x for x in _al if x and (d['part'], x) not in STDFEAT}
    ali = ' / '.join(sorted(x for x in _al if x))
    w1w.writerow([myid, t, d['part'], d['feat'], display, d['tag'], pid, nch, lv, d['df'], d['idf'],
                  d['n_edge'], d['wavg'], judge, modality(d['part'], t),
                  '', ali, 'C（待复核）', ''])
    if t == '症状':
        k = (d['part'], d['feat'])
        feat_seen.setdefault(d['feat'], set()).add(d['part'])

for std in sorted(feat_seen):
    parts = feat_seen[std]
    wpw.writerow([std, std, std, '是' if len(std) <= 4 else '', len(parts)])

# 上位概念表 + is_a 关系
wg = open(os.path.join(OUT, '04d_上位概念.csv'), 'w', encoding='utf-8-sig', newline='')
wgw = csv.writer(wg)
wgw.writerow(['上位概念ID', '上位概念名', '标准部位', '通用性质', '子节点数', '覆盖疾病数',
              '参与打分', '建立方式', '子节点（性质名）', '用途'])
for nk, d in ordered:
    if d['type'] != '上位概念':
        continue
    kids = [NODE[k]['feat'] for k in d['children']]
    wgw.writerow([IDMAP[nk], '%s｜%s' % (d['part'], d['feat']), d['part'], d['feat'],
                  len(d['children']), d['df'], '否', '新建',
                  ' / '.join(kids[:14]), '检索归一 + 组合父命中'])
for (part, g), kids in sorted(REUSE.items()):
    head = HEAD_IDX.get((GEN_REDIRECT.get((part, g), part), g))
    if not head:
        continue
    dis = set()
    for k in kids:
        dis |= NODE[k]['diseases']
    hd = NODE.get(head, {})
    wgw.writerow([IDMAP.get(head, ''), '%s｜%s' % (hd.get('part', part), hd.get('feat', g)),
                  part, hd.get('feat', g), len(kids), len(dis),
                  '否', '复用已有节点', ' / '.join(NODE[k]['feat'] for k in kids[:14]),
                  '检索归一 + 组合父命中'])
wg.close()

wi = open(os.path.join(OUT, '04e_is_a.csv'), 'w', encoding='utf-8-sig', newline='')
wiw = csv.writer(wi)
wiw.writerow(['子节点ID', '子节点名', '子节点df', '父节点ID', '父节点名', '关系类型'])
for nk, pk in sorted(PARENT.items(), key=lambda x: (IDMAP.get(x[1], ''), IDMAP.get(x[0], ''))):
    cd = NODE.get(nk, {})
    pd_ = NODE.get(pk, {})
    if not cd or not pd_:
        continue
    wiw.writerow([IDMAP.get(nk, ''), '%s｜%s' % (cd['part'], cd['feat']), cd['df'],
                  IDMAP.get(pk, ''), '%s｜%s' % (pd_['part'], pd_['feat']),
                  'is_a（通用-具体）'])
wi.close()

# 上位概念判定明细（含"否"的理由，供审核）
wl = open(os.path.join(OUT, 'S8_上位概念判定.csv'), 'w', encoding='utf-8-sig', newline='')
wlw = csv.writer(wl)
wlw.writerow(['标准部位', '标准性质', '通用性质', '判定', '审核结论'])
for r in sorted(GEN_LOG, key=lambda x: (x[2], x[3], x[0])):
    wlw.writerow(r + [''])
wl.close()

w1.close(); win.close(); wp.close()

# ---------- 7.5 边表 ----------
we = open(os.path.join(OUT, '03_edge_weight.csv'), 'w', encoding='utf-8-sig', newline='')
wew = csv.writer(we)
wew.writerow(['组', '疾病', '节点ID', '节点类型', '标准部位', '标准性质', '权值', '权值状态',
              '边类型', '计分组ID', '计分方式'])
nid_of = dict(IDMAP)
GRPORD = {}
for g in grp:
    m = re.match(r'^(\d+)(?:-(\d+))?group$', g)
    GRPORD[g] = (int(m.group(1)) if m else 999, int(m.group(2)) if m and m.group(2) else 0)
for g, dis, key, w, et in sorted(EDGES, key=lambda x: (GRPORD.get(x[0], (999, 0)), x[1] or '', x[2])):
    if key[0] == 'META':
        _c = (key[1] or '').replace('背景-', '').replace('背景', '').strip() or '待定'
        _c = BG12.get(_c, _c)
        nk = ('META', _c, key[2])
    else:
        nk = (key[0], key[1], key[2])
    wst = ('择一成员（同组取最高）' if (g, dis or '', nid_of.get(nk, '')) in OR_MEMBERS else
           '共现成员（全中计组合权值）' if (g, dis or '', nid_of.get(nk, '')) in CO_MEMBERS else
           '共现成员（不单独计分）' if (isinstance(w, (int, float)) and w == 0) else
           '非标待核（D10 保留原值）' if isinstance(w, (int, float)) and w > 40 else
           '拆分均分' if isinstance(w, float) and w != int(w) else '正常')
    _rels = E2REL.get((g, dis or '', nid_of.get(nk, '')), [])
    _rid = '|'.join(sorted({r[0] for r in _rels}))
    _rmode = '' if not _rels else ('择一(同组取最高)' if any(r[1] == '或' for r in _rels)
                                   else '共现(全中计组合权值)')
    wew.writerow([g, dis or '', nid_of.get(nk, ''), et,
                  NODE.get(nk, {}).get('part', ''), NODE.get(nk, {}).get('feat', ''),
                  w, wst, et, _rid, _rmode])
we.close()

# ---------- 8. 全局权重对照 ----------
w3 = open(os.path.join(OUT, '05_global_weight.csv'), 'w', encoding='utf-8-sig', newline='')
w3w = csv.writer(w3)
w3w.writerow(['节点ID', '显示名', 'df', 'IDF', '平均组内权值', '一致性', '处理建议'])
i = 0
for nk, d in ordered:
    i += 1
    if d['type'] == '指标':
        continue
    myid = nid(d['type'], i)
    if d['df'] <= 1:
        j = 'df=1：全库仅1病具备，真特异则IDF最高正确；若属同义未归一则需合并'
    elif d['df'] >= 30:
        j = 'df≥30：背景症状，鉴别力低，建议降权或只做弱负向'
    elif d['wavg'] >= 15 and d['idf'] < 1.0:
        j = '主观高估：组内给高分但全库普遍，应降权'
    elif d['wavg'] <= 5 and d['idf'] >= 3.0:
        j = '主观低估：极特异但组内给分低，应升权'
    else:
        j = '基本一致'
    w3w.writerow([myid, '%s｜%s' % (d['part'], d['feat']), d['df'], d['idf'], d['wavg'], j, ''])
w3.close()

# ---------- 8.5 部位×性质 语义错配清单 ----------
ws = open(os.path.join(OUT, 'S4_部位性质存疑.csv'), 'w', encoding='utf-8-sig', newline='')
wsw = csv.writer(ws)
wsw.writerow(['标准部位', '标准性质', '性质语义维度', '涉及边数', '示例疾病', '问题', '审核结论'])
for (sp, fn, fd), lst in sorted(SUSPECT.items(), key=lambda x: -len(x[1])):
    sysn = sp.split('-')[0] if '-' in sp else sp
    wsw.writerow([sp, fn, fd, len(lst), lst[0][1] if lst else '',
                  '「%s」系统不应出现「%s」类性质' % (sysn, fd), ''])
ws.close()

# ---------- 8.55 性质疑为部位 ----------
wp2 = open(os.path.join(OUT, 'S4_性质疑为部位.csv'), 'w', encoding='utf-8-sig', newline='')
wp2w = csv.writer(wp2)
wp2w.writerow(['判定', '标准部位', '标准性质', '涉及边数', '示例疾病', '处理建议', '审核结论'])
ORD19 = {'A 合法': 0, 'B 部位可细化': 1, 'C 部位错配': 2, 'D 病名': 3}
for (sp, fn, c19), lst in sorted(PARTMISMATCH.items(), key=lambda x: (ORD19.get(x[0][2], 9), -len(x[1]))):
    wp2w.writerow([c19, sp, fn, len(lst), lst[0][1], lst[0][2], ''])
wp2.close()

# ---------- 8.6 同部位合并记录 ----------
wm = open(os.path.join(OUT, 'S4_同部位合并记录.csv'), 'w', encoding='utf-8-sig', newline='')
wmw = csv.writer(wm)
wmw.writerow(['标准部位', '被合并性质', '出现次数', '合并到', '相似度', '依据'])
for r in sorted(MERGE_LOG, key=lambda x: (x[0], -x[2])):
    wmw.writerow(r)
wm.close()

# ---------- 9. 统计 ----------
print('边 %d 条；节点 %d 个：%s' % (len(EDGES), len(NODE), dict(cnt)))
print('其中症状节点 %d，df=1 的 %d 个（%.1f%%），df≥30 的 %d 个' % (
    cnt['症状'], sum(1 for nk, d in NODE.items() if d['type'] == '症状' and d['df'] == 1),
    100 * sum(1 for nk, d in NODE.items() if d['type'] == '症状' and d['df'] == 1) / max(cnt['症状'], 1),
    sum(1 for nk, d in NODE.items() if d['type'] == '症状' and d['df'] >= 30)))
print('删除/丢弃：', dict(DROP))
print('性质未映射原子 %d 种' % len(UNMAP_FEAT), list(UNMAP_FEAT.most_common(6)))
print('部位未映射写法 %d 种' % len(UNMAP_PART))
print('部位×性质 语义存疑 %d 组 / %d 条边' % (len(SUSPECT), sum(len(v) for v in SUSPECT.values())))
print('同部位近义合并 %d 条记录' % len(MERGE_LOG))
print('性质×部位 判定 %d 组 / %d 条边：%s' % (len(PARTMISMATCH),
      sum(len(v) for v in PARTMISMATCH.values()),
      dict(collections.Counter(k[2] for k in PARTMISMATCH))))
print('「羔」按性质分流 %d 条' % GAO['羔'])
print('元数据入图 %d 条边；非标权值降档 %d 条' % (META_ADD, _nfix))
print('背景重分类：%s；待输出共现 %d 条' % (dict(RECLASS_STAT), len(COOC)))
try:
    _in = sum(float(x) for r in rows for x in r[4:24] if x.strip().isdigit())
    _out = sum(float(w) for _g, _d, _k, w, _t in EDGES)
    print('DEBUG 输入权值 %.1f / 输出权值 %.1f （差 %.1f）' % (_in, _out, _out - _in))
    print('DEBUG 剔除权值明细: %s' % {k: round(v) for k, v in DROPW.items()})
except Exception as _e:
    print('DEBUG skip', _e)
print('上位概念 %d 个，子节点 %d 个（阈值：子节点≥%d）' % (len(GEN_NODE), len(PARENT), MIN_CHILD))
