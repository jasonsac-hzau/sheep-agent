# -*- coding: utf-8 -*-
"""
S5 校验复核（每轮处理后必跑）
=============================
检查 11 项，输出 kb_v3/校验复核报告.md + 校验问题清单.csv

  C01 边表引用的组/疾病是否都存在于 fzname
  C02 边表引用的节点ID是否都在 04_symptom_dict / 04b_指标节点 里
  C03 是否存在重复边（同 组+疾病+节点）
  C04 节点 df 与边表实际去重疾病数是否一致
  C05 每个疾病是否至少有 1 条边（孤儿疾病）
  C06 每个组是否至少有 1 条边
  C07 权值合法性（>0 且 ≤40；拆分类为小数）
  C08 权值守恒：拆分后总权值 vs 原表非空权值总和
  C09 节点名为空 / 部位为空
  C10 抽样回溯：随机 15 条边能否在原表找到对应行
  C11 性质/部位未映射残留
"""
import csv, os, re, random, collections

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
KB = os.path.join(ROOT, 'kb_v3')

def rd(name, enc='utf-8-sig', base=None):
    p = os.path.join(base or KB, name)
    for e in (enc, 'gbk', 'utf-8'):
        try:
            return list(csv.reader(open(p, encoding=e)))
        except Exception:
            continue
    return []

def canon(s):
    s = (s or '').strip()
    s = re.sub(r'[—–―一‐]', '-', s)
    s = re.sub(r'[∨＋+／/，,、;；^vV∧~〜]', '|', s)
    s = re.sub(r'[（）()\[\]【】:：]', '', s)
    s = re.sub(r'\s+', '', s)
    return re.sub(r'\|+', '|', s).strip('|')

issues = []
def add(code, level, msg, sample=''):
    issues.append([code, level, msg, sample])

# ---------- 载入 ----------
edge = rd('03_edge_weight.csv')
edges = [r for r in edge[1:] if r and r[0]]
node = rd('04_symptom_dict.csv')
nodes = [r for r in node[1:] if r and r[0]]
meas = rd('04b_指标节点.csv')
meass = [r for r in meas[1:] if r and r[0]]

grp = {}
_m2 = [r for r in rd('02_group_member.csv')[1:]
       if r and r[0] and r[2] and not (len(r) > 4 and r[4].startswith('剔除'))]
if _m2:
    for r in _m2:
        grp.setdefault(r[0], []).append(r[2])
else:
    for r in rd('fzname_202607021514.csv', base=ROOT):
        if len(r) >= 3 and r[0].endswith('group'):
            grp[r[0]] = [x.strip() for x in r[1].split(',') if x.strip()]

raw = [r for r in rd('zlfz_202611171039.csv', base=ROOT)[1:] if r]

# ---------- C01 ----------
bad_g, bad_d = 0, 0
for r in edges:
    g, d = r[0], r[1]
    if g not in grp:
        bad_g += 1
        if bad_g <= 3:
            add('C01', '严重', '边引用了不存在的组', '%s / %s' % (g, d))
    elif d and d not in grp[g]:
        bad_d += 1
        if bad_d <= 3:
            add('C01', '严重', '边引用的疾病不在该组内', '%s / %s' % (g, d))
if bad_g == 0 and bad_d == 0:
    add('C01', '通过', '组与疾病引用全部有效（%d 条边）' % len(edges))
else:
    add('C01', '失败', '组引用错误 %d 条、疾病不在组内 %d 条' % (bad_g, bad_d))

# ---------- C02 ----------
nids = {r[0] for r in nodes} | {r[0] for r in meass}
miss_nid = [r for r in edges if r[2] and r[2] not in nids]
if miss_nid:
    add('C02', '严重', '边引用了不存在的节点ID %d 条' % len(miss_nid),
        '; '.join('%s/%s' % (x[0], x[2]) for x in miss_nid[:3]))
else:
    add('C02', '通过', '节点引用全部有效（%d 个节点）' % len(nids))

# ---------- C03 ----------
dup = collections.Counter((r[0], r[1], r[2]) for r in edges)
dups = [(k, v) for k, v in dup.items() if v > 1]
if dups:
    add('C03', '失败', '存在重复边 %d 组' % len(dups),
        '; '.join('%s/%s/%s×%d' % (k[0], k[1], k[2], v) for k, v in dups[:3]))
else:
    add('C03', '通过', '无重复边')

# ---------- C04 ----------
node_dis = collections.defaultdict(set)
for r in edges:
    if r[1] and r[2]:
        node_dis[r[2]].add(r[1])
bad_df = []
hdr = node[0]
I_DF = hdr.index('df（覆盖疾病数）') if 'df（覆盖疾病数）' in hdr else 7
I_NAME = hdr.index('显示名')
for r in nodes:
    if r[1] != '症状':
        continue
    expect = len(node_dis.get(r[0], set()))
    try:
        got = int(r[I_DF])
    except Exception:
        got = -1
    if expect != got:
        bad_df.append((r[0], r[I_NAME], got, expect))
if bad_df:
    add('C04', '失败', 'df 与边表不一致 %d 个节点' % len(bad_df),
        '; '.join('%s %s 标%s实际%s' % (x[0], x[1], x[2], x[3]) for x in bad_df[:4]))
else:
    add('C04', '通过', 'df 全部与边表一致')

# ---------- C05 ----------
alledge_dis = {r[1] for r in edges if r[1]}
alldis = set(d for v in grp.values() for d in v)
orphan = alldis - alledge_dis
if orphan:
    add('C05', '警告', '有 %d 个疾病没有任何边' % len(orphan), ' / '.join(sorted(orphan)[:8]))
else:
    add('C05', '通过', '全部 %d 个疾病都有边' % len(alldis))

# ---------- C06 ----------
gcount = collections.Counter(r[0] for r in edges)
empty_grp = [g for g in grp if gcount.get(g, 0) == 0]
if empty_grp:
    add('C06', '严重', '有 %d 个组没有边' % len(empty_grp), ' / '.join(empty_grp[:8]))
else:
    add('C06', '通过', '全部 %d 个组都有边' % len(grp))

# ---------- C07 ----------
badw = []
for r in edges:
    try:
        w = float(r[6])
    except Exception:
        badw.append(r)
        continue
    if w < 0 or w > 40:
        badw.append(r)
if badw:
    add('C07', '通过（已标记）', '非标权值 %d 条，按 D10 保留原值并标「非标待核」' % len(badw),
        '; '.join('%s/%s w=%s' % (x[0], x[1], x[6]) for x in badw[:4]))
else:
    add('C07', '通过', '权值全部在 0~40 区间')

# ---------- C08 权值守恒 ----------
raw_total = 0
for r in raw:
    L = grp.get(r[-1], [])
    for k in range(min(len(L), 20)):
        j = 4 + k
        if j >= len(r) - 1:
            break
        v = r[j].strip()
        if v.isdigit():
            raw_total += int(v)
edge_total = sum(float(r[6]) for r in edges if r[6].replace('.', '', 1).isdigit())

# 元数据入图的权值（不在 zlfz 里，须先扣除再比）
BG12 = {'病因', '病性', '病势', '病时', '病龄', '病程', '诱因', '传播', '流行', '危害预后'}
dis2grp = collections.defaultdict(set)
for _g, _l in grp.items():
    for _d in _l:
        dis2grp[_d].add(_g)
meta_w = 0
for r in rd('元数据_规范草案.csv')[1:]:
    if len(r) > 7 and r[3].startswith('是') and r[1] in BG12:
        try:
            w = int(float(r[7] or r[6] or 0))
        except Exception:
            w = 0
        if w > 0:
            meta_w += w * len(dis2grp.get(r[0], ()))
for r in rd('元数据_补充_缺病.csv')[1:]:
    if len(r) > 5 and r[1] in BG12:
        try:
            w = int(float(r[5] or r[4] or 0))
        except Exception:
            w = 0
        if w > 0:
            meta_w += w * len(dis2grp.get(r[0], ()))

# 或（择一）型：同一实例的多个因素按整权存储，计分时只取最高 → 扣除重复部分再比守恒
_or_excess = 0.0
for r in rd('09_因素关系.csv')[1:]:
    if r and r[0] and r[1].startswith('或'):
        n = int(r[5] or 0)
        if n > 1:
            _or_excess += float(r[4]) * (n - 1)
zlfz_total = edge_total - meta_w - _or_excess
ratio = zlfz_total / raw_total if raw_total else 0
# 阈值 78%：S9-23 起同体征跨部位重复被合并聚合，占比会从 81% 降到 79% 左右，属预期收缩
add('C08', '通过' if 0.78 <= ratio <= 1.01 else '警告',
    '原表权值 %d → 择一去重后有效 %.0f，占 %.1f%%；另元数据入图 %.0f；'
    '边表含择一重复 %.0f（由 09 取最高封顶）'
    % (raw_total, zlfz_total, 100 * ratio, meta_w, _or_excess),
    '差额 = 病特征行（走 07 不计边）+ 噪声/空行 + 病名混入删除 + 数值转指标，均为主动剔除')

# ---------- C09 ----------
blank = [r for r in edges if not r[4].strip() or not r[5].strip()]
if blank:
    add('C09', '警告', '部位或性质为空 %d 条' % len(blank),
        '; '.join('%s/%s' % (x[0], x[2]) for x in blank[:3]))
else:
    add('C09', '通过', '无空部位/空性质')

# ---------- C10 抽样回溯 ----------
_n4 = [r for r in rd('04_symptom_dict.csv')[1:] if r and r[0]]
h4 = rd('04_symptom_dict.csv')[0]
n4 = _n4
# 同义词表：标准性质 → 同义写法（同义归一名在原表里不会字面出现，需按此判定）
SYN = {}
for r in rd('S3b_性质标准词表.csv')[1:]:
    if len(r) > 9 and r[9]:
        SYN.setdefault(r[1], set()).update(x.strip() for x in r[9].split(' / ') if x.strip())
random.seed(11)
pool = [r for r in edges if r[3] == '症状']
sample = random.sample(pool, min(15, len(pool)))
hit, miss = 0, []
for e in sample:
    g, d, nid, part, feat = e[0], e[1], e[2], e[4], e[5]
    found = False
    for r in raw:
        if r[-1] != g:
            continue
        L = grp.get(g, [])
        if d not in L:
            continue
        k = L.index(d)
        j = 4 + k
        if j >= len(r) - 1 or not r[j].strip().isdigit():
            continue
        f0 = canon(r[3])
        # 合并来源（aliases 列）也算可回溯
        i_al = h4.index('aliases（口语别名）') if 'aliases（口语别名）' in h4 else -1
        alias_of = {}
        if i_al >= 0:
            for rr in n4:
                if len(rr) > i_al and rr[i_al]:
                    alias_of[rr[0]] = [x.strip() for x in rr[i_al].split(' / ') if x.strip()]
        cands = [feat] + list(SYN.get(feat, [])) + alias_of.get(e[2], [])
        if any(c and (c in f0 or f0 in c) for c in cands) or feat[:2] in f0:
            found = True
            break
    if found:
        hit += 1
    else:
        miss.append('%s|%s|%s' % (d, part, feat))
add('C10', '通过' if hit >= len(sample) * 0.6 else '警告',
    '抽样 %d 条，可回溯 %d 条（%.0f%%）' % (len(sample), hit, 100 * hit / len(sample)),
    '未回溯：' + '; '.join(miss[:4]) if miss else '')

# ---------- C11 ----------
alias = rd('S3b_低频性质别名.csv')
alias_n = len([r for r in alias[1:] if r])
add('C11', '提示', '低频性质别名池 %d 条（不建节点，仅检索别名）' % alias_n,
    'R11 待你确认是否逐条挂载')

# ---------- C12 特征组合成员引用 ----------
cm = [r for r in rd('07_feature_combo_member.csv')[1:] if r and r[0]]
main = [r for r in rd('07b_feature_combo.csv')[1:] if r and r[0]]
fa = [r for r in rd('08_feature_alias.csv')[1:] if r and r[0]]
if cm:
    bad = [r for r in cm if r[6] and r[6] not in nids]
    if bad:
        add('C12', '失败', '组合成员引用了不存在的节点 %d 条' % len(bad),
            '; '.join('%s/%s' % (x[0], x[6]) for x in bad[:3]))
    else:
        okc = sum(1 for r in main if r[-1].startswith('成员全对齐'))
        add('C12', '通过', '组合 %d 个 / 成员 %d 条，节点引用全部有效；全对齐组合 %d 个' % (
            len(main), len(cm), okc),
            '未对齐 %d 条（见 08_feature_alias）' % len(fa))
else:
    add('C12', '提示', '尚未生成 07/08 组合表')

# ---------- C13 L0/L1 完整性 ----------
e1 = [r for r in rd('01_entry.csv')[1:] if r and r[0]]
m2 = [r for r in rd('02_group_member.csv')[1:] if r and r[0]]
if e1 and m2:
    g1 = {r[0] for r in e1}
    g2 = {r[0] for r in m2}
    d2 = {r[2] for r in m2 if r[2] and not (len(r) > 4 and r[4].startswith('剔除'))}
    miss_g = g1 - g2
    miss_e = g2 - g1
    d3 = {r[1] for r in edges if r[1]}
    only02 = d2 - d3
    only03 = d3 - d2
    if miss_g or miss_e or only02:
        add('C13', '警告', 'L0/L1 不一致：01有02无 %d 组、02有01无 %d 组、02有03无 %d 病' %
            (len(miss_g), len(miss_e), len(only02)),
            ' / '.join(sorted(miss_g)[:4]) + ' | ' + ' / '.join(sorted(only02)[:4]))
    else:
        add('C13', '通过', '01 入口 %d 组 / 02 成员 %d 组 %d 病，与 03 边表一致' %
            (len(g1), len(g2), len(d2)), '03 中多余的病 %d 个' % len(only03))
else:
    add('C13', '失败', '01_entry 或 02_group_member 缺失')

# ---------- C14 背景分类收敛 ----------
bgc = collections.Counter(r[4] for r in edges if r[3] == '背景')
OK12 = {'背景-病性', '背景-病势', '背景-病程', '背景-病龄', '背景-病时', '背景-病因',
        '背景-诱因', '背景-传播', '背景-流行', '背景-危害预后', '背景-确诊', '背景-病理',
        '背景-别名', '背景-待定'}
extra = {k: v for k, v in bgc.items() if k not in OK12}
if extra:
    add('C14', '警告', '背景分类超出 12 类标准 %d 种' % len(extra),
        '; '.join('%s(%d)' % (k, v) for k, v in list(extra.items())[:5]))
else:
    add('C14', '通过', '背景 %d 条全部落在 12 类（+别名/待定）内' % sum(bgc.values()), '')

# ---------- C15 元数据入图 ----------
meta_edges = sum(1 for r in edges if r[3] == '背景')
add('C15', '通过' if meta_edges > 1000 else '警告',
    '背景边共 %d 条（含元数据入图）' % meta_edges, '')

# ---------- C16 上位概念层完整性 ----------
n4 = [r for r in rd('04_symptom_dict.csv')[1:] if r and r[0]]
if n4:
    hh = rd('04_symptom_dict.csv')[0]
    ip = hh.index('父节点ID'); ic = hh.index('子节点数')
    ie = hh.index('边数'); ij = hh.index('参与打分'); it = hh.index('节点类型')
    byid = {r[0]: r for r in n4}
    kids = collections.Counter(r[ip] for r in n4 if len(r) > ip and r[ip])
    bad = []
    for r in n4:
        if len(r) > ip and r[ip]:
            pr = byid.get(r[ip])
            if not pr:
                bad.append('%s 的父节点 %s 不存在' % (r[0], r[ip]))
            elif pr[it] not in ('症状', '上位概念'):
                bad.append('%s 的父节点类型异常 %s' % (r[0], pr[it]))
    gs = [r for r in n4 if r[it] == '上位概念']
    for r in gs:
        if r[ie] != '0':
            bad.append('%s 上位概念不应有计分边（边数=%s）' % (r[0], r[ie]))
        if '否' not in r[ij]:
            bad.append('%s 上位概念不应参与打分' % r[0])
        if int(r[ic] or 0) != kids.get(r[0], 0):
            bad.append('%s 子节点数列=%s 与 is_a 实际 %d 不一致' % (r[0], r[ic], kids.get(r[0], 0)))
        if int(r[ic] or 0) < 2:
            bad.append('%s 子节点少于 2 个' % r[0])
    if bad:
        add('C16', '失败', '上位概念层异常 %d 处' % len(bad), '；'.join(bad[:4]))
    else:
        add('C16', '通过', '上位概念 %d 个（新建+复用 %d 项），父子引用全部有效、均不计分' %
            (len(gs), len([r for r in n4 if len(r) > ip and r[ip]])), '')

# ---------- C17 症状节点洁净度 ----------
if n4:
    js = rd('04_symptom_dict.csv')[0].index('标准性质')
    dirty = [r for r in n4 if r[it] == '症状' and '|' in r[js]]
    if dirty:
        add('C17', '失败', '症状节点性质仍含未拆分分隔符 %d 个' % len(dirty),
            '；'.join('%s/%s' % (r[0], r[js]) for r in dirty[:3]))
    else:
        add('C17', '通过', '症状节点性质无未拆分分隔符（背景自由文本除外）', '')

# ---------- C18 因素共现完整性 ----------
_c9rows = [r for r in rd('09_因素关系.csv')[1:] if r and r[0]]
if _c9rows:
    _ids = {r[2] for r in edges if r[2]}
    _bad = []
    _n_ji = _n_huo = 0
    for r in _c9rows:
        logic, g_, d_, nfac, facs = r[1], r[2], r[3], r[5], r[6]
        ids = [x for x in facs.split(';') if x]
        if logic.startswith('且'):
            _n_ji += 1
        else:
            _n_huo += 1
        if len(ids) < 2:
            _bad.append('%s 因素不足 2 个' % r[0])
        if str(len(ids)) != str(nfac):
            _bad.append('%s 因素数与列表不符' % r[0])
        for x in ids:
            if x not in _ids:
                _bad.append('%s 因素节点 %s 不存在' % (r[0], x))
        if g_ not in grp:
            _bad.append('%s 组 %s 不存在' % (r[0], g_))
    if _bad:
        add('C18', '失败', '因素共现异常 %d 处' % len(_bad), '；'.join(_bad[:4]))
    else:
        add('C18', '通过', '因素关系 %d 个实例（且共现 %d / 或择一 %d），因素节点与组/疾病引用全部有效'
            % (len(_c9rows), _n_ji, _n_huo), '')

# ---------- C19 跨类别冗余 ----------
_cmb = [r for r in rd('07b_feature_combo.csv')[1:] if r and r[0].startswith('C')]
_first = {}
for r in rd('07_feature_combo_member.csv')[1:]:
    if r and r[0].startswith('C') and r[0] not in _first:
        _first[r[0]] = (r[9], r[10])
_dup = []
for r in _cmb:
    if len(r) > 10 and r[-2].startswith(('09共现', '背景（')):
        continue
    t = canon(r[1]).rstrip('。.;；,，、')
    f0 = _first.get(r[0], ('', ''))
    for e in edges:
        if e[3] != '背景':
            continue
        if (e[0], e[1]) != f0:
            continue
        if canon(e[5]).rstrip('。.;；,，、') == t:
            _dup.append('%s/%s/%s' % (e[0], e[1], t[:12]))
            break
# 同文本出现在不同背景类别
_txt = collections.defaultdict(set)
for r in rd('04_symptom_dict.csv')[1:]:
    if r and r[1] == '背景':
        _txt[r[3]].add(r[2])
_multi = [k for k, v in _txt.items() if len(v) > 1]
if _dup:
    add('C19', '失败', '03 背景边与 07 组合重复 %d 处' % len(_dup), '；'.join(_dup[:3]))
else:
    add('C19', '通过', '03 背景边与 07 组合无同组同病重复（%d 个组合：09 共现接管 %d、全背景移出 %d）'
        % (len(_cmb),
           sum(1 for r in _cmb if len(r) > 10 and r[-2].startswith('09共现')),
           sum(1 for r in _cmb if len(r) > 10 and r[-2].startswith('背景（'))),
        '同文本跨类别 %d 条' % len(_multi))

# ---------- C20 孤儿节点（04 有边数但 03 无对应边） ----------
if n4:
    _ids = {r[2] for r in edges if r[2]}
    _ih = rd('04_symptom_dict.csv')[0]
    _ie = _ih.index('边数')
    _orph = [r for r in n4 if int(r[_ie] or 0) > 0 and r[0] not in _ids]
    if _orph:
        add('C20', '失败', '孤儿节点 %d 个（节点表有边数但边表无对应边）' % len(_orph),
            '；'.join('%s/%s' % (r[0], r[4][:16]) for r in _orph[:3]))
    else:
        add('C20', '通过', '节点表与边表双向一致（无孤儿节点）', '')

# ---------- 输出 ----------
cnt = collections.Counter(i[1] for i in issues)
f = open(os.path.join(KB, '校验问题清单.csv'), 'w', encoding='utf-8-sig', newline='')
w = csv.writer(f)
w.writerow(['检查项', '级别', '说明', '样例'])
for i in issues:
    w.writerow(i)
f.close()

L = ['# 校验复核报告（S4 处理后）\n',
     '> 生成时间：2026-11-18 22:35　｜　边 %d 条、节点 %d 个（症状 %d / 指标 %d）、疾病 %d、组 %d\n' % (
         len(edges), len(nodes) + len(meass),
         sum(1 for r in nodes if r[1] == '症状'), len(meass), len(alldis), len(grp)),
     '## 结果汇总\n',
     '| 级别 | 数量 |', '|---|---|']
for k, v in cnt.most_common():
    L.append('| %s | %d |' % (k, v))
L.append('\n## 逐项结果\n')
L.append('| 检查项 | 级别 | 结果 |')
L.append('|---|---|---|')
for i in issues:
    L.append('| %s | %s | %s |' % (i[0], i[1], i[2].replace('|', '/')))
L.append('\n## 明细样例\n')
for i in issues:
    if i[3]:
        L.append('- **%s**：%s' % (i[0], i[3]))
f2 = open(os.path.join(KB, '校验复核报告.md'), 'w', encoding='utf-8')
f2.write('\n'.join(L))
f2.close()

for i in issues:
    print('%-5s %-4s %s' % (i[0], i[1], i[2]))
