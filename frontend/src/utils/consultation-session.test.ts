import { beforeEach, describe, expect, it } from 'vitest'
import { consultationSession } from './consultation-session'

describe('active pre-consultation persistence', () => {
  beforeEach(() => window.localStorage.clear())

  it('restores a valid consultation id across page refreshes', () => {
    consultationSession.set(42)
    expect(consultationSession.get()).toBe(42)
  })

  it('ignores invalid persisted values and can clear the session pointer', () => {
    window.localStorage.setItem('mediguide.active-pre-consultation-id', 'invalid')
    expect(consultationSession.get()).toBeNull()
    consultationSession.set(3)
    consultationSession.clear()
    expect(consultationSession.get()).toBeNull()
  })
})
