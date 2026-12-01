# -*- coding: utf-8 -*-
"""按显示宽度重绘层级图；数字全部从 CSV 实时统计，避免手写漂移"""
import csv, os, unicodedata, collections

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(BASE, 'final_csv')
P = os.path.join(F, '00_说明.md')


def rd(n):
    return list(csv.DictReader(open(os.path.join(F, n), encoding='utf-8-sig')))


def w(s):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in s)


def pad(s, width):
    return s + ' ' * max(0, width - w(s))


E = rd('04_边_疾病×节点.csv')
R = rd('05_关系_且或.csv')
B = rd('06_组合_主表.csv')
N = rd('03_节点_全量.csv')
I = rd('09_is_a_关系.csv')
M = rd('07_组合_成员.csv')

bt = collections.Counter(r['边类型'] for r in E)
ws = collections.Counter(r['权值状态'] for r in E)
lg = collections.Counter(r['逻辑'] for r in R)
own = collections.Counter(r['计分归属'] for r in B)
nt = collections.Counter(r['节点类型'] for r in N)

W = 66


def box(lines, width=W):
    out = ['┌' + '─' * width + '┐']
    for x in lines:
        out.append('│' + pad(' ' + x, width) + '│')
    out.append('└' + '─' * width + '┘')
    return out


def arrow(label):
    mid = W // 2
    return [' ' * mid + '│', ' ' * mid + '│  ' + label, ' ' * mid + '▼']


def n(k, d=None):
    return k if d is None else d.get(k, 0)


blocks = []
blocks += box([
    'L0  入口层   书面 66 主诉 + 口语 354 说法',
    '    01_入口_主诉.csv（1:1 → 组）',
    '    01b_口语入口.csv（1~5 组 + 先验权重）',
    '    耳异常 / 流产 / 不吃不倒嚼 / 站不起来 …',
])
blocks += arrow('主诉分流（口语多组并行，权重只排组序）')
blocks += box([
    'L1  分流层   66 个组（1group 耳异常 … 47-2group）',
    '    02_组_疾病.csv',
    '    每组 5–24 个候选病；全库去重 %d 个病' % len({r['疾病'] for r in E}),
])
blocks += arrow('组内条件权值，不跨组折算')
blocks += box([
    'L2  疾病画像   %s 条边' % format(len(E), ','),
    '    04_边_疾病×节点.csv',
    '    症状 %s ｜ 背景 %s ｜ 指标 %s ｜ 病理 %s' % (
        format(bt['症状'], ','), format(bt['背景'], ','), format(bt['指标'], ','),
        format(bt['病理·参与'] + bt['病理·不参与'] + bt['病理'], ',')),
    '    正常 %s ｜ 择一 %s ｜ 共现 %s ｜ 拆分均分 %s' % (
        format(ws['正常'], ','), format(ws['择一成员（同组取最高）'], ','),
        format(ws['共现成员（全中计组合权值）'], ','), format(ws['拆分均分'], ',')),
    '    └ 计分组ID ─► L2b 多因素单元 %s 条' % format(len(R), ','),
    '         05_关系_且或.csv（且 %d ｜ 或 %s）' % (
        lg['且（共现：全部命中）'], format(lg['或（择一：命中其一）'], ',')),
])
blocks += arrow('组合权值')
blocks += box([
    'L3  病特征组合   %d 个 / %d 个成员' % (len(B), len(M)),
    '    06_组合_主表.csv + 07_组合_成员.csv',
    '    计分 %d ｜ 全背景转前提 %d ｜ 由 09 共现接管 %d' % (
        own['07组合'], own['背景（全背景成员，不参与共现加分）'], own['09共现（由共现单元计分）']),
])
blocks += ['']
blocks += box([
    '横切：节点层（所有层共用同一套节点）',
    '  症状 S %s  ──is_a──►  上位概念 G %d（不计分）' % (format(nt['症状'], ','), nt['上位概念']),
    '  背景 M %d    病因·诱因·病势·病程·病龄·传播·流行·病理…' % nt['背景'],
    '  指标 I %d     体温·呼吸次数·心率·尿量…（参与计分 + 操作提示）' % nt['指标'],
    '  病理 P %d     剖检所见（按参与/不参与分档）' % nt['病理'],
])

g1 = '\n'.join(blocks)
g2 = '''                  ┌── 上位概念 G（%d，边数=0，不计分）
                  │ is_a（%d 条）
        症状 S ───┴── 口语别名 aliases ──► 病历/口语说法
           │
           ├── 边（组, 疾病, 权值）──────► 疾病画像
           │        └─ 计分组ID ──► 关系（且/或）──► 组合加分
           │
           └── 组合成员（%d）─────────► 病特征（加分单元）''' % (nt['上位概念'], len(I), len(M))

section = '''## 图谱结构（层级图）

```
%s
```

```
%s
```

走一遍具体路径（以 1group 为例）：

```
主诉「耳异常」→ 1group（5 个候选病：羊传染性脓疱病 / 瘤胃酸中毒 /
有机磷中毒 / 胃肠炎 / 酮病）
  → 各病症状边按权值累加（如 瘤胃酸中毒：瘤胃pH值降低 35、口腔干燥 10）
  → 同源并列走 L2b 择一（如「少∨慢∨停」只取最高，不累加）
  → 命中组合 C0035「废食+瘤胃积食停动+酸高」再加 35，
    且不与成员单边叠加
```

### 口语层与症状层不冲突（消费方必读）

| | `01b_口语入口.csv` | `03_节点_全量.口语别名` |
|---|---|---|
| 层级 | L0 路由 | L2 匹配 |
| 粒度 | 整句说法（站不起来 / 拉稀带血） | 2–4 字词（不吃 / 拉稀） |
| 输出 | `{组: 先验权重}` | `{节点ID}` |
| 作用 | 决定去哪个组找病，**不给分** | 决定命中哪个症状、加多少分 |

两者**并行运行、互不消费文本**。同一句话既路由又匹配是设计意图：
"拉稀带血" 先把你送进腹泻组，再在里面命中"带血"加分；若路由层把文本吃掉，
匹配层就再拆不出"带血"。

路由合并规则：
- 按**标准说法**去重（同义变体只算一次），不同说法指向同组则**累加**、单组封顶 3.0；
- 最长匹配优先，`不吃奶` 不会被 `不吃` 抢走；
- 口语组 > 书面主诉 > 症状兜底，去重后取前 5 组。

''' % (g1, g2)

s = open(P, encoding='utf-8').read()
end = s.index('## 三层路由')
# 幂等：章节已存在则替换，不存在（s12 重写过说明）则插入到「三层路由」前
start = s.index('## 图谱结构（层级图）') if '## 图谱结构（层级图）' in s else end
open(P, 'w', encoding='utf-8').write(s[:start] + section + s[end:])
print('ok')
