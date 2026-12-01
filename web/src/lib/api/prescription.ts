/** 处方库接口（/v1/expert/prescriptions） */

import { request, qs } from './client'

export interface Prescription {
  id: number
  name: string
  content: string
  category_big?: string | null
  category_small?: string | null
}

export interface PrescriptionInput {
  name: string
  content: string
  category_big?: string | null
  category_small?: string | null
}

export const prescriptionApi = {
  list: (keyword = '') => request<Prescription[]>(`/v1/expert/prescriptions${qs({ keyword })}`),

  create: (p: PrescriptionInput) =>
    request<{ id: number; name: string }>('/v1/expert/prescriptions', { method: 'POST', body: p }),

  update: (id: number, p: PrescriptionInput) =>
    request<{ ok: boolean; id: number }>(`/v1/expert/prescriptions/${id}`, {
      method: 'PUT',
      body: p,
    }),

  remove: (id: number) =>
    request<{ ok: boolean }>(`/v1/expert/prescriptions/${id}`, { method: 'DELETE' }),
}
