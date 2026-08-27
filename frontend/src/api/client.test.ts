import { AxiosError } from 'axios'
import { describe, expect, it } from 'vitest'
import { getApiErrorMessage, UserFacingError } from './client'

describe('getApiErrorMessage', () => {
  it('uses the API contract detail message', () => {
    const error = new AxiosError('Conflict', 'ERR_BAD_REQUEST', undefined, undefined, {
      data: { detail: { code: 'AUTH_USERNAME_EXISTS', message: '用户名已存在' } },
      status: 409,
      statusText: 'Conflict',
      headers: {},
      config: { headers: {} } as never,
    })
    expect(getApiErrorMessage(error)).toBe('用户名已存在')
  })

  it('provides a safe fallback for unknown errors', () => {
    expect(getApiErrorMessage(new Error('internal detail'))).toBe('请求失败，请稍后重试')
  })

  it('shows a safe message emitted by the SSE endpoint', () => {
    expect(getApiErrorMessage(new UserFacingError('会话已过期，请重新开始'))).toBe('会话已过期，请重新开始')
  })
})
