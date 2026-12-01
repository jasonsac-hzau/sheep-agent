# -*- coding: utf-8 -*-
"""S2: 生成单页汇报 HTML（供 html-to-doc 转 docx）—— 单页压缩版"""
import os

ROOT = r'C:\Users\admin\Desktop\sheep_d'
OUT = os.path.join(ROOT, 'program', '_docx_build')
os.makedirs(OUT, exist_ok=True)

DIAG = [
    '疾病 86 × 组 66　｜　节点 1,396',
    '　└─ 边 17,183（每病 × 每节点 一条带权边）',
    '　　　├─ 普通边 6,306　命中即加权值 1–40',
    '　　　└─ 挂组边 10,877 → 组合 95 组（替代成员分）',
    '　├─ 症状 1,038　95 个标准部位 × 705 种性质',
    '　├─ 背景 285　病因·流行·病时·预后·诱因·病程·病龄·病理（不计分）',
    '　├─ 上位概念 37　is_a 121 条，不计分，只做召回',
    '　├─ 指标 25　腹围·尿色·尿量·呼吸·心率等（计分并作提示）',
    '　└─ 病理 11　剖检所见',
]

def diag_html():
    parts = []
    for ln in DIAG:
        s = ln.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        s = s.replace(' ', '&nbsp;')
        parts.append('<p style="font-family:var(--ff-mono);font-size:var(--fs-mono);'
                     'line-height:var(--lh-mono);margin:0;text-align:left;'
                     'text-indent:0">%s</p>' % s)
    return '\n'.join(parts)

HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>羊病诊断知识图谱 · 结构与规范化</title>
<meta name="docx-page-size" content="A4">
<style>
:root {
  --fs-h2: 12.5pt;
  --fs-body: 12pt;
  --fs-table: 9pt;
  --fs-mono: 8pt;
  --fs-title: 17pt;
  --fs-meta: 9.5pt;
  --ff-heading: "SimHei", "黑体", sans-serif;
  --ff-body: "SimSun", "宋体", serif;
  --ff-mono: "NSimSun", "新宋体", monospace;
  --lh-body: 1.15;
  --lh-mono: 1.22;
  --color-primary: #1F4E79;
  --color-text: #222222;
  --color-muted: #5B6770;
  --color-border: #9FB0C4;
  --color-head-bg: #EDF2F8;
  --color-mono-bg: #F6F8FA;
  --spacing-paragraph: 0.18em;
  --spacing-section: 0.2em;
  --page-content-width: 17.6cm;
}
@page { margin: 0.9cm 1.7cm 0.8cm 1.7cm; }
body {
  max-width: var(--page-content-width);
  margin-left: auto;
  margin-right: auto;
  font-family: var(--ff-body);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--color-text);
}
p.doc-title {
  font-family: var(--ff-heading);
  font-size: var(--fs-title);
  font-weight: 700;
  color: var(--color-primary);
  text-align: center;
  text-indent: 0;
  margin: 0 0 0.1em 0;
}
p.doc-meta {
  font-size: var(--fs-meta);
  color: var(--color-muted);
  text-align: center;
  text-indent: 0;
  margin: 0 0 0.5em 0;
}
h2 {
  font-family: var(--ff-heading);
  font-size: var(--fs-h2);
  font-weight: 700;
  color: var(--color-primary);
  text-align: left;
  margin: var(--spacing-section) 0 0.25em 0;
}
p.body {
  font-family: var(--ff-body);
  font-size: var(--fs-body);
  text-align: left;
  text-indent: 2em;
  margin: 0 0 var(--spacing-paragraph) 0;
}
p.flat { text-indent: 0; }
ul, ol { margin: 0.1em 0 0.25em 0; padding-left: 1.5em; }
li {
  font-family: var(--ff-body);
  font-size: var(--fs-body);
  text-align: left;
  margin: 0 0 0.1em 0;
}
table { width: 100%; border-collapse: collapse; margin: 0.2em 0 0.3em 0; }
th {
  font-family: var(--ff-heading);
  font-size: var(--fs-table);
  font-weight: 700;
  color: var(--color-primary);
  background: var(--color-head-bg);
  border: 0.5pt solid var(--color-border);
  padding: 1pt 5pt;
  text-align: left;
}
td {
  font-family: var(--ff-body);
  font-size: var(--fs-table);
  border: 0.5pt solid var(--color-border);
  padding: 1pt 5pt;
  text-align: left;
}
table.diagram {
  border: 0.5pt solid var(--color-border);
  background: var(--color-mono-bg);
  margin: 0.15em 0 0.3em 0;
}
table.diagram td {
  border: none;
  padding: 4pt 6pt;
  background: var(--color-mono-bg);
}
</style>
</head>
<body>
<section role="body">

<p class="doc-title">羊病诊断知识图谱 · 结构与规范化</p>
<p class="doc-meta">2026-11-29　｜　66 组 / 86 病 / 1,396 节点 / 17,183 边</p>

<h2>一、节点结构</h2>
<p class="body"><strong>症状 = 部位 × 性质</strong>，一格一节点；部位本身即诊断信息，故蹄部出血≠鼻腔出血。上位概念层只做召回不计分，故父子不双计。</p>
<table class="diagram"><tbody><tr><td>
@@DIAG@@
</td></tr></tbody></table>

<h2>二、规范化</h2>
<p class="body">在词表层解决，不靠结果层打补丁；改写走词典表，可重跑可回溯。</p>
<table>
<thead><tr><th style="width:14%">动作</th><th style="width:86%">做法与结果</th></tr></thead>
<tbody>
<tr><td>清残尾</td><td>原串"咬（唇V腹肋V股V尾）部"拆出四个假性质、"痒V摩V炎烂痂血红肿"拆出单字"摩"；单字性质 123 → <strong>0</strong>，另有族内归并（溃烂/疮/疡→溃疡）、语义补全（微弱→呼吸浅表）、错位归位（头颈伸直：呼吸→运动）。</td></tr>
<tr><td>并同义</td><td>跨部位同体征 9 组（痉挛、震颤、抽搐、起立困难、弓背、伸腰、倒地、强直、瘫痪）减 203 条重复边；指标 27 → 10。同时守住边界：脓性≠黏脓性、腹围大⇄小、呼吸&gt;20 次⇄60 次、腹式|胸式、部位即信息者，一律不并。</td></tr>
<tr><td>结构约束</td><td>一子一父；别名唯一（327 条，串味 0）；每个择一边必带计分组 ID；父子不同时计分。</td></tr>
</tbody>
</table>
<table>
<thead><tr><th style="width:44%">指标</th><th style="width:28%">规范前</th><th style="width:28%">现在</th></tr></thead>
<tbody>
<tr><td>症状节点 / 单字性质</td><td>1,307 / 123</td><td>1,038 / 0</td></tr>
<tr><td>组合成员对齐率</td><td>81.3%</td><td>100%</td></tr>
<tr><td>上位概念 / is_a 关系</td><td>18 / 108</td><td>37 / 121</td></tr>
<tr><td>语义审查高危项</td><td>313</td><td>0</td></tr>
</tbody>
</table>

<h2>三、且/或计分约束</h2>
<p class="body">普通边无计分组 ID、命中即加权值 1–40；另有 4,208 个多因素单元（或 3,953 / 且 255），核心约束是<strong>一个单元只计一次分</strong>。</p>
<table>
<thead><tr><th style="width:18%">单元</th><th style="width:24%">判定</th><th style="width:26%">计分</th><th style="width:32%">禁止</th></tr></thead>
<tbody>
<tr><td>或（择一）</td><td>组内任一命中</td><td>加组合权值，取最高</td><td>多命中不得累加（少∨慢∨停 报三个不算三份）</td></tr>
<tr><td>且（共现）</td><td>组内全部命中</td><td>加组合权值，仅一次</td><td>缺一因素不得计分</td></tr>
<tr><td>组合</td><td>并存组均命中</td><td>组合分替代成员分</td><td>与成员单边不得叠加</td></tr>
</tbody>
</table>
<p class="body">实现要点：同症状只归一个或组、父子不双计、背景成员不算择一、指标与等义症状取高。</p>

<h2>四、闸门与遗留</h2>
<p class="body">闸门：C01–C20、F01–F13 全通过，引擎 20/20，且/或断言 8,446 项 0 异常。遗留：39 个部位不足 5 节点、df=1 占 54%、缺真实病例评测集。</p>

</section>
</body>
</html>
""".replace("@@DIAG@@", diag_html())

p = os.path.join(OUT, 'report.html')
with open(p, 'w', encoding='utf-8') as f:
    f.write(HTML)
print('written', p, len(HTML))
