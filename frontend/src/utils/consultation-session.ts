const ACTIVE_CONSULTATION_KEY = 'mediguide.active-pre-consultation-id'

export const consultationSession = {
  get(): number | null {
    const value = window.localStorage.getItem(ACTIVE_CONSULTATION_KEY)
    if (!value) return null
    const id = Number(value)
    return Number.isInteger(id) && id > 0 ? id : null
  },
  set(id: number): void {
    window.localStorage.setItem(ACTIVE_CONSULTATION_KEY, String(id))
  },
  clear(): void {
    window.localStorage.removeItem(ACTIVE_CONSULTATION_KEY)
  },
}
