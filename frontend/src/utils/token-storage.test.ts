import { beforeEach, describe, expect, it } from 'vitest'
import { tokenStorage } from './token-storage'

describe('tokenStorage', () => {
  beforeEach(() => localStorage.clear())

  it('persists and reads an access token', () => {
    tokenStorage.set('test-token')
    expect(tokenStorage.get()).toBe('test-token')
  })

  it('clears the access token', () => {
    tokenStorage.set('test-token')
    tokenStorage.clear()
    expect(tokenStorage.get()).toBeNull()
  })
})
