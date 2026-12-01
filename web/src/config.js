// 前端运行开关（与后端 config/app.yaml 的 auth.open_stage 一一对应）
//
// OPEN_STAGE=true  ：测试期放开"专家级"入口——专家诊断工作台、知识库管理、处方管理
//                    对任意登录用户可见可用（后端同开关负责放行 /v1/expert/*）。
// OPEN_STAGE=false ：恢复角色门禁（菜单按 role 隐藏 + 路由拦截）。
//
// 上线前：在 .env.production 里写 VITE_OPEN_STAGE=false，
// 并同步把后端 config/app.yaml 的 auth.open_stage 改为 false。
//
// 默认值取 false（fail-closed）：配置缺失时专家级入口默认关闭，
// 忘记配会退化成"安全但少功能"，而不是"漏门禁"。
export const OPEN_STAGE = String(import.meta.env?.VITE_OPEN_STAGE ?? 'false') !== 'false'
