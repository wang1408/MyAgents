const ACTIVE_REPORT_KEY = 'mediguide.active-report-interpretation-id'

export const reportSession = {
  get(): number | null {
    const value = window.localStorage.getItem(ACTIVE_REPORT_KEY)
    if (!value) return null
    const id = Number(value)
    return Number.isInteger(id) && id > 0 ? id : null
  },
  set(id: number): void {
    window.localStorage.setItem(ACTIVE_REPORT_KEY, String(id))
  },
  clear(): void {
    window.localStorage.removeItem(ACTIVE_REPORT_KEY)
  },
}
