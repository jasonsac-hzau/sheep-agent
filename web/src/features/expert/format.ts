/** 专家台展示格式化：审核状态 → 文案 / 标签色。 */
export const AUDIT_TEXT: Record<string, string> = {
  pending: '待审核',
  approved: '已通过',
  rejected: '已驳回',
}

export const AUDIT_TYPE: Record<string, 'warning' | 'success' | 'error'> = {
  pending: 'warning',
  approved: 'success',
  rejected: 'error',
}

export const auditText = (s?: string) => AUDIT_TEXT[s || ''] || '—'
export const auditType = (s?: string) => AUDIT_TYPE[s || ''] || 'default'
