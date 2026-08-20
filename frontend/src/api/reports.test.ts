import { beforeEach, describe, expect, it, vi } from 'vitest'
import { apiClient } from './client'
import { createReportInterpretation, getReportExtraction, getReportFollowupDepartment, getReportResult, selectReportHospital, updateReportExtraction } from './reports'

describe('report interpretation API contract', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('uploads the file as multipart field named file', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { id: 1, status: 'extraction_review' } })
    const file = new File(['demo'], 'report.txt', { type: 'text/plain' })
    await createReportInterpretation(file)
    const body = post.mock.calls[0]?.[1] as FormData
    expect(post.mock.calls[0]?.[0]).toBe('/report-interpretations')
    expect(body.get('file')).toBe(file)
  })

  it('uses report-scoped extraction endpoints', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { report_id: 7 } })
    const put = vi.spyOn(apiClient, 'put').mockResolvedValue({ data: { report_id: 7 } })
    const request = { raw_text: '血红蛋白 125', indicators: [], confirmed: true as const }
    await getReportExtraction(7)
    await updateReportExtraction(7, request)
    expect(get).toHaveBeenCalledWith('/report-interpretations/7/extraction')
    expect(put).toHaveBeenCalledWith('/report-interpretations/7/extraction', request)
  })

  it('uses the result, hospital selection and followup endpoints', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { report_id: 7 } })
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { report_id: 7 } })
    await getReportResult(7)
    await selectReportHospital(7, 3)
    await getReportFollowupDepartment(7)
    expect(get).toHaveBeenNthCalledWith(1, '/report-interpretations/7/result')
    expect(post).toHaveBeenCalledWith('/report-interpretations/7/hospital-selection', { hospital_id: 3 })
    expect(get).toHaveBeenNthCalledWith(2, '/report-interpretations/7/followup-department')
  })
})
