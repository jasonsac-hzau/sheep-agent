# 工程规范（后端 + 前端）

> 版本 1.0 ｜ 2026-12-01 ｜ 适用范围：`backend/`、`web/`
> 目的：在功能扩张前把**分层、契约、守卫**固定下来，避免"改一处崩一片"。

---

## 0. 一页速查

| 关注点 | 落地物 | 位置 |
|---|---|---|
| 服务件 | 用例层 `services/*`、数据层 `repositories/*`、基础设施 `infra/*` | `backend/app/` |
| 中间件 | 请求上下文（request_id + 访问日志）、限流、CORS | `app/core/middleware.py` |
| 统一规范 | 错误码、响应体、分页、枚举、日志 | `app/core/{errors,response,enums,logging}.py` |
| 抽象件 | `AppError` 基类、Repository 协议、`PageParam`、守卫、序列化器 | `app/core/`、`app/serializers.py` |
| 代码守卫 | 分层/行数/裸异常/硬编码 静态检查 | `backend/scripts/check_rules.py` |
| 契约守卫 | 参数校验（Pydantic v2）、鉴权守卫、配置 fail-fast | `app/schemas.py`、`app/core/guards.py`、`app/config.py` |

---

## 1. 分层与依赖方向

```
api/          只做 HTTP：解析入参 → 调 service → 返回
  ↓ 只能向下
services/     用例：事务边界、权限、跨表编排；不含 SQL，不 import fastapi
  ↓
repositories/ 唯一可以直接 select()/db.add()/db.delete() 的层
  ↓
models/ + db/
```

跨层共用：`core/`（异常、守卫、分页、日志）、`serializers.py`（ORM → 契约字典）、`infra/`（存储等外部依赖）。

**硬规则（`check_rules.py` 会拦）**

| 规则 | 内容 |
|---|---|
| R1 | 单文件 ≤ 400 行 |
| R2 | 单函数 ≤ 100 行 |
| R3 | `api/` 禁止 import `sqlalchemy`、`..models`、`..db` |
| R4 | `services/` 禁止 import `fastapi` |
| R5 | 仅 `repositories/` 允许出现 `select(` / `db.add(` / `db.delete(` |
| R6 | 禁止 `print(`，统一结构化日志 |
| R7 | `api/` 禁止 `HTTPException`，一律抛领域异常 |
| R8 | 禁止硬编码密钥/口令 |

豁免必须写进 `FILE_EXEMPT` 并附理由；当前仅 1 条：`diagnosis/engine.py`（图谱加载与计分算法，线性流程）。

---

## 2. 错误码与响应契约

**2xx** 直接返回业务数据，不套 envelope（历史契约，改造成本高于收益）。
**非 2xx** 统一：

```json
{ "code": "not_found", "message": "会话不存在", "request_id": "3f2f44ac74dc4529", "details": null }
```

| code | HTTP | 场景 |
|---|---|---|
| `validation_failed` | 422 | 参数校验失败，`details` 给字段级原因 |
| `unauthorized` | 401 | 未登录 / Token 过期 |
| `forbidden` | 403 | 越权访问他人资源 |
| `not_found` | 404 | 资源或接口不存在 |
| `conflict` | 409 | 用户名重复等 |
| `rate_limited` | 429 | 触发限流，返回 `Retry-After` |
| `upstream_error` | 502 | LLM 等上游异常 |
| `internal_error` | 500 | 兜底，日志带堆栈 |

新增错误码必须先在 `core/errors.py` 建类，禁止在业务里拼字符串。

**分页**：`?page=1&size=20` → `{items, total, page, size}`。
例外：`/v1/expert/search` 按前端契约返回数组，已在路由注释标注。

---

## 3. 鉴权与守卫

- 认证：`CurrentUser`；专家级：`ExpertUser`（受 `OPEN_STAGE` 控制）。
- 资源归属：一律用 `ensure_owner(user, owner_id)`，**禁止**各处手写 `x.user_id != user.id`。
- 守卫失败抛 `Unauthorized/Forbidden`，由全局 handler 统一转码。
- 生产环境 `OPEN_STAGE=true` 或默认 `JWT_SECRET` 会**启动即失败**（`config.py` 的 validator）。

---

## 4. 数据与迁移

- 表结构变更**只能**通过 Alembic：`alembic revision --autogenerate -m "xxx"` → 人工复核 → `alembic upgrade head`。
- 基线版本：`migrations/versions/90247c6dbf2b_baseline.py`；现有库已 `stamp head`。
- 禁止手改线上表；`create_all()` 只用于测试。
- 查询纪律：过滤条件下推 SQL，禁止全表捞出后在应用层过滤；列表接口必须分页。

---

## 5. 日志与可观测

单行 JSON，固定字段：`ts / level / event / request_id / user_id?`。

- 每个请求注入 `X-Request-ID`（客户端可传，服务端兜底生成），响应头回传。
- 访问日志由中间件统一打印（`uvicorn.access` 已关闭），含 `method/path/status/cost_ms`。
- 禁止记录病历原文、口令、Token；LLM 输入输出只在 debug 级别采样。
- 5xx 一律 `log_event(..., level=ERROR)` 并带堆栈。

---

## 6. 配置

- 全部走 `pydantic-settings` + `.env`，禁止在代码里读 `os.environ`。
- 三套环境：`APP_ENV=dev|test|prod`；生产强制校验 `JWT_SECRET` 与 `OPEN_STAGE`。
- 新增配置必须同步 `.env.example`，并在 `技术选型决策.md` 记录默认值与影响面。

---

## 7. 行数与复杂度

| 对象 | 上限 | 说明 |
|---|---|---|
| 单文件 | 400 行 | 超过按领域拆分 |
| 单函数 | 100 行 | 超过抽子函数；状态机允许拆成 `_parse/_route/_decide/_finish` |
| 嵌套 | 3 层 | 超过用早返回 |
| 参数 | 5 个 | 超过用 DTO（Pydantic） |
| 圈复杂度 | 10 | 评审时人工判断，CI 后续接 radon |

**不追求"短"，追求"一次只做一件事"。** 算法密集文件可豁免，但必须登记理由。

---

## 8. 测试

| 层 | 范围 | 现状 |
|---|---|---|
| 单元 | 计分、对齐、判定阈值 | `tests/test_parity.py`：9 条病例 + 5,463 个(组,病)计分比对 + 4,850 项性质断言 |
| 接口 | 鉴权、错误码、SSE 事件序列 | 待补（当前用 curl 冒烟） |
| 契约 | 前后端字段一致性 | 待补（可用 OpenAPI 快照） |

提交前必须跑：`check_rules.py` + `test_parity.py`。

---

## 9. 前端约定

- 请求唯一出口 `lib/api/*`，组件内禁止直接 `fetch`。
- 错误统一走 `ApiError`（含 `status/code`），401 由 `client.ts` 统一跳登录。
- 颜色只走 `design/tokens.css` 变量；Tailwind 只用于布局与间距。
- 单文件 ≤ 400 行（`ExpertView.vue` 已从 875 行拆为 **88 行编排层 + 6 个组件 + 4 个 composable**，最大组件 183 行，可作拆分范本）。
- 状态机放 composable（`useConsultation.ts`），组件只渲染。

---

## 10. 评审清单（PR 必过）

- [ ] 新增接口有 Pydantic 入参模型与稳定错误码
- [ ] 路由函数 ≤ 20 行，无业务分支
- [ ] 权限判断走守卫，无手写 role/owner 比较
- [ ] 列表接口分页，过滤下推 SQL
- [ ] 表结构变更带 Alembic 迁移
- [ ] 日志无敏感信息，异常不吞
- [ ] `check_rules.py` 与 `test_parity.py` 均通过

---

## 11. 已落地与待补

**已落地**：CI 流水线（`.github/workflows/ci.yml`：ruff + 守卫 + 引擎回归 + 空库迁移 + 前端构建）、保存病历幂等键（`Idempotency-Key` + 唯一索引）。

| 待补项 | 影响 | 建议 |
|---|---|---|
| 分布式限流 | 多实例失效 | 换 Redis 令牌桶，接口不变 |
| OpenAPI 契约测试 | 前后端字段漂移 | 快照比对 |
| 覆盖率门槛 | 无量化 | pytest-cov ≥ 70% |

---

## 12. 文档规范

- `docs/` 下的技术文档统一使用**大写英文文件名**，下划线分词：`ARCHITECTURE.md`、`TECH_STACK.md`、`DEPLOYMENT.md`、`ENGINEERING_STANDARDS.md`。
- 标题与正文保持中文；文件名只做规范化，不翻译内容。
- 新文档必须同时更新 `README.md` 的文档索引，避免"文件存在但没人找得到"。
- 跨文档引用用相对路径（同目录直接写文件名），禁止写死绝对路径。
- 参考外部实现统一放 `docs/REFERENCE_SOURCE.md`：注明仓库、提交号、文件路径、许可证，单段摘录不超过 80 行。
- 历史归档目录（`sheep_d/_archive`、`sheep_d/docs`）保持原名，不做追溯改名，避免破坏既有引用。

---

## 13. Agent 与工具层（`app/agent/`）

- **工具只做搬运**：工具是引擎能力的薄封装，不得在工具内部写业务判断或分数修正。
- **分数唯一来源**：分数、分级、追问增益只能来自 `KB.rank` / `discriminate.build`；
  `submit_turn` 不接受任何数字参数。
- **写操作唯一**：只有 `confirm_findings` 改状态，且节点 ID 必须存在于图谱，
  非法 ID 一律返回错误让模型纠正，不静默丢弃。
- **红旗不可协商**：规则前置判定命中即终止，模型无权推翻；`submit_turn` 在红旗态强制 `stage=2`。
- **必须可降级**：`LLM_AGENT=off` 或模型故障时，行为必须与 `pipeline.run_rules` 完全一致；
  这是上线红线，任何 agent 改动都要验证降级路径。
- **一步一痕**：每次模型调用与每次工具调用都要落 trace（`action/summary/duration_ms/status`），
  便于前端展示与事后审计。
- **新增工具三件套**：`schemas.py` 的 JSON Schema + `tools.py` 的实现 + `tests/test_agent_tools.py`
  的契约用例，缺一不予合并。
