# AGENTS.md —— apps/web（兽医工作台前端）

> 仓库级约定见根 `AGENTS.md`；本文件只写前端特有内容。

## 定位

Vue 3 + `<script setup lang="ts">` SPA，调用 `apps/backend` 的 `/v1` 接口。
开发期由 Vite proxy 转发 `/v1`、`/uploads` 到 `127.0.0.1:8000`。

## 命令

```sh
npm install         # Node 20.19+ 或 22.12+
npm run dev         # Vite dev server，5173，host 0.0.0.0
npm run build       # 生产构建 → dist/
npm run preview     # 预览构建产物
npm run lint        # oxlint --fix + eslint --fix（会改文件，没有只检查模式）
npm run format      # prettier --write src/
```

## 技术栈与分层

| 层 | 内容 | 约定 |
|---|---|---|
| `design/` | `tokens.css`（CSS 变量）、`tokens.ts`（JS 镜像）、`theme.ts`（Naive themeOverrides）、`useTheme.ts` | **颜色只许走 token**；组件里不要再写十六进制色值 |
| `lib/api/` | `client.ts`（fetch 封装）、`auth.ts`、`consultation.ts`、`expert.ts`、`prescription.ts` | 全站唯一请求出口；业务模块只 import 各自的 api 文件，不直接 fetch |
| `lib/sse.ts` | `predictStream`（SSE over fetch） | 事件类型与后端一一对应，回调名不要改 |
| `components/ui/` | `MarkdownView.vue`、`SectionList.vue` | 跨 feature 复用的无业务组件 |
| `features/` | `auth` `shell` `diagnosis` `records` `expert` `prescription` `pathology` `knowledge` | **按业务域切分**，每个 feature 自带 `components/` 与组合式函数 |

UI 库是 **Naive UI**（按需自动导入，见 `vite.config.js` 的 `NaiveUiResolver`）。
样式工具是 **Tailwind v4**，但**只用于布局/间距**；颜色一律用 CSS 变量。

> ⚠️ 已从本仓库移除 **Element Plus**（阶段 6）。不要再引入 `el-*` 组件或 `ElMessage` 等 API。

## 路由（`src/router/index.js`）

| Path | 组件 | 说明 |
|---|---|---|
| `/login` | `features/auth/LoginView.vue` | 登录 / 注册 |
| `/diagnosis` | `features/diagnosis/DiagnosisView.vue` | **默认首页**，智能诊断（唯一保留的问诊路由） |
| `/records` | `features/records/RecordsView.vue` | 问诊记录 + 回放 |
| `/expert` | `features/expert/ExpertView.vue` | 专家工作台（`requiresExpert`） |
| `/pathology` | `features/pathology/PathologyView.vue` | 病理检验录入（**后端暂无存储接口**） |
| `/knowledge` | `features/knowledge/KnowledgeView.vue` | 知识库（展示 `/v1/skills` 真实数据 + `/v1/readyz` 状态） |
| `/prescriptions` | `features/prescription/PrescriptionView.vue` | 处方库 CRUD |

**旧路径全部 redirect**：`/smart-diagnosis`、`/smart-diagnosis-v2` → `/diagnosis`；`/consultation-records` → `/records`；
`/expert-diagnosis` → `/expert`；`/pathology-entry` → `/pathology`；`/knowledge-base` → `/knowledge`；`/prescription` → `/prescriptions`。

## 鉴权与开关

- Token 存 localStorage（key `sheepnew_token`），读写用 `lib/api/client.ts` 的 `getToken` / `saveAuth` / `clearAuth`。
- `router.beforeEach`：未登录且有 `requiresAuth` → `/login`（带 redirect）。
- `requiresExpert` 路由仅在 `OPEN_STAGE === false` 时校验角色；非 expert/admin 退回 `/diagnosis`。
- **`src/config.js` 的 `OPEN_STAGE` 与后端 `config/app.yaml` 的 `auth.open_stage` 必须同步**。前端默认 `false`（fail-closed）。

## 智能诊断页的数据流

`features/diagnosis/useConsultation.ts` 是唯一状态机（会话 id、消息、思考轨迹、impression、七段式）：

1. `SessionForm` 提交 → `consultApi.create` → `onCreated()` → 首轮 `runStream('')`
2. `predictStream` 推事件 → 更新 `thinking` / `traceSteps` / `reasoning` / 消息文本
3. `done` 事件带 `impression`（三档：stage 0 方向级 / 1 候选级 / 2 结论级）与 `sections`（七段式）
4. 只有 `stage === 2` 才允许 `saveRecord()`（`canSave` 计算属性）

> ⚠️ **改消息内容必须走 `messages.value[idx]`，不要持有原始对象**。
> `pushAi()` 返回的是索引而非对象——直接改原始对象不会触发响应式更新（曾因此出现"气泡空白但右侧正常"的 bug）。

## API 层的一个坑

专家接口**读写命名不一致**：读接口返回 camelCase（`sheepId`、`planContent`），写接口接收 snake_case（`record_id`、`plan_content`）。
`lib/api/expert.ts` 已按此显式转换，新增接口时沿用。

## 已知现状

- **病理检验录入没有后端**：后端 53 个接口里没有 pathology 相关。`PathologyView.vue` 顶部有明确提示，提交时**不做假的成功提示**。
- **知识库不能增删改**：只展示 `/v1/skills` 的声明式清单与 `/v1/readyz` 的图谱状态；疾病画像在仓库 `data/profiles/` 下维护。
- **主包体积**：业务 `index` ≈ 10 KB；体积集中在 `vendor-naive`（≈ 728 KB / gzip 188 KB），由 `vite.config.js` 的 `manualChunks` 拆分，可长缓存。
- 构建有 `chunkSizeWarningLimit: 600` 的告警（vendor-naive 超限），属预期，不必消掉。

## 代码风格

- 无分号、单引号、print width 100（`.prettierrc.json`）
- 2 空格缩进、LF、UTF-8（`.editorconfig`）
- 路径别名 `@` → `src/`
- 新代码用 `<script setup lang="ts">`；纯逻辑文件用 `.ts`
