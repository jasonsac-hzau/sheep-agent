/** 认证接口 */

import { request, type AuthPayload } from './client'

export interface CurrentUser {
  id?: number
  username: string
  display_name?: string
  role: string
}

export const authApi = {
  login: (username: string, password: string) =>
    request<AuthPayload>('/v1/auth/login', { method: 'POST', body: { username, password } }),

  register: (username: string, password: string, display_name?: string) =>
    request<AuthPayload>('/v1/auth/register', {
      method: 'POST',
      body: { username, password, display_name: display_name || undefined },
    }),

  me: () => request<CurrentUser>('/v1/auth/me'),

  changePassword: (old_password: string, new_password: string) =>
    request<{ ok?: boolean }>('/v1/auth/password', {
      method: 'PUT',
      body: { old_password, new_password },
    }),
}
