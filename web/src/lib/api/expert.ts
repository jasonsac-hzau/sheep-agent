/**
 * 专家工作台接口（/v1/expert/*）。
 *
 * 注意字段命名：**读接口返回 camelCase**（sheepId / diagnosisNo / planContent），
 * **写接口接收 snake_case**（record_id / plan_content）。这是后端既有约定，不要"统一"。
 */

import { request, qs } from './client'

export interface CaseSummary {
  id: number
  sheepId?: string
  diagnosisNo?: string
  aiSummaryDiagnosis?: string
  createdAt?: string
  treatmentCount?: number
  agentMode?: string
  rating?: number | null
}

export interface SymptomItem {
  id: number
  name: string
  severity?: string
}

export interface MediaItem {
  id: number
  filePath: string
  fileType?: string
  originalName?: string
}

export type AuditStatus = 'pending' | 'approved' | 'rejected'

export interface TreatmentItem {
  id: number
  planContent?: string
  prescriptionId?: number | null
  prescriptionName?: string
  treatmentStatus?: string
  nextTreatmentDate?: string | null
  status?: string
  auditStatus?: AuditStatus
  createdAt?: string
}

export interface CaseDetail {
  record: {
    id: number
    diagnosisNo?: string
    sheepId?: string
    reporterName?: string
    userSymptomsText?: string
    aiSummaryDiagnosis?: string
    aiSummaryTreatment?: string
    aiSummaryPrevention?: string
    status?: string
    agentMode?: string
    createdAt?: string
  }
  symptoms: SymptomItem[]
  medias: MediaItem[]
  treatments: TreatmentItem[]
}

export interface CreateTreatmentPayload {
  recordId?: number
  diagnosisNo?: string
  planContent?: string
  prescriptionId?: number | null
}

export interface UpdateTreatmentPayload {
  treatmentId: number
  planContent?: string
  status?: string
  treatment_status?: string
  next_treatment_date?: string | null
  prescription_id?: number | null
  audit_status?: string
  category_big?: string
  category_small?: string
}

export const expertApi = {
  /** 病历检索（返回数组，不是分页结构） */
  search: (
    params: { keyword?: string; limit?: number; feedback?: 'rated' | 'unrated' } = {},
    signal?: AbortSignal,
  ) => request<CaseSummary[]>(`/v1/expert/search${qs(params)}`, { signal }),

  detail: (id: number, signal?: AbortSignal) =>
    request<CaseDetail>(`/v1/expert/detail/${id}`, { signal }),

  // ---- 治疗记录 ----
  createTreatment: (p: CreateTreatmentPayload) =>
    request<{
      id: number
      record_id: number
      audit_status: AuditStatus
      status: string
      prefilled: boolean
      content_source: 'manual' | 'prescription' | 'empty'
      plan_content: string
    }>('/v1/expert/treatment/create', {
      method: 'POST',
      body: {
        record_id: p.recordId,
        diagnosis_no: p.diagnosisNo,
        plan_content: p.planContent,
        prescription_id: p.prescriptionId ?? undefined,
      },
    }),

  updateTreatment: (p: UpdateTreatmentPayload) =>
    request<{ ok: boolean; id: number }>('/v1/expert/treatment/update', {
      method: 'PUT',
      body: {
        id: p.treatmentId,
        plan_content: p.planContent,
        status: p.status,
        treatment_status: p.treatment_status,
        next_treatment_date: p.next_treatment_date,
        prescription_id: p.prescription_id,
        audit_status: p.audit_status,
        category_big: p.category_big,
        category_small: p.category_small,
      },
    }),

  approveTreatment: (treatmentId: number) =>
    request<{ ok: boolean; audit_status: AuditStatus }>(
      `/v1/expert/treatment/approve/${treatmentId}`,
      { method: 'PUT', body: {} },
    ),

  rejectTreatment: (treatmentId: number) =>
    request<{ ok: boolean; audit_status: AuditStatus }>(
      `/v1/expert/treatment/reject/${treatmentId}`,
      { method: 'PUT', body: {} },
    ),

  deleteTreatment: (treatmentId: number) =>
    request<{ ok: boolean }>(`/v1/expert/treatment/${treatmentId}`, { method: 'DELETE' }),

  batchDeleteRejected: () =>
    request<{ deleted: number }>('/v1/expert/treatment/batch-delete-rejected', {
      method: 'DELETE',
    }),

  // ---- 专家 AI 助手 ----
  chat: (p: { recordId: number; message: string; history?: { role: string; content: string }[] }) =>
    request<{ reply?: string; answer?: string; message?: string }>('/v1/expert/chat', {
      method: 'POST',
      body: {
        record_id: p.recordId,
        message: p.message,
        history: p.history || [],
      },
    }),

  // ---- 反馈 ----
  feedback: (recordId: number, signal?: AbortSignal) =>
    request<{ rating?: number; comment?: string; tags?: string[] } | null>(
      `/v1/expert/feedback?record_id=${recordId}`,
      { signal },
    ),

  submitFeedback: (p: { record_id: number; rating: number; comment?: string; tags?: string[] }) =>
    request<{ ok?: boolean }>('/v1/expert/feedback', { method: 'POST', body: p }),

  // ---- 轨迹 ----
  traceStats: () => request<Record<string, unknown>>('/v1/expert/trace/stats'),
}
