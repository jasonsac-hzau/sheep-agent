# 技术栈

> 版本为 2026-12-01 实测值（`backend/.venv` 与 `web/node_modules`）。
> 选型决策的完整推演见 [`sheep_d/docs/技术选型决策.md`](../sheep_d/docs/技术选型决策.md)。

---

## 1. 清单

### 后端

| 组件 | 技术 | 实测版本 | 用途 |
|---|---|---|---|
| 语言 | Python | 3.13.14 | 复用已验证的图谱引擎（纯标准库实现） |
| Web 框架 | FastAPI | 0.165.0 | REST + SSE，Pydantic 原生校验 |
| ASGI 服务器 | Uvicorn | 0.55.0 | 单进程部署，`--workers` 可扩 |
| 数据校验 | Pydantic | 2.14.4 | 入参/出参模型，422 字段级报错 |
| 配置 | pydantic-settings | 随 Pydantic | `.env` 加载 + 生产 fail-fast |
| ORM | SQLAlchemy | 2.1.9 | 2.0 声明式，同步 Session |
| 迁移 | Alembic | 1.20.1 | 基线 `90247c6dbf2b` |
| 数据库 | SQLite（WAL） | Python 内置 | 单机业务库；改 URL 可切 MySQL/PG |
| HTTP 客户端 | httpx | 0.29.0 | 调 OpenAI 兼容接口，异步 + 超时 |
| 表单解析 | python-multipart | ≥0.0.9 | `save_full_record` 的 multipart |
| 口令 | `hashlib.pbkdf2_hmac` | 标准库 | 12 万轮 SHA-256，避开 Windows 上 bcrypt 编译问题 |
| JWT | `hmac` + `base64` | 标准库 | HS256 自签，避开 python-jose 依赖 |
| 日志 | `logging` + 自写 JSON Formatter | 标准库 | 单行 JSON，带 request_id |

### 前端

| 组件 | 技术 | 版本 | 用途 |
|---|---|---|---|
| 框架 | Vue | 3.5.29 | `<script setup>` 组合式 API |
| 构建 | Vite | 7.3.1 | 开发热更新 + 生产构建 |
| 路由 | Vue Router | 5.0.3 | history 模式，7 个页面 |
| 状态 | Pinia | 3.0.4 | 主题与登录态（业务状态在 composable） |
| UI 库 | Naive UI | 2.45.3 | 按需自动导入，主题可覆盖 |
| 样式 | Tailwind CSS | 4.3.5 | 只用于布局/间距，颜色走 CSS 变量 |
| 图标 | @vicons/ionicons5 | 0.13 | 统一图标源 |
| HTTP | axios | 1.13.6 | 仅部分场景；主链路用 fetch 封装 |
| Markdown | markdown-it | 14.3.3 | 结论段落渲染 |
| 运行时 | Node.js | 22.23.4 | 构建期；运行期不需要 |

### 基础设施

| 项 | 选择 | 说明 |
|---|---|---|
| 进程模型 | 单进程 uvicorn | 图谱常驻 27MB，多 worker 会各自加载一份（可接受） |
| 静态托管 | FastAPI 直接托管 `web/dist` | 同源，无跨域、无反代也能跑 |
| 文件存储 | 本地 `backend/uploads` | 接口在 `infra/storage.py`，可换对象存储 |
| 系统要求 | Windows 10/11（Linux/macOS 通用） | 无外部中间件依赖 |

---

## 2. 为什么这样选

| 决策点 | 结论 | 一句话理由 |
|---|---|---|
| 后端语言 | Python | 已通过 8,446 项断言的计分引擎是 Python，重写成本 1–2 周且要重验 |
| Web 框架 | FastAPI | SSE 原生、Pydantic 校验、OpenAPI 自动生成；与前端 `/v1` 契约一致 |
| 图谱存储 | CSV + 内存 | 3.4MB 数据，冷加载 80ms、单次打分 0.09ms；Neo4j 网络往返反而更慢 |
| 检索方式 | 规则引擎，非向量库 | 或/且/组合是"折叠"语义，向量相似度表达不了；且答案必须可解释、可复现 |
| 大模型 | 只做语言层 | 分数只来自引擎；模型不可用时全链路仍能跑 |
| 流式协议 | SSE | 单向推送足够；比 WebSocket 易部署、易排查 |
| 业务库 | SQLite | 单机、写量低；SQLAlchemy 抽象后切库只改一行 |
| 前端 UI | Naive UI | 表格/表单/弹窗密度适合工作台；按需引入后 gzip 188KB |

---

## 3. 明确不采用

| 方案 | 不采用原因 |
|---|---|
| NestJS / Node 全栈 | 需重写计分引擎与 8,446 项断言，收益仅"同语言" |
| Neo4j / 图数据库 | 算分逻辑进不了 Cypher，最终变成更慢的 KV；双源真相会漂移 |
| 向量库（FAISS/Milvus） | 丢失或/且语义，同一句话可能重复计分，答案无出处 |
| MySQL / PostgreSQL | 单机演示无必要；保留一行 URL 切换能力 |
| Docker Compose | 现场交付以"双击即用"为先；容器化留到多机部署 |
| Celery / Redis | 当前无异步任务与分布式需求；限流先用进程内实现 |
| WebSocket | 无双向需求，SSE 更轻 |
| Element Plus | 已从仓库移除，统一用 Naive UI |
| passlib / python-jose | Windows 上编译与版本兼容问题多，改用标准库 |

---

## 4. 依赖清单

后端（`backend/requirements.txt`）：

```
fastapi>=0.115
uvicorn[standard]>=0.32
sqlalchemy>=2.0
pydantic-settings>=2.5
httpx>=0.27
python-multipart>=0.0.9
```

> Alembic 用于迁移，已安装但未列入运行依赖；部署时如执行迁移需 `pip install alembic`。

前端（`web/package.json`）核心依赖见第 1 节；`engines` 要求 Node `^20.19.0 || >=22.12.0`。

---

## 5. 升级注意

1. **锁小版本**：FastAPI/Starlette 的中间件与 SSE 行为在 minor 版本有过变化，升级后必须跑 `backend\check.bat` 与 SSE 冒烟。
2. **Pydantic 大版本**：v2 → v3 会改校验行为，升级需全量回归入参错误码。
3. **Vue Router 5 / Vite 7**：已是较新主版本，升级前先确认 Naive UI 兼容矩阵。
4. **SQLite**：`PRAGMA journal_mode=WAL` 在 `db.py` 统一设置，换库时需同步调整连接参数。
5. **禁止**在业务代码里直接读 `os.environ`，统一走 `config.Settings`。
