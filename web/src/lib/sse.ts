/**
 * 问诊流式通道（SSE over fetch）。
 *
 * 后端事件类型固定，回调名与之对应；业务层只需实现关心的那几个。
 * 语义与原 api/sheepnew.js 的实现一致，仅做了类型化与去冗余。
 */

import { getToken } from './api/client'

const BASE = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '')

export interface ThinkingStep {
  step: number
  action: string
  reason?: string
  source?: string
  rejected?: boolean
  summary?: string
  /** 相对本次推理开始的时间偏移（毫秒） */
  ts_ms?: number
  /** 该步骤耗时（毫秒） */
  duration_ms?: number
  /** 关联工具名 */
  tool?: string
  /** 工具入参摘要 */
  args?: string
  /** 该步的模型思考（规划阶段，按配置裁剪） */
  reasoning?: string
  /** 已收到、等待该步轮到展示的推理原文 */
  rawReasoning?: string
  /** 该步推理是否已经展示完 */
  reasoningDone?: boolean
  status?: 'running' | 'ok' | 'error'
}

export interface StreamHandlers {
  onThinkingStart?: () => void
  onThinking?: (text: string) => void
  onThinkingDelta?: (text: string) => void
  onThinkingEnd?: () => void
  onAnswerStart?: () => void
  onAnswerDelta?: (text: string) => void
  onAnswerEnd?: () => void
  onStepStart?: (p: any) => void
  onStepThinking?: (p: any) => void
  onStepEnd?: (p: any) => void
  onAction?: (p: any) => void
  onToolCall?: (p: any) => void
  onToolResult?: (p: any) => void
  onNotice?: (text: string) => void
  onDone?: (payload: any) => void
  onError?: (e: Error) => void
}

export interface PredictStreamOptions extends StreamHandlers {
  /** 401 时回调（由调用方决定跳登录） */
  onUnauthorized?: () => void
}

/**
 * 发起一轮流式问诊。返回 abort 函数。
 */
export function predictStream(
  sessionId: number,
  text: string,
  handlers: PredictStreamOptions = {},
): () => void {
  const controller = new AbortController()

  ;(async () => {
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json' }
      const token = getToken()
      if (token) headers.Authorization = `Bearer ${token}`

      const resp = await fetch(`${BASE}/v1/predict/stream`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ session_id: sessionId, text }),
        signal: controller.signal,
      })

      if (!resp.ok || !resp.body) {
        if (resp.status === 401) handlers.onUnauthorized?.()
        throw new Error(`HTTP ${resp.status}`)
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let sawDone = false
      const wrapped: PredictStreamOptions = {
        ...handlers,
        onDone: (p) => {
          sawDone = true
          handlers.onDone?.(p)
        },
      }

      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const parts = buffer.split('\n\n')
        buffer = parts.pop() || ''

        for (const part of parts) {
          const line = part.trim()
          if (!line.startsWith('data:')) continue
          let payload: any
          try {
            payload = JSON.parse(line.slice(5).trim())
          } catch {
            continue // 半包/心跳，忽略
          }
          dispatch(payload, wrapped)
        }
      }
      // 服务端异常或代理超时可能正常结束但没有 done：主动收尾，避免气泡卡住
      if (!sawDone && !controller.signal.aborted) {
        handlers.onError?.(new Error('连接中断，请重试'))
      }
    } catch (e: any) {
      if (e?.name !== 'AbortError') handlers.onError?.(e instanceof Error ? e : new Error(String(e)))
    }
  })()

  return () => controller.abort()
}

function dispatch(payload: any, h: PredictStreamOptions) {
  switch (payload.type) {
    case 'thinking_start':
      h.onThinkingStart?.()
      break
    case 'thinking':
      h.onThinking?.(payload.text)
      break
    case 'thinking_delta':
      h.onThinkingDelta?.(payload.text)
      break
    case 'thinking_end':
      h.onThinkingEnd?.()
      break
    case 'answer_start':
      h.onAnswerStart?.()
      break
    case 'answer_delta':
      h.onAnswerDelta?.(payload.text)
      break
    case 'answer_end':
      h.onAnswerEnd?.()
      break
    case 'step_start':
      h.onStepStart?.(payload)
      break
    case 'step_thinking':
      h.onStepThinking?.(payload)
      break
    case 'step_end':
      h.onStepEnd?.(payload)
      break
    case 'action':
      h.onAction?.(payload)
      break
    case 'tool_call':
      h.onToolCall?.(payload)
      break
    case 'tool_result':
      h.onToolResult?.(payload)
      break
    case 'notice':
      h.onNotice?.(payload.text || payload)
      break
    case 'done':
      h.onDone?.(payload)
      break
    default:
      break
  }
}
