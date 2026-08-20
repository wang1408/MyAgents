import { beforeEach, describe, expect, it, vi } from 'vitest'
import { handleUnauthorized } from './auth-session'
import { tokenStorage } from './token-storage'

describe('handleUnauthorized', () => {
  beforeEach(() => localStorage.clear())

  it('clears the token and redirects protected pages to login', () => {
    tokenStorage.set('expired')
    const redirect = vi.fn()
    handleUnauthorized('/profile', redirect)
    expect(tokenStorage.get()).toBeNull()
    expect(redirect).toHaveBeenCalledWith('/auth/login?redirect=%2Fprofile')
  })

  it('does not redirect again on an authentication page', () => {
    const redirect = vi.fn()
    handleUnauthorized('/auth/login', redirect)
    expect(redirect).not.toHaveBeenCalled()
  })
})
