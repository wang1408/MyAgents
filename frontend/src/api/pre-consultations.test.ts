import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from './client'
import { createPreConsultation, getDepartmentRecommendation, getPreConsultation, selectConsultationHospital, sendPreConsultationMessage, updatePreConsultationSummary } from './pre-consultations'

describe('pre-consultation API contract', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('creates a session with an explicit empty object', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { id: 1, status: 'collecting' } })
    await createPreConsultation()
    expect(post).toHaveBeenCalledWith('/pre-consultations', {})
  })

  it('sends message content to the session-scoped endpoint', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { consultation_id: 8, status: 'collecting' } })
    await sendPreConsultationMessage(8, '咳嗽三天')
    expect(post).toHaveBeenCalledWith('/pre-consultations/8/messages', { content: '咳嗽三天' })
  })

  it('loads the current session for refresh restoration', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { id: 8 } })
    await getPreConsultation(8)
    expect(get).toHaveBeenCalledWith('/pre-consultations/8')
  })

  it('confirms an edited summary without replacing original messages', async () => {
    const put = vi.spyOn(apiClient, 'put').mockResolvedValue({ data: { id: 8, status: 'summary_confirmed' } })
    const request = { summary: { chief_complaint: '咳嗽', duration: '三天' }, confirmed: true as const }
    await updatePreConsultationSummary(8, request)
    expect(put).toHaveBeenCalledWith('/pre-consultations/8/summary', request)
  })

  it('selects a hospital with the consultation-scoped endpoint', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { consultation_id: 8, status: 'hospital_selected', selected_hospital_id: 2, recommended_department_id: null } })
    await selectConsultationHospital(8, 2)
    expect(post).toHaveBeenCalledWith('/pre-consultations/8/hospital-selection', { hospital_id: 2 })
  })

  it('requests a new department recommendation after hospital selection', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { consultation_id: 8 } })
    await getDepartmentRecommendation(8)
    expect(get).toHaveBeenCalledWith('/pre-consultations/8/department-recommendation')
  })
})
