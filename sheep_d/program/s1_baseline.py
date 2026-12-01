# -*- coding: utf-8 -*-
"""
S1 基线固化 + S2 部位归并建议
==============================
输出：
  ../kb_v3/00_baseline.csv        基线快照
  ../kb_v3/S2_部位归并建议.csv    511 个原始写法逐条建议
  ../kb_v3/S2_部位归并汇总.csv    按建议标准部位聚合，供逐组确认
  ../kb_v3/S2_待确认清单.md       人读版清单（按行数排序）

本轮修正（针对草稿暴露的系统性问题）：
  1) 系统名统一：泌尿 → 泌尿生殖
  2) 识别并剥离「羔-」年龄段前缀，不当作部位（羔-粪 ≠ 新生羔羊-粪）
  3) 修正器官词根误匹配：乳头→乳房、腹泻→粪便、胃肠炎→胃肠、呼吸式→频率节律、
     病死率/死时→背景、殖-时间/殖-孕→背景（繁殖时机）
"""
import csv, os, re, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
OUT = os.path.join(ROOT, 'kb_v3')
os.makedirs(OUT, exist_ok=True)

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

rows = list(csv.reader(open(os.path.join(ROOT, 'zlfz_202611171039.csv'), encoding='utf-8-sig')))[1:]
grp = {}
for r in list(csv.reader(open(os.path.join(ROOT, 'fzname_202607021514.csv'), encoding='utf-8-sig')))[1:]:
    if len(r) >= 3:
        grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]

# ---------- 基线 ----------
pc = collections.Counter(r[2].strip() for r in rows)
pcn = collections.Counter(canon(r[2]) for r in rows)
fc = collections.Counter(r[3].strip() for r in rows if r[3].strip())
fcn = collections.Counter(canon(r[3]) for r in rows if r[3].strip())
pair = {(r[2].strip(), r[3].strip()) for r in rows if r[3].strip()}
pairn = {(canon(r[2]), canon(r[3])) for r in rows if r[3].strip()}
cells = sum(1 for r in rows for i in range(min(20, len(grp.get(r[-1], []))))
            if 4 + i < len(r) - 1 and r[4 + i].strip().isdigit())

b = csv.writer(open(os.path.join(OUT, '00_baseline.csv'), 'w', encoding='utf-8-sig', newline=''))
b.writerow(['指标', '数值', '说明'])
for k, v, n in [
    ('总行数', len(rows), 'zlfz 数据行'),
    ('空症状行', sum(1 for r in rows if not r[3].strip()), '待删除'),
    ('非空权值单元格', cells, ''),
    ('原始部位写法', len(pc), ''),
    ('部位·符号归一后', len(pcn), '破折号/分隔符/全半角统一'),
    ('原始性质写法', len(fc), ''),
    ('性质·符号归一后', len(fcn), ''),
    ('(部位,性质) 对', len(pair), ''),
    ('(部位,性质)·归一后', len(pairn), ''),
    ('疾病组数', len(grp), ''),
    ('疾病条目', sum(len(v) for v in grp.values()), ''),
    ('去重疾病数', len({d for v in grp.values() for d in v}), ''),
]:
    b.writerow([k, v, n])

# ---------- 部位归并规则 ----------
SYS_KW = [
    ('背景', ['病特征', '病因', '病性', '病势', '病时', '病程', '发病', '病损', '病危害', '病又',
              '死因', '预后', '分布', '确诊', '病促因', '病诱因', '病龄', '病症', '病季']),
    ('精神', ['精神', '意识', '神经', '兴奋', '沉郁', '昏睡', '昏迷', '撞', '狂躁', '痴呆']),
    ('口腔', ['咀嚼', '流涎', '吞咽', '采食', '啃', '磨牙', '口臭', '嗳气', '反刍', '食', '饮', '咽', '呕吐']),
    ('五官', ['眼', '结膜', '角膜', '瞳孔', '视力', '耳', '鼻', '唇', '舌', '齿', '龈', '颊',
              '口膜', '口粘膜', '口腔', '角', '口', '黏膜', '粘膜']),
    ('呼吸', ['呼吸', '呼', '咳', '喘', '啰音', '捻发', '胸', '肺', '鼻液', '鼻涕', '听肺']),
    ('消化', ['瘤胃', '前胃', '瓣胃', '皱胃', '肠', '粪', '腹', '胃', '食欲', '采食量', '嗳气',
              '肛', '饮', '消']),
    ('泌尿生殖', ['尿', '阴道', '阴门', '子宫', '乳房', '乳', '胎', '外阴', '包皮', '睾丸',
                  '殖', '流产', '公羊', '产羔']),
    ('运动', ['肢', '蹄', '肌', '关节', '卧', '步', '跛', '站', '颈', '头', '腰', '背', '运',
              '僵', '痉挛', '颤抖', '震颤', '转圈', '尾']),
    ('皮肤', ['皮', '毛', '痂', '疱', '疹', '瘙痒', '脱毛', '蹄皮']),
    ('躯体', ['身', '体', '消瘦', '脱水', '淋巴', '水肿', '恶病质', '贫血', '黏膜色', '天然孔', '死']),
    ('体温', ['温', '热', '寒战']),
    ('发声', ['叫', '声', '呻吟', '鸣']),
    ('其它', ['诊', '肝', '乱动']),
]
SYS_NORMAL = {'泌尿': '泌尿生殖'}

# 器官词根（长词优先匹配；同一词根给唯一标准器官名）
ORGAN = {
    '瘤胃': '瘤胃内容物', '前胃': '前胃运动', '瓣胃': '瓣胃', '皱胃': '皱胃',
    '胃肠': '胃肠', '肠炎': '肠道', '肠': '肠道', '腹泻': '粪便', '粪': '粪便',
    '腹围': '腹围', '腹部': '腹围', '腹下': '腹围', '腹壁': '腹围', '腹水': '腹围',
    '腹': '腹围', '腹痛': '腹痛', '食欲': '食欲', '反刍': '反刍行为', '嗳气': '嗳气',
    '肛门': '肛门', '肛': '肛门', '胃管': '胃管', '胃': '瘤胃内容物',
    '口唇': '口唇', '口周': '口唇', '唇': '口唇', '口膜': '口腔黏膜', '口腔黏膜': '口腔黏膜',
    '舌': '舌', '齿': '牙齿', '咀嚼': '咀嚼', '磨牙': '咀嚼', '流涎': '流涎',
    '吞咽': '吞咽', '口臭': '口腔气味', '采食': '采食', '食': '采食', '饮': '饮水',
    '呕吐': '呕吐',
    '眼结膜': '眼结膜', '结膜': '眼结膜', '角膜': '角膜', '瞳孔': '瞳孔', '视力': '视力',
    '眼球': '眼球', '眼睑': '眼睑', '眼': '眼', '耳廓': '耳廓', '耳': '耳',
    '鼻镜': '鼻镜', '鼻': '鼻',
    '咳': '咳嗽', '呼吸式': '频率节律', '呼吸': '频率节律', '啰音': '肺部听诊',
    '听肺': '肺部听诊', '叩肺': '肺部听诊', '肺': '肺部听诊', '音': '肺部听诊',
    '胸': '胸部', '叩胸': '胸部', '胸壁': '胸部',
    '尿': '尿', '阴门': '阴门', '阴户': '阴门', '阴唇': '阴门', '阴道': '阴道',
    '子宫': '子宫', '乳房': '乳房', '乳头': '乳房', '乳汁': '乳房', '乳': '乳房',
    '胎衣': '胎衣', '胎儿': '胎儿', '胎': '胎儿', '产羔': '分娩', '公羊': '公羊',
    '肢': '四肢', '蹄': '蹄部', '肌': '肌肉', '关节': '关节', '卧': '卧姿',
    '跛行': '步态', '步': '步态', '尾': '尾部', '头颈': '头颈', '头': '头颈',
    '腰背': '腰背', '腰': '腰背', '背': '腰背', '颈': '头颈',
    '皮': '皮肤', '毛': '被毛', '身': '全身状态',
    '淋巴': '淋巴结', '贫血': '黏膜色', '黏膜色': '黏膜色', '天然孔': '天然孔',
    '温': '体温', '寒战': '寒战', '叫': '叫声', '精神': '精神状态',
    '触诊': '触诊', '肝': '肝脏', '乱动': '姿态动作',
    '流产': '流产', '脱出': '脱出', '咽喉': '咽喉', '咽': '咽喉', '消化': '前胃运动',
    '脱水': '全身状态', '粘膜色': '黏膜色', '黏膜': '黏膜', '痴呆': '精神状态',
    '口炎': '口腔黏膜', '用拳': '触诊', '消瘦': '全身状态', '恶病质': '全身状态',
    # 背景/非部位
    '病死率': '背景标签', '死率': '背景标签', '死时': '背景标签', '死': '死亡状态',
    '时间': '背景标签', '孕': '背景标签', '病促因': '背景标签', '病诱因': '背景标签',
    '病龄': '背景标签', '病症': '背景标签', '病季': '背景标签',
}
BG_ORGAN = {'背景标签'}
# 背景类不再当"部位"，统一为 背景-<元数据类别>（与元数据 12 类对齐）
BGCAT = [
    ('病特征', '特征组合'), ('病损', '特征组合'),
    ('病因', '病因'), ('病促因', '诱因'), ('病诱因', '诱因'),
    ('病势', '病势'), ('病性', '病性'), ('病时', '病时'), ('病季', '病时'),
    ('病程', '病程'), ('病始于', '病程'), ('病龄', '病龄'),
    ('病危害', '危害预后'), ('病死率', '危害预后'), ('死率', '危害预后'), ('死时', '危害预后'),
    ('病又', '别名'), ('病又名', '别名'), ('病布', '流行'), ('分布', '流行'),
    ('确诊', '确诊'), ('病症', '待定'), ('殖-时间', '病时'), ('殖-孕', '病时'),
]
def bg_cat(p):
    for k, v in BGCAT:
        if p.startswith(k) or k in p:
            return v
    return '待定'

def norm_sys(s):
    return SYS_NORMAL.get(s, s)

def guess_sys(p):
    for s, kws in SYS_KW:
        for kw in kws:
            if kw in p:
                return norm_sys(s)
    return '未定'

def guess_organ(p):
    for k in sorted(ORGAN, key=len, reverse=True):
        if k in p:
            return ORGAN[k]
    return ''

# 已有字典
have = {}
for r in list(csv.reader(open(os.path.join(BASE, 'dict_part.csv'), encoding='utf-8-sig')))[1:]:
    if r and r[0]:
        have[canon(r[0])] = (r[1], r[4] if len(r) > 4 else '', r[5] if len(r) > 5 else '')

items = sorted(pc.items(), key=lambda x: -x[1])
total = len(rows)
acc = 0
bucket = {}

w = csv.writer(open(os.path.join(OUT, 'S2_部位归并建议.csv'), 'w', encoding='utf-8-sig', newline=''))
w.writerow(['序号', '原始部位', '行数', '累计覆盖%', '年龄前缀', '现有字典', '建议系统', '建议器官',
            '建议标准部位（待确认）', '确认状态', '备注', '排序键', '修正说明'])
for i, (p, c) in enumerate(items, 1):
    acc += c
    key = canon(p)
    old = have.get(key, ('', '', ''))
    # 年龄段前缀
    if key in ('羔', '新羔', '羔羊'):
        age, body = '羔羊', '全身状态'
    else:
        m = re.match(r'^羔[-]?(.+)$', key)
        age, body = ('羔羊', m.group(1)) if m else ('', key)
    sysn = guess_sys(body)
    org = guess_organ(body)
    sug = old[0] if old[0] else (('%s-%s' % (sysn, org)) if sysn not in ('未定',) and org else '')
    status = '沿用现有' if old[0] else ('自动建议' if sug else '待人工')
    note = old[1] if len(old) > 1 else ''
    pord = old[2] if len(old) > 2 else ''
    fix = []
    if age:
        fix.append('剥离年龄段前缀「羔」')
    if org in BG_ORGAN or sysn == '背景':
        sug = '背景-%s' % bg_cat(body)
        status = '自动建议'
        fix.append('背景类：不作为部位，归元数据类别')
    if key == '病损':
        sug = '背景-特征组合'
        status = '自动建议'
        fix.append('病损内容为症状簇，与病特征同路')
    if key in ('病促因', '病又', '病症'):
        fix.append('疑似错字/截断，需人工确认')
    w.writerow([i, p, c, '%.1f' % (100 * acc / total), age, old[0], sysn, org, sug,
                status, note, pord, '；'.join(fix)])
    bucket.setdefault(sug or '（未定）', []).append((p, c, age))

# ---------- 汇总 ----------
w2 = csv.writer(open(os.path.join(OUT, 'S2_部位归并汇总.csv'), 'w', encoding='utf-8-sig', newline=''))
w2.writerow(['建议标准部位', '涉及写法数', '合计行数', '覆盖%', '确认状态', '含年龄段前缀', '写法清单'])
sumb = []
for sug, lst in sorted(bucket.items(), key=lambda x: -sum(c for _, c, _ in x[1])):
    n = sum(c for _, c, _ in lst)
    st = '待人工' if sug == '（未定）' else ('沿用现有' if all(canon(p) in have for p, _, _ in lst) else '含新增建议')
    ages = sorted({a for _, _, a in lst if a})
    w2.writerow([sug, len(lst), n, '%.1f' % (100 * n / total), st, '/'.join(ages),
                 ' / '.join(p for p, _, _ in lst)])
    sumb.append((sug, len(lst), n, 100 * n / total, st, ages, [p for p, _, _ in lst]))

# ---------- 人读清单 ----------
md = ['# S2 部位归并 · 待确认清单', '',
      '> 按合计行数降序。确认方式：只需对「确认状态 ≠ 沿用现有」的组表态（同意 / 改成什么）。',
      '> 前 40 组已覆盖 95% 行，可只过这 40 组。', '',
      '| # | 建议标准部位 | 写法数 | 行数 | 覆盖% | 状态 | 写法清单 |', '|---|---|---|---|---|---|---|']
for i, (sug, cnt, n, pct, st, ages, lst) in enumerate(sumb, 1):
    md.append('| %d | %s | %d | %d | %.1f%% | %s | %s |' %
              (i, sug, cnt, n, pct, st, ' / '.join(lst[:8]) + (' …' if len(lst) > 8 else '')))
open(os.path.join(OUT, 'S2_待确认清单.md'), 'w', encoding='utf-8').write('\n'.join(md))

und = bucket.get('（未定）', [])
print('基线 → 00_baseline.csv')
print('部位写法 %d ｜ 建议标准部位 %d 组 ｜ 待人工写法 %d（%.1f%% 行）' %
      (len(items), len([k for k in bucket if k != '（未定）']), len(und),
       100 * sum(c for _, c, _ in und) / total))
c40 = sum(n for _, _, n, _, _, _, _ in sumb[:40])
print('前 40 组覆盖 %.1f%% 行' % (100 * c40 / total))
