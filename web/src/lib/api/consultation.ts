/** 问诊（会话 + 流式推理）接口 */

import { request, qs } from './client'

export interface SlotPayload {
  sheep_id: string
  age_days?: string | number
  temperature_c?: string | number
  appetite?: string
  spirit?: string
  sex?: string
  course_hours?: string | number
  region?: string
  season?: string
  onset_count?: string | number
  feces_type?: string
  rumen_motility?: string
  gestation_stage?: string
}

export interface CreateConsultationPayload {
  sheep_id: string
  reporter_name?: string
  run_mode: 'A' | 'B' | 'C'
  slots: SlotPayload
}

export interface ConsultationCreated {
  id: number
  session_no: string
  run_mode: string
  slots?: Record<string, unknown>
  sheep_id?: string
}

export interface Candidate {
  disease_id: string
  disease_name: string
  score: number
  threshold?: number
  grade?: 'high' | 'medium' | 'low'
}

export interface Redflag {
  rule_id: string
  disease: string
  level: 'high' | 'critical'
  reason: string
  actions: string[]
  protect: string[]
}

export interface Impression {
  stage?: 0 | 1 | 2
  direction?: string
  top?: Candidate[]
  confirmed_evidence?: string[]
  missing_critical?: string[]
  advice?: string[]
  disclaimer?: string
  redflag?: Redflag | null
}

export interface PredictDonePayload {
  answer?: string
  impression?: Impression | null
  sections?: Record<string, string>
  model_status?: string
  model_hint?: string
  redflag?: Redflag | null
  stage?: number
}

export interface SessionSummary {
  id: number
  session_no: string
  sheep_id?: string
  created_by_name?: string
  turn_count?: number
  status?: string
  run_mode?: string
  started_at?: string
  ended_at?: string
  diagnosis_no?: string
}

export interface SessionTurn {
  turn_no: number
  user_text: string
  ai_text: string
  created_at: string
  sections?: Record<string, string>
  impression?: Impression | null
  /** 该轮的步骤轨迹，用于刷新后还原气泡内的思考过程 */
  trace?: Array<Record<string, unknown>>
}

export interface SessionDetail {
  session: SessionSummary
  turns: SessionTurn[]
}

export interface ReportPayload {
  ready: boolean
  text?: string
  sections?: Record<string, string>
  disclaimer?: string
}

export const consultApi = {
  create: (payload: CreateConsultationPayload) =>
    request<ConsultationCreated>('/v1/consultations', { method: 'POST', body: payload }),

  end: (id: number, reason: 'rebuild' | 'new' | 'timeout' = 'rebuild') =>
    request<{ ok?: boolean }>(`/v1/consultations/${id}/end`, {
      method: 'POST',
      body: { reason },
    }),

  list: (params: Record<string, unknown> = {}) =>
    request<{ items: SessionSummary[]; total: number }>(`/v1/consultations${qs(params)}`),

  detail: (id: number) => request<SessionDetail>(`/v1/consultations/${id}`),

  report: (id: number) => request<ReportPayload>(`/v1/consultations/${id}/report`),

  predict: (sessionId: number, text: string) =>
    request<PredictDonePayload>('/v1/predict/', {
      method: 'POST',
      body: { session_id: sessionId, text },
    }),

  trace: (id: number) => request<{ steps?: unknown[] }>(`/v1/consultations/${id}/trace`),
}

/** 病历保存（multipart，兼容老字段名；idempotencyKey 防重复提交） */
export const recordApi = {
  save: (form: FormData, idempotencyKey?: string) =>
    request<{ ok?: boolean; id?: number; diagnosisNo?: string; idempotent?: boolean }>(
      '/v1/save_full_record/',
      {
        method: 'POST',
        form,
        headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
      },
    ),
  search: (keyword: string) =>
    request<{ items?: unknown[] }>(`/v1/expert/search?keyword=${encodeURIComponent(keyword || '')}`),
  detail: (id: number | string) => request<Record<string, unknown>>(`/v1/expert/detail/${id}`),
}
