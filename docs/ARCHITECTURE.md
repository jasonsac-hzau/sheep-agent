# 项目架构

> 适用版本：v1.0（2026-12-01）｜ 代码位置：`backend/`、`web/`
> 配套：[工程规范](ENGINEERING_STANDARDS.md)、[技术栈](TECH_STACK.md)、[部署流程](DEPLOYMENT.md)

---

## 1. 总体结构

```
┌──────────────────────────────────────────────────────────────┐
│  浏览器（Vue 3 SPA，7 个页面）                                 │
│  登录 / 智能诊断 / 问诊记录 / 专家工作台 / 病理 / 知识库 / 处方   │
└───────────────┬──────────────────────────────────────────────┘
                │  /v1/*  REST + SSE（同源，Bearer Token）
┌───────────────▼──────────────────────────────────────────────┐
│  FastAPI 单体（uvicorn :8000）                                │
│                                                              │
│  api/            路由：解析入参 → 调 service → 返回            │
│  services/       用例：事务、权限、跨表编排                     │
│  repositories/   数据访问：唯一写 SQL 的层                     │
│  diagnosis/      图谱引擎：对齐 / 路由 / 打分 / 追问 / 红旗      │
│  llm/            语言层：OpenAI 兼容，失败自动降级               │
│  core/           错误码、守卫、日志、中间件、分页                │
└──────┬───────────────────────────────┬───────────────────────┘
       │                               │
┌──────▼──────────┐          ┌─────────▼──────────────┐
│ SQLite (WAL)    │          │ final_csv（只读）        │
│ 用户/会话/轮次   │          │ 1,396 节点 / 17,183 边   │
│ 病历/处置/处方   │          │ 启动时载入内存（~80ms）   │
└─────────────────┘          └────────────────────────┘
```

**一句话**：前端只负责呈现与交互；所有判断在服务端的规则引擎里完成，大模型只负责把结论说成人话。

---

## 2. 分层与依赖方向

```
api/  ──────────►  services/  ──────────►  repositories/  ──────►  models/db
 │                    │                        │
 │                    └──► diagnosis/（纯算法）  └──► SQLAlchemy
 │                    └──► llm/（外部调用）
 └──► core/（异常、守卫、分页、日志）◄── 各层共用
```

| 层 | 职责 | 禁止 |
|---|---|---|
| `api/` | HTTP 入参校验、状态码、SSE 帧格式 | 写 SQL、写业务分支、抛 `HTTPException` |
| `services/` | 事务边界、权限判断、跨表编排 | import `fastapi`、直接 `select()` |
| `repositories/` | 数据进出，过滤下推 SQL | 写业务判断、`commit()` |
| `diagnosis/` | 图谱加载、对齐、打分、追问、红旗 | 依赖 HTTP 或数据库 |
| `core/` | 横切能力：错误、守卫、日志、中间件 | 反向依赖业务层 |

硬约束由 `backend/scripts/check_rules.py` 静态检查，违规即失败。

---

## 3. 目录职责

```
backend/app/
├── main.py              装配：中间件顺序、异常收敛、静态托管
├── config.py            .env → Settings（含生产 fail-fast）
├── db.py / models.py    SQLAlchemy 2.0 + SQLite WAL
├── security.py          PBKDF2 口令 + HMAC JWT（纯标准库）
├── serializers.py       ORM → 契约字典的唯一出口
├── api/                 8 个路由模块（auth/consultations/predict/records/expert/prescriptions/system）
├── core/
│   ├── errors.py        错误码与 AppError 体系
│   ├── handlers.py      AppError / 422 / HTTPException / 500 统一收敛
│   ├── guards.py        CurrentUser / ExpertUser / ensure_owner
│   ├── middleware.py    RequestContext（request_id + 访问日志）、RateLimit
│   ├── logging.py       单行 JSON 日志
│   ├── response.py      PageParam 与错误体
│   ├── context.py       contextvar：request_id / user_id
│   └── enums.py         Role / RunMode / AuditStatus / Stage...
├── repositories/        user / consultation / catalog（病历+处置+处方+反馈+统计）
├── services/            auth / consultation / diagnosis / record / expert / prescription / system
├── diagnosis/
│   ├── engine.py        KB：加载、对齐、路由、四类计分单元
│   ├── pipeline.py      状态机：parse→redflag→route→score→decide→finalize
│   ├── discriminate.py  信息增益选追问
│   ├── redflags.py      5 类烈性病确定性规则
│   └── output.py        八段式 + impression 三档 + 话术模板
├── llm/client.py        OpenAI 兼容调用 + 输出校验 + 降级
└── infra/storage.py     上传文件落盘（可替换对象存储）
```

前端按业务域切分：

```
web/src/
├── features/            auth / shell / diagnosis / records / expert / pathology / knowledge / prescription
├── lib/api/             全站唯一请求出口（client + 各域 api）
├── lib/sse.ts           SSE over fetch，事件类型与后端一一对应
├── components/ui/       MarkdownView / SectionList
└── design/              tokens.css / theme.ts（颜色只走 token）
```

---

## 4. 一次问诊的完整时序

```
用户输入「羊羔拉稀两天，不吃奶，没精神」
   │
   ├─(首次) POST /v1/consultations ─────────► 建会话（惰性建档）
   │
   ├─ POST /v1/predict/stream ──────────────► SSE
   │     1. thinking_start
   │     2. thinking「读取图谱索引…」
   │     3. step_start / tool_call / tool_result × N（parse→redflag→route→score→decide）
   │     4. notice（仅红旗命中时）
   │     5. thinking「生成结论…」→ thinking_end
   │     6. answer_start → answer_delta… → answer_end
   │     7. done {answer, impression, sections, model_status, red_flag}
   │
   └─ 前端渲染：左对话 + 右结论（三档进度 + 候选病 + 八段式）
```

**两条链路，同一个结果结构**：

| 链路 | 触发条件 | 说明 |
|---|---|---|
| agent | `LLM_AGENT=true` 且有 key 且未命中红旗 | 模型调度 9 个工具完成解析/整合/决策 |
| rules | 其余情况（含模型失败回退） | 原状态机 `pipeline.run_rules`，毫秒级 |

`prepare()` 总是先跑一遍规则引擎：它既是**红旗门禁**（命中就不进模型），也是模型失败时的**兜底结果**（用 `copy.deepcopy` 的状态，避免污染 agent 的状态）。

agent 路径的服务端顺序：

1. 模型规划 → 调工具 → 结果回灌 → 再规划，最多 `llm_agent_max_steps`（默认 20）步；
2. 每步实时推 `step_start/tool_call/tool_result/step_end`，不攒批；
3. `submit_turn` 通过校验后组装结果（分数只来自 `KB.rank`）；
4. `llm_polish` 用 `stream=true` 产出 `answer_delta` 真增量；
5. 落 `turns` 表（含 sections / impression / trace），更新会话 `stage/turn_count/state`。

思考过程渲染在 **assistant 气泡内**（`InlineThinking.vue`，参照 harness `ReasoningRow`）：
运行中展开并显示“N 步 · 当前动作…”，结束后自动收起为“N 步 · 总耗时”，点击可再展开。
每轮轨迹随 `turn.trace` 返回，刷新后每条 AI 消息各自还原自己的步骤，不再只有最后一轮。
每次「模型规划」的推理（`reasoning_content`）按 `LLM_TRACE_REASONING` 裁剪后挂在对应步骤上，
前端在该行下方以次要样式显示，能看出“为什么调这个工具”。

### 4.1 agent 的工具面

| 阶段 | 工具 | 后端实现 |
|---|---|---|
| 解析 | `align_symptoms` / `search_nodes` / `confirm_findings` | `KB.align`、节点模糊检索、写状态 |
| 整合 | `get_state` / `check_red_flags` | 状态快照、`redflags.check` |
| 决策 | `list_groups` / `score_candidates` / `suggest_questions` | `KB.route_groups`、`KB.rank`、`discriminate.build` |
| 收尾 | `submit_turn` | 分级校验（stage=1 必须有合法追问；stage=2 必须达阈值） |

模型拿不到分数写入权：`submit_turn` 不接受任何数字，八段与分数全部由引擎生成。

### 4.2 失败与兜底

| 情况 | 行为 |
|---|---|
| 模型网络/HTTP 失败 | 追加 `agent_fallback` 步骤，使用规则结果 |
| 模型连续两轮不调用工具 | 同上 |
| 超过步数上限 | 同上，错误写进 trace |
| 工具参数非法 | 错误回灌，模型自行纠正，不中断 |
| 红旗命中（规则前置） | 不调用模型，直接应急话术 |

> SSE 用纯 ASGI 中间件包装，未使用 `BaseHTTPMiddleware`，避免流被整体缓冲。

---

## 5. 诊断引擎内部流程

```
文本 ──► align ──► redflag ──► route ──► pool ──► score ──► decide ──► finalize
```

| 阶段 | 做什么 | 关键规则 |
|---|---|---|
| **align** | 最长匹配词表（标准名/显示名/别名） | 部位就近消歧；无部位时取 df 最高；否定词在小句内前置判定；命中词自带否定字（不吃/没精神）视为正 |
| **redflag** | 5 类烈性病 + 组合触发 | 病名直击，或「群体发病+高热+死亡」「流产+高热」等组合；命中即终止打分 |
| **route** | 口语入口 → 书面主诉 → 症状兜底 | 症状兜底用 `分数 ×（0.6 + 覆盖率）` 混合排序，避免绝对分跨组不可比 |
| **pool** | 同主诉短语的组构成疾病池 | 池内同源同口径才可比；跨池不比较 |
| **score** | 四类单元累加 | 普通边加权；或组取最高且只计一次；且组全中才计；组合命中后扣回成员边 |
| **decide** | 规则判定，不是模型感觉 | 分差 ≥8 / 覆盖率 ≥0.7 / ≥5 表现且分差 ≥5 → 出结论；否则问 1 个；轮次用尽强制出结论 |
| **finalize** | 八段式 + impression 三档 | stage 0 方向 / 1 候选 / 2 结论；低把握标 low 并写免责 |

**计分防重三条**（数据里没有，但必须实现）：

1. 一个症状只归属一个或组（按权值从高到低占用）；
2. 无部位线索时一个词只落一个节点；
3. 指标与等价症状同时命中只计一次（取高）。

引擎与参考实现的等价性由 `tests/test_parity.py` 保证：9 条病例对齐一致 + 5,463 个(组,病)计分逐项一致 + 4,850 项性质断言。

---

## 6. 数据模型

| 表 | 作用 | 关键字段 |
|---|---|---|
| `users` | 账号 | `username` 唯一、`role`（user/expert/admin）、PBKDF2 口令 |
| `consultations` | 问诊会话 | `session_no`、`run_mode`、`slots_json`（表单）、`state_json`（命中/池/轮次）、`stage` |
| `turns` | 每轮问答 | `sections_json`、`impression_json`、`trace_json` |
| `records` | 病历 | `diagnosis_no`、`symptoms_json`、`media_json`、`confidence` |
| `treatments` | 处置记录 | `record_id`、`plan_content`、`audit_status`（pending/approved/rejected） |
| `prescriptions` | 处方库 | `name`、`content`、两级分类 |
| `feedbacks` | 专家反馈 | `record_id`、`rating`、`comment` |
| `alembic_version` | 迁移版本 | 基线 `90247c6dbf2b` |

关系：`users 1—n consultations 1—n turns`；`consultations 1—n records 1—n treatments`；`treatments n—1 prescriptions`。

JSON 字段（slots/state/sections/impression/trace）存 TEXT，读写集中在 `serializers.py`，避免各处手写 `json.loads`。

---

## 7. 关键设计决策

| 决策 | 选择 | 依据 |
|---|---|---|
| 图谱存储 | CSV + 进程内存，**不迁 Neo4j** | 3.4MB、冷加载 80ms、单次打分 0.09ms；算分是"折叠"语义不是"遍历"语义，Cypher 只能取数 |
| 诊断路径 | 规则引擎为主，**不用向量检索替代** | 向量库会丢或/且语义、答案无出处、不可复现 |
| 大模型 | 只做语言层，可缺省 | 分数只来自 `score`；无 Key 时全链路模板输出，前端标注"规则引擎输出" |
| 流式 | SSE 而非 WebSocket | 单向推送即可；原生 HTTP、易反代、断线重连简单 |
| 业务库 | SQLite + WAL | 单机、写量低；SQLAlchemy 封装，改一行 URL 切 MySQL |
| 前端契约 | 保留既有字段，只重做诊断页 | 改前端契约成本高于后端适配；诊断页逻辑按方案重写 |

---

## 8. 当前差距与扩展点

### 未完成（按优先级）

| # | 项 | 影响 | 建议 |
|---|---|---|---|
| 1 | LLM 未启用 | 话术僵化、口语理解弱 | 配 `LLM_API_KEY`，无需改代码 |
| 2 | 评测集未建 | 准确率无基线 | 86 病 × 5–8 症状合成 500 条 + 真实病历 50 条 |
| 3 | 病理检验无接口 | 页面不可用 | 复用 records 模式加 pathology 表 |
| 4 | 影像上传未接通 | 后端支持、前端未用 | 保存病历时附加 FormData files |
| 5 | 44 个病无组合单元 | 部分病区分度低 | 数据侧补组合 |

### 扩展点

| 要改什么 | 改哪里 | 是否影响其他层 |
|---|---|---|
| 换数据库 | `.env` 的 `DB_URL` + `alembic upgrade` | 否 |
| 换大模型 | `.env` 的 `LLM_BASE_URL/LLM_MODEL` | 否 |
| 加一个诊断工具 | `diagnosis/` 加函数 → `pipeline` 调用 → `/v1/skills` 登记 | 否 |
| 加疾病/改权值 | 改 `sheep_d` 词典或脚本 → 重生成 `final_csv` → 重启 | 否（引擎只读） |
| 换文件存储 | 实现 `infra/storage.py` 同名接口 | 否 |
| 多实例部署 | Redis 限流 + 共享会话存储 | 是（中间件与会话需改造） |
