# 羊病诊断智能体 · 后端

FastAPI 单体，图谱走 `sheep_d/final_csv` 内存索引，业务数据落 SQLite(WAL)。

## 启动

```bat
:: 项目根目录
start.bat
```

或手动：

```bat
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

首次运行需 `pip install -r requirements.txt`。前端产物在 `web/dist`，由后端同源托管，无需单独起 vite。

其它入口：

```bat
backend\serve.bat               只起后端并挂载 web\dist（缺产物直接报错，不偷偷构建）
backend\serve.bat --port 8080   换端口（--host 同理）
start.bat --test                切测试库 test_sheep.db（读 backend\.env.test 覆盖同名项）
start.bat --dev                 开发模式：前端 5173 热更新 + 后端 8000，各开一个窗口
start.bat --no-build            跳过前端构建，直接用现有 dist
start.bat --check               只做环境自检，不构建不启动
```

> 切换数据库走 `.env.test` 的环境变量覆盖（pydantic-settings 中环境变量优先于 `.env` 文件）。两个库的 `JWT_SECRET` 不同，token 不互通，切库后必须重新登录。`.env.test` 的 `DB_URL` 是绝对路径，换目录要同步改。

> 端口固定 **8000**：本机 frp 转发 8000，页面与 `/v1` 同源，外网只转发这一个端口。改 `--port` 会让 frp 断（除非同步改 frp 配置）；`--dev` 的 5173 仅本机可访问。

> Windows 脚本（`*.bat`）必须按 **GBK(ANSI) + CRLF** 保存：UTF-8 内容在 936 代码页下会被 cmd 拆错行，报一堆“不是内部或外部命令”；LF 换行则会让 `goto :label` 找不到标签。

## 目录

| 路径 | 作用 |
|---|---|
| `app/main.py` | 装配：中间件顺序、异常收敛、静态托管 |
| `app/core/` | 基础设施：错误码、响应、分页、枚举、日志、中间件、守卫 |
| `app/services/` | 用例层：事务边界、权限、跨表编排（不碰 SQL） |
| `app/repositories/` | 数据层：唯一可直接 `select/insert/delete` 的地方 |
| `app/infra/` | 外部依赖：文件存储等 |
| `app/api/` | 路由：只做 HTTP 入参出参转换 |
| `app/diagnosis/engine.py` | 图谱加载、对齐、路由、四类计分单元 |
| `app/diagnosis/pipeline.py` | 状态机：parse → red_flag → route → score → decide → finalize |
| `app/diagnosis/discriminate.py` | 信息增益选追问 |
| `app/diagnosis/output.py` | 八段式（红旗 + 七段）与话术模板 |
| `app/llm/client.py` | OpenAI 兼容语言层，失败自动降级 |
| `migrations/` | Alembic 迁移，最新 `a38eeb07f5c0`（基线 `90247c6dbf2b`） |
| `scripts/check_rules.py` | 代码守卫：分层、行数、裸异常、硬编码 |
| `tests/test_parity.py` | 引擎回归：对齐 + 5,463 个(组,病)计分比对 + 性质断言 |

分层与代码规范见 `docs/ENGINEERING_STANDARDS.md`。

## 回归

```bat
check.bat
```

等价于：

```bat
.venv\Scripts\ruff.exe check app tests scripts
.venv\Scripts\python.exe scripts\check_rules.py
.venv\Scripts\python.exe tests\test_parity.py
```

CI（`.github/workflows/ci.yml`）在每次 push / PR 时自动执行同一组检查，外加空库迁移与前端构建。

当前结果：ruff 0 问题；代码守卫 0 违规；引擎对齐 9/9 一致，5,463 个(组,病)计分与参考实现逐项一致，4,850 项性质断言通过。

## 幂等提交

`POST /v1/save_full_record/` 支持 `Idempotency-Key` 请求头：

- 同一用户 + 同一 key 重复提交 → 返回原记录（`idempotent: true`），不新建；
- 同一 key 但内容不同 → `409 conflict`；
- 不带 key → 保持旧行为。

唯一索引 `(created_by, idempotency_key)` 兜底，多实例并发也只落一条。

## 数据库变更

```bat
.venv\Scripts\alembic.exe revision --autogenerate -m "描述"
.venv\Scripts\alembic.exe upgrade head
```

禁止手改表结构；`create_all()` 仅用于测试环境。

## 环境变量

见 `.env.example`。`LLM_API_KEY` 留空即纯规则模式，主链路不依赖大模型。

## 已实现的接口

认证 4 条、会话 6 条、推理 3 条（含 SSE）、病历 3 条、专家台 10 条、处方 4 条、系统 2 条。
字段命名沿用前端既有契约：**读接口 camelCase，写接口 snake_case**。
