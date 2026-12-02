# 部署流程

> 形态：**单机部署**。后端 uvicorn 同时提供 API 与前端静态资源，对外只需一个端口。
> 适用于 Windows 10/11、Windows Server；Linux/macOS 命令等价替换。

---

## 1. 环境要求

| 项 | 最低 | 实测 | 说明 |
|---|---|---|---|
| 操作系统 | Windows 10 | Windows 11 | Linux 需把 `.bat` 换成 shell 脚本 |
| Python | 3.12 | 3.13.14 | 需要 `venv` 模块 |
| Node.js | 20.19 / 22.12 | 22.23.4 | **仅首次构建前端需要**，运行期不需要 |
| 内存 | 512MB | — | 图谱常驻约 27MB，其余为 Python 进程 |
| 磁盘 | 200MB | — | 含依赖、前端产物、SQLite |
| 端口 | 8000 | — | 可在启动命令改 |

无需 MySQL、Redis、Nginx（可选反代）、Docker。

---

## 2. 首次部署

### 方式 A：一键（推荐）

```bat
:: 把整个项目目录拷到目标机器，双击
start.bat
```

脚本会依次完成：

1. 不存在 `backend\.venv` → 创建虚拟环境并 `pip install -r requirements.txt`
2. 不存在 `web\dist\index.html` → `npm install && npm run build`
3. 启动 `uvicorn app.main:app --host 0.0.0.0 --port 8000`
4. 自动打开浏览器

### 方式 B：手动（排查问题用）

```bat
:: 1. 后端依赖
cd backend
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
.venv\Scripts\pip.exe install alembic

:: 2. 前端构建
cd ..\web
npm install
npm run build

:: 3. 启动
cd ..\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

首次访问 <http://127.0.0.1:8000>，注册的第一个账号自动成为管理员。

---

## 3. 配置

### 3.1 后端 `backend/.env`

从 `.env.example` 复制。**该文件含密钥，禁止提交到仓库。**

| 变量 | 默认 | 说明 |
|---|---|---|
| `DB_URL` | `sqlite:///…/backend/data/sheep.db` | 绝对路径。**迁移机器时必须改**，或删除该行用默认值 |
| `JWT_SECRET` | 占位值 | 生产必须换成随机串（`python -c "import secrets;print(secrets.token_urlsafe(32))"`） |
| `OPEN_STAGE` | `true` | `true`=登录即可用专家台；生产必须 `false` |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | 任意 OpenAI 兼容地址 |
| `LLM_API_KEY` | 空 | 留空 = 纯规则模式，功能不受影响 |
| `LLM_TRACE_REASONING` | `summary` | 规划推理的留存：`full` 原文(≤400 字) / `summary` 首行 / `off` 不保存 |
| `LLM_MODEL` | `deepseek-chat` | 随服务商调整。建议用**非思考模型**：flash/reasoner 类会先产出推理，首字延迟高 5–10 倍 |
| `LLM_TIMEOUT` | `8` | 超时即降级模板，不阻塞响应 |
| `KB_DIR` | `sheep_d/final_csv` | 图谱目录，一般不用改 |
| `APP_ENV` | `dev` | `prod` 会触发启动校验（见 3.3） |
| `LOG_LEVEL` | `INFO` | 生产建议 `INFO` |
| `RATE_LIMIT_RPM` | `240` | 单 IP 每分钟请求数 |
| `CORS_ORIGINS` | localhost:5173 | 仅前后端分离开发时需要 |

### 3.2 前端 `web/.env.production`

```ini
VITE_API_BASE_URL=
VITE_OPEN_STAGE=false
```

- **`VITE_API_BASE_URL` 必须为空**：空串表示同源（请求 `/v1/...`）。若填了不可达地址，登录会一直转圈。
- 修改后必须重新 `npm run build`，否则不生效。

### 3.3 生产红线

`APP_ENV=prod` 时，启动会强制校验，不满足直接失败：

```
JWT_SECRET 不能是默认值
OPEN_STAGE 必须为 false
```

同时前端 `VITE_OPEN_STAGE=false` 并重新构建，否则菜单仍显示专家入口。

---

## 4. 数据库

### 初始化

首次启动自动 `create_all()` 建表（仅用于空库）。正式环境建议走迁移：

```bat
cd backend
.venv\Scripts\alembic.exe upgrade head
```

基线 `90247c6dbf2b`，当前最新 `a38eeb07f5c0`（病历幂等键）。空库执行后会建出 7 张业务表 + `alembic_version`。

### 变更表结构

```bat
.venv\Scripts\alembic.exe revision --autogenerate -m "add xxx"
:: 人工检查 migrations/versions/ 下新文件，确认没有误删
.venv\Scripts\alembic.exe upgrade head
```

禁止手工 `ALTER TABLE`；禁止修改已应用的迁移文件。

### 现有库打版本（从 create_all 迁过来时）

```bat
.venv\Scripts\alembic.exe stamp head
```

---

## 5. 启动与守护

### 前台启动

```bat
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 后台常驻（Windows，可选）

用 NSSM 注册为服务：

```bat
nssm install SheepAgent "C:\sac\sheep-agent\backend\.venv\Scripts\python.exe" ^
  "-m uvicorn app.main:app --host 0.0.0.0 --port 8000"
nssm set SheepAgent AppDirectory "C:\sac\sheep-agent\backend"
nssm start SheepAgent
```

### 反向代理（可选，需要 HTTPS 时）

Nginx 关键配置：

```nginx
location /v1/predict/stream {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_buffering off;          # SSE 必须关，否则前端收不到增量
    proxy_read_timeout 300s;
    client_max_body_size 10m;
}
location / {
    proxy_pass http://127.0.0.1:8000;
    client_max_body_size 10m;
}
```

---

## 6. 验收清单

部署完成后逐项确认：

```bat
:: 1. 健康检查：status=ok，disease_count=86
curl http://127.0.0.1:8000/v1/readyz

:: 2. 认证：返回 token
curl -X POST http://127.0.0.1:8000/v1/auth/login ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"vet\",\"password\":\"vet123456\"}"

:: 3. 页面：返回 index.html
curl -I http://127.0.0.1:8000/diagnosis
```

浏览器侧：

- [ ] 登录页可打开，注册后能进入 `/diagnosis`
- [ ] 描述症状后，右侧出现候选病与八段式结论
- [ ] 「思考过程」能看到 step/tool 记录
- [ ] 红旗病例（输入「羊瘟，一群发病，死了三只」）出现红色横幅
- [ ] 保存病历成功后，专家台能检索到
- [ ] 专家台可新增处置、审核通过/驳回
- [ ] 知识库页显示图谱规模与 `graph_database=csv-memory`

---

## 7. 备份与恢复

**必须备份三项**：

| 项 | 路径 | 说明 |
|---|---|---|
| 业务库 | `backend/data/sheep.db`（连同 `-wal`、`-shm`） | 用户、会话、病历、处方 |
| 上传文件 | `backend/uploads/` | 病历附件 |
| 配置 | `backend/.env` | 含 JWT 密钥，丢失会导致所有 Token 失效 |

SQLite 在线备份（推荐，避免拷到写一半的文件）：

```bat
.venv\Scripts\python.exe -c "import sqlite3;s=sqlite3.connect('data/sheep.db');d=sqlite3.connect('data/backup.db');s.backup(d);d.close();s.close()"
```

恢复：停服务 → 覆盖 `sheep.db` 与 `uploads/` → 启动 → `readyz` 确认。

---

## 8. 升级流程

> 每次 push 到 `main` 会触发 GitHub Actions（ruff + 分层守卫 + 引擎回归 + 空库迁移 + 前端构建），**CI 未通过不要部署**。

```bat
:: 1. 备份（见第 7 节）
:: 2. 更新代码
:: 3. 后端依赖
cd backend
.venv\Scripts\pip.exe install -r requirements.txt

:: 4. 数据库迁移（没有新迁移会直接跳过）
.venv\Scripts\alembic.exe upgrade head

:: 5. 前端有改动才需要重建
cd ..\web
npm install
npm run build

:: 6. 重启进程，跑验收清单
```

---

## 9. 故障排查

| 现象 | 最可能原因 | 处理 |
|---|---|---|
| 点登录一直转圈 / 无响应 | 构建时 `VITE_API_BASE_URL` 指向不可达地址 | 检查 `web/.env.production` 是否为空，重新 `npm run build` |
| 页面能开，所有接口 404 | 后端未启动或端口不对 | `curl /v1/readyz`；确认 uvicorn 在 8000 |
| `/v1/xxx` 返回 `{"code":"not_found"}` | 路由不存在 | 对照 `README` 的接口清单；属正常兜底 |
| 访问任意前端路径返回 JSON 404 | 访问了 `/v1/*` 下的不存在路径 | 前端路径不带 `/v1` |
| SSE 一次性返回全部内容 | 反向代理开了缓冲 | Nginx `proxy_buffering off`；确认响应头有 `X-Accel-Buffering: no` |
| 启动报「生产环境必须设置 JWT_SECRET」 | `APP_ENV=prod` 但密钥未改 | 换随机密钥，或临时改 `APP_ENV=dev` |
| 启动报「生产环境必须将 OPEN_STAGE 置为 false」 | 同上 | 改 `.env` 后重启 |
| 启动报图谱文件缺失 | `KB_DIR` 路径错 / `final_csv` 未随包 | 确认 `sheep_d/final_csv/` 下 10 个 CSV 齐全 |
| 端口被占用 | 已有实例在跑 | `netstat -ano | findstr :8000` → `taskkill /PID <pid> /F` |
| `database is locked` | 多进程同时写 SQLite | 只保留一个 uvicorn 进程；确认 WAL 已开启 |
| 上传附件 413 | 反代限制 | `client_max_body_size 10m` |
| 大模型不生效 | `LLM_API_KEY` 为空或超时 | 看 `done` 事件里的 `model_status`：`rule`=未配置，`degraded`=调用失败 |

日志排查：所有请求日志为单行 JSON，带 `request_id`；响应头也有 `X-Request-ID`，可直接按该值检索。

```bat
:: 只看 5xx
.venv\Scripts\python.exe -c "import sys,json;[print(l,end='') for l in sys.stdin if '\"status\": 5' in l]"
```

---

## 10. 安全说明

- 生产必须：`APP_ENV=prod`、随机 `JWT_SECRET`、`OPEN_STAGE=false`、前端 `VITE_OPEN_STAGE=false`。
- `.env` 不入库；`backend/data/`、`backend/uploads/` 加入 `.gitignore`。
- 限流为进程内实现，多实例部署需换 Redis（接口已抽象）。
- 系统输出不构成诊断结论，页面与接口均已带免责声明。
