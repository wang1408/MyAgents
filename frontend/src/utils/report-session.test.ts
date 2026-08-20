import { beforeEach, describe, expect, it } from 'vitest'
import { reportSession } from './report-session'

describe('report session persistence', () => {
  beforeEach(() => window.localStorage.clear())
  it('persists and clears a valid active report id', () => { reportSession.set(12); expect(reportSession.get()).toBe(12); reportSession.clear(); expect(reportSession.get()).toBeNull() })
  it('rejects invalid persisted ids', () => { window.localStorage.setItem('mediguide.active-report-interpretation-id', '-1'); expect(reportSession.get()).toBeNull() })
})
