import axios, { AxiosError } from 'axios'

import type { ApiErrorResponse } from '@/types/auth'
import { tokenStorage } from '@/utils/token-storage'
import { handleUnauthorized } from '@/utils/auth-session'

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  timeout: 15_000,
})

/** A server-provided, user-safe message from a non-Axios transport such as SSE. */
export class UserFacingError extends Error {}

apiClient.interceptors.request.use((config) => {
  const token = tokenStorage.get()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      handleUnauthorized(window.location.pathname, (target) => window.location.assign(target))
    }
    return Promise.reject(error)
  },
)

export function getApiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const response = error.response?.data as ApiErrorResponse | undefined
    if (response?.detail?.message) return response.detail.message
    if (error.code === 'ECONNABORTED') return '请求超时，请稍后重试'
    if (!error.response) return '无法连接服务器，请检查网络或服务状态'
  }
  if (error instanceof UserFacingError) {
    return error.message
  }
  return '请求失败，请稍后重试'
}
