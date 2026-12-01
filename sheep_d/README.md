# 羊病诊断知识图谱

面向羊病诊断智能体的知识库：把症状、背景、指标、病理规范成节点，把疾病画像建成带权边，再折叠成"或/且/组合"计分单元。

**当前规模（2026-11-30）**：66 组 / 86 病 / 1,396 节点 / 17,183 边 / 4,208 计分规则 / 95 组合。

---

## 目录职责

| 目录 | 内容 | 能否修改 |
|---|---|---|
| 根目录 4 个 CSV | `zlfz_*`（症状权值）、`fzname_*`（组内病种）、`start.csv`（主诉）、`羊病元数据_最终版.csv`（背景/病理） | **只读输入**，脚本按根目录读取，勿移动改名 |
| `羊病知识图谱_疾病画像.md` | 618KB 画像素材（新增边的候选来源，需文献核实后才入库） | 只读 |
| `program/` | 构建与审查脚本、各类词典 | 改脚本要重跑全链路验证 |
| `kb_v3/` | 知识库工作区：01–09 核心表 + 词表 + 修改日志 | 产物不手改，改词表或脚本后重生成 |
| `final_csv/` | 交付包（10 个文件，含数据字典） | **只读产物**，由 s12 生成 |
| `engine/` | 规则引擎（对齐、打分、追问），只读 final_csv | 可改，需过 20 项回归 |
| `docs/` | 方案与汇报（接入方案、LLM 方案、存储决策、一页纸） | 可改 |
| `deliverables/` | 对外交付物（Word 一页纸、PPT 工程） | 可改 |
| `_archive/` | 历史版本、阶段报告、备份 | 只增不删 |

---

## 构建顺序

```bash
cd program
python s14_build_alias.py   # 生成口语别名与口语入口（s4 依赖）
python s4_nodes.py          # 建图：节点 + 边 + 关系 + 上位概念
python s5_combo.py          # 特征组合与成员对齐
python s7_layers.py         # 分层表（入口、组成员）
python s16_complaint.py     # 口语入口（说法 → 组）
python s12_export.py        # 导出 final_csv
python s13_redraw_diagram.py # 重绘说明文档里的结构图（可选）
```

## 校验

```bash
python program/s5_check.py        # 结构校验 C01–C20（19 通过 + 1 提示为正常）
python program/s11_final_check.py # 交付终检 F01–F13
python program/s9_audit.py        # 语义审查 N/E/R/C/D
python program/s9b_audit.py       # 深层审查 X1–X7
python engine/run_cases.py        # 引擎回归（20 项断言 + 8,446 项且/或性质断言）
```

---

## 三条约定

1. **只改真相层**：修正数据改词典或脚本，重跑生成；不手改 `kb_v3` 产物与 `final_csv`。
2. **词表是构建输入**：`kb_v3` 下的 `S2b_/S2c_/S3b_/S4_/S8_/元数据_*/待审核_*` 被脚本读取，删了会构建失败。
3. **改动留痕**：任何口径变更写进 `kb_v3/修改日志.md`，含依据与影响面。

---

## 文档索引

| 文档 | 内容 |
|---|---|
| `final_csv/00_说明.md` | 数据字典、计分规则、消费方注意事项（**先读这个**） |
| `docs/智能体接入方案.md` | 图谱如何接智能体：对齐、检索、追问、关系利用 |
| `docs/LLM智能体项目方案.md` | LLM 主诊架构 v2：9 个工具、效率设计、评测与里程碑 |
| `docs/图谱存储与Neo4j决策.md` | 为什么不迁 Neo4j，以及真要迁时的最小方案 |
| `docs/图谱构建进展汇报_一页纸.md` | 结构与规范化的一页纸汇报（Word 版在 `deliverables/`） |
| `kb_v3/修改日志.md` | 全部变更记录（按时间倒序） |

---

## 归档

历史版本与阶段报告在 `_archive/`，索引见 `_archive/ARCHIVE_INDEX.md`。
整体备份：`_archive/backups/workspace_20261130_before_restructure.tar.gz`（重构前快照，可整体还原）。
