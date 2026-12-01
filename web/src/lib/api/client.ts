/**
 * 统一 HTTP 客户端：token 注入、401 处理、错误标准化。
 *
 * 全站唯一的请求出口。业务模块只 import 各自的 api 文件，不直接 fetch。
 */

const BASE = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '')
const TOKEN_KEY = 'sheepnew_token'
const ROLE_KEY = 'role'
const NAME_KEY = 'display_name'

export class ApiError extends Error {
  status: number
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function getRole(): string {
  return localStorage.getItem(ROLE_KEY) || 'user'
}

export function getDisplayName(): string {
  return localStorage.getItem(NAME_KEY) || ''
}

export interface AuthPayload {
  token: string
  user?: { role?: string; display_name?: string; username?: string }
}

/** 登录成功后统一落盘，避免各页面各写一套 key */
export function saveAuth(payload: AuthPayload): void {
  localStorage.setItem(TOKEN_KEY, payload.token)
  localStorage.setItem(ROLE_KEY, payload.user?.role || 'user')
  localStorage.setItem(NAME_KEY, payload.user?.display_name || payload.user?.username || '')
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem('token') // 老键兼容，登录页写入后清理
  localStorage.removeItem(ROLE_KEY)
  localStorage.removeItem(NAME_KEY)
}

let redirecting = false
/** 401 统一回登录页；动态 import 避免与 router 循环依赖 */
function onUnauthorized(): void {
  clearAuth()
  if (redirecting) return
  redirecting = true
  import('@/router')
    .then(({ default: router }) => {
      const cur = router.currentRoute.value
      if (cur.path !== '/login') {
        router.replace({ path: '/login', query: { redirect: cur.fullPath } })
      }
    })
    .finally(() => {
      redirecting = false
    })
}

function authHeaders(json = true): Record<string, string> {
  const h: Record<string, string> = {}
  if (json) h['Content-Type'] = 'application/json'
  const t = getToken()
  if (t) h.Authorization = `Bearer ${t}`
  return h
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  body?: unknown
  /** multipart：直接给 FormData，不设 Content-Type（浏览器补 boundary） */
  form?: FormData
  signal?: AbortSignal
  /** 额外请求头，例如幂等键 Idempotency-Key */
  headers?: Record<string, string>
}

export async function request<T = unknown>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, form, signal, headers } = opts
  const merged = authHeaders(!form)
  if (headers) Object.assign(merged, headers)
  const init: RequestInit = { method, headers: merged, signal }
  if (form) init.body = form
  else if (body !== undefined) init.body = JSON.stringify(body)

  const resp = await fetch(`${BASE}${path}`, init)
  const text = await resp.text()
  let data: any = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { raw: text }
  }

  if (!resp.ok) {
    if (resp.status === 401) onUnauthorized()
    throw new ApiError(data?.message || `HTTP ${resp.status}`, resp.status, data?.code)
  }
  return data as T
}

/** 拼查询串：空值自动丢弃 */
export function qs(params: Record<string, unknown>): string {
  const s = new URLSearchParams(
    Object.entries(params)
      .filter(([, v]) => v !== undefined && v !== null && v !== '')
      .map(([k, v]) => [k, String(v)]),
  ).toString()
  return s ? `?${s}` : ''
}
