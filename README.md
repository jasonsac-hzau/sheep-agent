# 羊病诊断智能体

面向养殖户与基层兽医的羊病辅助诊断系统：用户用大白话描述羊的情况，系统在 3 轮内给出 1–3 个候选病、判断依据与下一步处置，命中烈性病时直接转入应急处置流程。

> **不是确诊工具。** 输出是概率排序与依据，确诊需结合现场检查与实验室检测。

---

## 当前状态

| 模块 | 状态 | 说明 |
|---|---|---|
| 知识图谱 | ✅ 已交付 | 66 组 / 86 病 / 1,396 节点 / 17,183 边 / 4,208 计分规则 |
| 诊断引擎 | ✅ 已验证 | 对齐、路由、池内打分、追问、红旗拦截；4,850 项断言通过 |
| 后端 API | ✅ 可用 | 28 条路径 / 33 个方法，SSE 流式问诊 |
| 前端 | ✅ 可用 | 7 个页面，诊断页已按后端方案重做 |
| 数据库 | ✅ 可用 | SQLite + WAL，Alembic 迁移基线已打版本 |
| 部署 | ✅ 可用 | `start.bat` 一键启动，后端同源托管前端产物 |
| CI | ✅ 已接入 | GitHub Actions：ruff + 分层守卫 + 引擎回归 + 空库迁移 + 前端构建 |
| 决策链路 | ✅ 多轮工具循环 | 模型调度 9 个工具完成解析/整合/决策；失败自动回退规则引擎 |
| 流式 | ✅ 真增量 | 模型 token 直推，首字约 0.5s（deepseek-chat）/ 4–6s（flash）；校验失败回退模板 |
| 幂等 | ✅ 已接入 | 保存病历带 `Idempotency-Key`，重复提交只落一条 |
| 大模型 | ⚠️ 未启用 | 缺 API Key，当前为规则引擎输出 |
| 评测集 | ⚠️ 未建 | 准确率暂无基线 |
| 病理检验 | ⚠️ 无后端 | 前端页面已如实提示不保存 |
| 影像上传 | ⚠️ 未接通 | 后端支持，前端保存病历未带文件 |

详细差距与优先级见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) 第 8 节。

---

## 快速开始

### 环境要求

- Windows 10/11（Linux/macOS 同理，命令替换即可）
- Python 3.12+（实测 3.13.14）
- Node.js 20.19+ 或 22.12+（仅首次构建前端需要）

### 一键启动

```bat
:: 项目根目录
start.bat
```

首次运行会自动创建虚拟环境、安装依赖、构建前端；之后每次启动都会重建 `web\dist` 再托管，浏览器在 `/v1/readyz` 就绪后自动打开。

**端口固定 8000**：前端页面与 `/v1` 接口同源，本机 frp 只需转发 8000 一个端口。需要热更新调试时用 `start.bat --dev`（前端 5173，仅本机可访问，不走 frp）。

```bat
start.bat              一键启动（构建 dist + 后端 8000 托管，生产库 sheep.db）
start.bat --test       切到测试库 test_sheep.db（读 backend\.env.test 覆盖项）
start.bat --no-build   跳过构建，用现有 dist
start.bat --check      只做环境自检
backend\serve.bat      只起挂载服务，不构建
```

### 首次使用

1. 打开首页会跳转登录页，点「还没有账号？立即注册」。
2. **第一个注册的账号自动成为管理员**（`role=admin`），可使用专家工作台。
3. 登录后进入「智能诊断」，直接描述症状，例如：
   > 羊羔拉稀两天了，不吃奶，没精神
4. 信息不足时系统只问一个最关键的问题；回答「有 / 没有 / 不确定」即可。
5. 出现候选病后可「保存病历」，到「专家工作台」复核与开处置。

### 手动启动（排查用）

```bat
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

前端开发模式（热更新）：

```bat
cd web
npm run dev
```

---

## 目录结构

```
sheep-agent/
├── backend/                 后端（FastAPI）
│   ├── app/
│   │   ├── api/             路由：只做 HTTP 转换
│   │   ├── services/        用例：事务、权限、编排
│   │   ├── repositories/    数据访问：唯一写 SQL 的层
│   │   ├── diagnosis/       图谱引擎与诊断状态机
│   │   ├── core/            错误码、守卫、日志、中间件
│   │   ├── infra/           文件存储等外部依赖
│   │   └── llm/             大模型语言层（可降级）
│   ├── migrations/          Alembic 迁移
│   ├── scripts/check_rules.py  代码守卫
│   ├── tests/test_parity.py    引擎回归
│   └── data/sheep.db        SQLite 业务库（运行时生成）
├── web/                     前端（Vue 3 + Vite）
│   └── src/features/        按业务域切分：auth/diagnosis/records/expert/...
├── sheep_d/                 知识图谱与方案文档（只读）
│   ├── final_csv/           图谱交付包（10 个 CSV）
│   ├── engine/              参考实现（回归基准）
│   └── docs/                图谱与智能体方案
├── docs/                    工程文档（架构/技术栈/部署/规范）
└── start.bat                一键启动
```

---

## 常用命令

| 目的 | 命令 |
|---|---|
| 启动 | `start.bat` |
| 代码守卫 + 引擎回归 | `backend\check.bat` |
| 仅代码守卫 | `backend\.venv\Scripts\python.exe backend\scripts\check_rules.py` |
| 仅引擎回归 | `backend\.venv\Scripts\python.exe backend\tests\test_parity.py` |
| 数据库迁移 | `cd backend && .venv\Scripts\alembic.exe upgrade head` |
| 模型链路回归 | `cd backend && python tests/test_llm_transport.py`（模拟供应商，不需要密钥） |
| 病历接口回归 | `cd backend && python tests/test_records.py`（激活虚拟环境） |
| 病历检索微基准 | `cd backend && python scripts/benchmark_record_search.py`（合成数据、内存 SQLite） |
| 专家工作台请求回归 | `cd web && npm test`（使用模拟 HTTP 响应） |
| 前端构建 | `cd web && npm run build` |

---

### 模型请求与降级

- 模型输入中的结构化字段使用紧凑 JSON 编码，不改字段和原文。模型工具规划在同一轮内复用 HTTP 客户端。规划失败时直接使用已生成的规则模板并标记 `degraded`，本轮不再请求模型润色。
- 流式润色仅在尚未输出可见内容、且出现连接或超时类错误、异常断流或 HTTP 408/500/502/503/504 时重试一次。鉴权、限流和响应格式错误不立即重试。
- 供应商流需要 `finish_reason=stop` 或 `[DONE]` 正常收尾；截断或校验失败时最终结果回退为模板。以 `done` 事件为准，不把临时增量当作已校验结论。
- 离线回归检验的是请求、降级和输出协议，不代表模型临床准确率有变化。

### 病历接口约定

- `/v1/expert/search` 按最新一条反馈的评分筛选，再按病历 ID 倒序取前 `limit` 条。空评分对应未评；`treatmentCount` 返回实际处置条数。
- `/v1/save_full_record/` 的 `sessionId` 留空或 0 表示独立保存；关联会话时须有访问权。幂等键最长 64 字符，超长返回 422，不再截断。
- 同一用户重试保存请复用 `Idempotency-Key`。新保存的请求会校验附件内容摘要，旧记录仍按原文件名和大小兼容重放。相同键提交不同内容返回 409。

## 文档索引

| 文档 | 内容 |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 分层、模块职责、问诊时序、数据模型、设计决策、扩展点 |
| [`docs/TECH_STACK.md`](docs/TECH_STACK.md) | 版本清单、选型理由、明确不采用的方案 |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | 安装、配置、启动、迁移、验收清单、故障排查、上线红线 |
| [`docs/ENGINEERING_STANDARDS.md`](docs/ENGINEERING_STANDARDS.md) | 分层规则、错误码、行数上限、评审清单、代码守卫 |
| [`docs/REFERENCE_SOURCE.md`](docs/REFERENCE_SOURCE.md) | 参考过的开源实现摘录：SSE 解析、增量翻译、空闲超时、重试边界 |
| [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) | 已发现但暂不修复的问题清单（按严重度） |
| [`docs/KG_CLINICAL_TOOLS.md`](docs/KG_CLINICAL_TOOLS.md) | 面向知识图谱的兽医临床工具建议、优先级与验收指标 |
| [`sheep_d/docs/技术选型决策.md`](sheep_d/docs/技术选型决策.md) | 选型决策记录与实施中修掉的问题 |
| [`sheep_d/docs/智能体接入方案.md`](sheep_d/docs/智能体接入方案.md) | 图谱如何接智能体（对齐/检索/追问/关系利用） |
| [`sheep_d/docs/LLM智能体项目方案.md`](sheep_d/docs/LLM智能体项目方案.md) | 9 个工具、效率设计、评测口径 |
| [`sheep_d/final_csv/00_说明.md`](sheep_d/final_csv/00_说明.md) | 图谱数据字典与计分规则（消费方必读） |

---

## 技术栈一览

后端 FastAPI + SQLAlchemy + SQLite(WAL) ｜ 前端 Vue 3 + Vite + Naive UI ｜ 图谱 CSV + 进程内存 ｜ LLM 走 OpenAI 兼容协议（可缺省）。
完整版本与理由见 [`docs/TECH_STACK.md`](docs/TECH_STACK.md)。

---

## 工具规划推理模型（可选）

规则引擎负责红旗、评分与约束；规划模型负责整理已有输入和选择受控工具，润色模型负责把规则结果转为结构化说明。若部署的供应商为 DeepSeek 官方 API，可只给规划阶段配置 `LLM_AGENT_MODEL=deepseek-v4-pro`、`LLM_AGENT_REASONING_EFFORT=high`，按服务预算设置 `LLM_AGENT_MAX_TOKENS=4096`、`LLM_TIMEOUT=45`。不开启时保留原来的配置；不改变任何病种规则、图谱或既有润色模型。思考模式的原文仅临时用于同轮工具协议，不写入病历和 SSE。

- 离线检查评分器与 8 个虚构证据题：`python backend/scripts/eval_planner_reasoning.py`。
- 已授权且有可用额度时，可用 `--live --take 4` 同题对照 Flash（非思考）和 V4 Pro（high）。脚本仅发送固定的虚构证据卡，实际调用可能产生费用；提供 `LLM_API_KEY` 环境变量即可，不读取病历、`.env` 或图谱。看正答与证据同时判对的条数、时延及总 token。小样本不是临床子集，不能据此声称诊断准确率；默认不发请求。
- 模型名称和工具对话方式以 [DeepSeek API 文档](https://api-docs.deepseek.com/guides/thinking_mode/) 为准；其他兼容网关不自动套用 DeepSeek 专属字段。

---

## 边界与免责

- 覆盖 86 个病，超出范围会明确返回「图谱无匹配，建议送检」，不硬猜。
- 不含用药剂量；任何用药须由执业兽医开具。
- 涉及布病、口疮、炭疽时单列人员防护。
- 小反刍兽疫、羊痘、口蹄疫、炭疽、布病命中即转应急处置，不走打分。
