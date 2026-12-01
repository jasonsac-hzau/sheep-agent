# -*- coding: utf-8 -*-
"""病历测试 + 且/或性质测试
用法：python engine/run_cases.py
"""
import sys, os, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import KB

kb = KB()
PASS = FAIL = 0


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print('  ✓', msg)
    else:
        FAIL += 1
        print('  ✗', msg)


def show(r, n=3):
    for x in r['results'][:n]:
        print('    %-10s %-10s score=%-5s cover=%-4s 依据：%s' % (
            x['disease'], x['group'], x['score'], x['cover'],
            '；'.join('%s+%s' % (k, v) for k, _, v in x['detail'][:4]) or '—'))
        if x['missing']:
            print('        未命中高权症状：', '、'.join(x['missing']))


print('=' * 78)
print('A. 病历测试')
print('=' * 78)

# A1 书面描述（指定组）
print('\nA1 书面：过食精料后4小时，瘤胃pH值降低，口腔干燥，反刍减慢（1group）')
r = kb.diagnose('过食精料后4小时发病，瘤胃pH值降低，口腔干燥，反刍减慢', group='1group')
show(r)
top = r['results'][0]
ok(top['disease'] == '瘤胃酸中毒', '首位为 瘤胃酸中毒（实际 %s）' % top['disease'])
ok(top['score'] >= 50, '得分 ≥50（实际 %s：pH35+口腔干燥10+反刍组5）' % top['score'])

# A2 半口语（自由路由）
print('\nA2 半口语：不吃，腹泻带血，精神沉郁，体温升高（不指定组）')
r = kb.diagnose('不吃，腹泻带血，精神沉郁，体温升高')
print('    命中：', '、'.join(r['hits']) or '无')
print('    路由：', r['route'], r['groups'])
show(r)
ok(bool(r['results']), '能给出候选病')

# A3 口语（暴露覆盖缺口）
print('\nA3 纯口语：羊不吃不倒嚼，拉稀带血，发烧（不指定组）')
r = kb.diagnose('羊不吃不倒嚼，拉稀带血，发烧')
print('    命中：', '、'.join(r['hits']) or '（无）')
miss = [w for w in ('不吃', '不倒嚼', '拉稀', '发烧') if not any(w in f for f, _ in r['trace'])]
ok(not miss, '四个口语词全部命中（%s）' % '、'.join(r['hits']))

# A4 或选：单替代 vs 多替代
print('\nA4 或选不变性（1group/瘤胃酸中毒，D0001 = 反刍减慢|停止）')
s1 = kb.score('1group', '瘤胃酸中毒', kb.match('反刍减慢')[0])[:3]
s2 = kb.score('1group', '瘤胃酸中毒', kb.match('反刍减慢，反刍停止')[0])[:3]
print('    单替代 score=%s  多替代 score=%s' % (s1[0], s2[0]))
ok('D0001' in s1[1], '单替代：或组已计分')
ok(s1[0] == s2[0], '多报一个替代，总分不变（不重复计分）')

# A5 且选：部分 vs 全中
print('\nA5 且选（18group/脑多头蚴病，K0067 = 呆立离群 且 顶物）')
p = kb.score('18group', '脑多头蚴病', kb.match('呆立离群')[0])[:3]
f = kb.score('18group', '脑多头蚴病', kb.match('呆立离群，顶物')[0])[:3]
print('    部分 score=%s  全中 score=%s' % (p[0], f[0]))
ok('K0067' not in p[1], '部分命中：且组不计分')
ok('K0067' in f[1] and round(f[0] - p[0], 1) == 5.0, '全中：且组 +5')

# A6 组合：不叠加
print('\nA6 组合（C0035 = 废食+瘤胃积食停动+酸高，35 分）')
print('  6a 规范写法：食欲废绝，积食，瘤胃pH值降低')
c = kb.score('1group', '瘤胃酸中毒', kb.match('食欲废绝，积食，瘤胃pH值降低')[0])[:3]
print('    score=%s  单元=%s' % (c[0], {k: v for k, v in c[1].items()}))
ok('C:C0035' in c[1], '组合已触发')
ok(all(not k.startswith('E:') for k in c[1]), '组合成员的普通边分已扣回（不叠加）')
print('  6b 口语同义：废食，瘤胃积食，酸高')
c2 = kb.score('1group', '瘤胃酸中毒', kb.match('废食，瘤胃积食，酸高')[0])[:3]
print('     score=%s 单元=%s' % (c2[0], {k: v for k, v in c2[1].items()}))
ok('C:C0035' in c2[1], '同义说法（废食/瘤胃积食/酸高）也能触发组合')

# A7 阴性
print('\nA7 阴性：皮肤瘙痒，脱毛，结痂（不应判为瘤胃酸中毒）')
r = kb.diagnose('皮肤瘙痒，脱毛，结痂')
show(r, 2)
ok(all(x['disease'] != '瘤胃酸中毒' for x in r['results'][:2]), '前二名不含瘤胃酸中毒')

# A8 羔羊口语
print('\nA8 羔羊口语：羊羔拉稀，不吃奶，没精神')
r = kb.diagnose('羊羔拉稀，不吃奶，没精神')
print('    命中：', '、'.join(r['hits']))
show(r)
names = [x['disease'] for x in r['results'][:3]]
ok('大肠杆菌病' in names or '羔羊痢疾' in names, '前三位含羔羊腹泻类疾病（%s）' % '、'.join(names))

# A9 口唇病变（知识缺口观察）
print('\nA9 口唇病变：嘴边起泡烂了，流口水，拐腿')
r = kb.diagnose('嘴边起泡烂了，流口水，拐腿')
print('    命中：', '、'.join(r['hits']))
show(r)
names = [x['disease'] for x in r['results'][:3]]
ok('羊传染性脓疱病' in names, '补边后进入前三（%s）' % '、'.join(names))
ok(r['results'][0]['disease'] == '羊传染性脓疱病', '补边后升为第一')

# A10 指标参与计分（S9-16）
print('\nA10 指标计分：尿血，排尿困难')
r = kb.diagnose('尿血，排尿困难')
print('    池 %s | 命中 %s' % (r['pool'], '、'.join(r['hits'])))
show(r)
ok(r['pool'] == ['18group'], '落进 18group（尿色/尿量异常）池')
ok(any('指标' in str(x['detail']) or '血尿' in str(x['detail']) for x in r['results'][:3]),
   '指标边进入得分明细')

# A11 疾病池拆分（S9-16）
print('\nA11 疾病池：腹围大，精神差')
r = kb.diagnose('腹围大，精神差')
print('    池 %s' % r['pool'])
show(r)
ok(r['pool'] == ['32-1group', '32-2group'], '落进 32group（腹围异常）池，而非精神组')
ok(all(x['group'] in r['pool'] for x in r['results']), '结果全部来自同一个池，无跨池混排')


print()
print('=' * 78)
print('B. 且/或性质测试（覆盖 05 全部关系）')
print('=' * 78)
np = ng = 0
bad = []
for (g, d), lst in kb.rels.items():
    for rel in lst:
        fs = [x for x in rel['因素节点ID'].split(';') if x]
        W = float(rel['组合权值'])
        if rel['逻辑'].startswith('或'):
            np += 1
            # 传入全部因素后：每个因素只能被一个已触发的或组占用（不得同节点进两组）
            _t, _u, _d, alloc = kb.score(g, d, set(fs))
            fired = list(alloc)
            cnt = collections.Counter()
            for rid, ns in alloc.items():
                for x in ns:
                    cnt[x] += 1
            dup = [x for x, c in cnt.items() if c > 1]
            if dup:
                bad.append((rel['关系ID'], '同一症状被多个或组占用', dup[:3]))
            if not fired:
                bad.append((rel['关系ID'], '或组全因素命中却未计分'))
        else:
            ng += 1
            part = kb.score(g, d, set(fs[:-1]))[1]
            full = kb.score(g, d, set(fs))[1]
            if rel['关系ID'] in part:
                bad.append((rel['关系ID'], '且组部分命中被计分'))
            if full.get(rel['关系ID']) != W:
                bad.append((rel['关系ID'], '且组全中未计满', full.get(rel['关系ID']), W))

print('或组 %d 条、且组 %d 条，检查项 %d' % (np, ng, np * 2 + ng * 2))
print('异常 %d 条' % len(bad))
for b in bad[:10]:
    print('   ', b)
ok(len(bad) == 0, '全部且/或关系计分符合规则')

print()
print('通过 %d / 失败 %d' % (PASS, FAIL))
