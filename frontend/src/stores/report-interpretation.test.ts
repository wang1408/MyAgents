import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as reportApi from '@/api/reports'
import { useReportInterpretationStore } from './report-interpretation'

vi.mock('@/api/reports', () => ({
  createReportInterpretation: vi.fn(), getReportExtraction: vi.fn(), updateReportExtraction: vi.fn(),
  getReportResult: vi.fn(), selectReportHospital: vi.fn(), getReportFollowupDepartment: vi.fn(),
}))

const extraction = {
  report_id: 1, status: 'extraction_review' as const, report_type: 'laboratory', raw_text: '血红蛋白 125 g/L 参考范围 115-150',
  extraction_confidence: 0.94, requires_manual_confirmation: false,
  indicators: [{ id: 10, name: '血红蛋白', value: '125', numeric_value: 125, unit: 'g/L', reference_low: 115, reference_high: 150, reference_text: '115-150', abnormal_flag: 'normal', extraction_confidence: 0.97, source_text: '血红蛋白 125 g/L 参考范围 115-150' }],
}
const interpreted = {
  report_id: 1, status: 'interpreted' as const, report_type: 'laboratory', critical_findings: [], abnormal_findings: [], interpretation: '位于报告范围内。',
  evidence: [{ indicator_id: 10, source_text: extraction.raw_text }], selected_hospital_id: null, followup_department: null, disclaimer: '不构成诊断',
}

describe('report interpretation store transitions', () => {
  beforeEach(() => { setActivePinia(createPinia()); window.localStorage.clear(); vi.clearAllMocks() })

  it('uploads, loads extraction and persists the active report', async () => {
    vi.mocked(reportApi.createReportInterpretation).mockResolvedValue({ id: 1, status: 'extraction_review', report_type: 'laboratory', file_name: 'demo.txt', extraction_confidence: 0.94, requires_manual_confirmation: false, created_at: '2026-08-20T10:00:00Z' })
    vi.mocked(reportApi.getReportExtraction).mockResolvedValue(extraction)
    const store = useReportInterpretationStore()
    await store.upload(new File(['demo'], 'demo.txt', { type: 'text/plain' }))
    expect(store.reportId).toBe(1)
    expect(store.extraction?.raw_text).toContain('血红蛋白')
    expect(window.localStorage.getItem('mediguide.active-report-interpretation-id')).toBe('1')
  })

  it('requires confirmation before interpretation and preserves evidence separation', async () => {
    vi.mocked(reportApi.getReportExtraction).mockResolvedValue(extraction)
    vi.mocked(reportApi.updateReportExtraction).mockResolvedValue({ ...extraction, status: 'extraction_confirmed' })
    vi.mocked(reportApi.getReportResult).mockResolvedValue(interpreted)
    window.localStorage.setItem('mediguide.active-report-interpretation-id', '1')
    const store = useReportInterpretationStore()
    await store.restore()
    await expect(store.generateInterpretation()).rejects.toThrow('REPORT_INTERPRETATION_BLOCKED')
    await store.confirmExtraction({ raw_text: extraction.raw_text, indicators: [], confirmed: true })
    await store.generateInterpretation()
    expect(store.status).toBe('interpreted')
    expect(store.result?.evidence[0]?.source_text).toBe(extraction.raw_text)
  })

  it('restores an interpreted report result after refresh', async () => {
    vi.mocked(reportApi.getReportExtraction).mockResolvedValue({ ...extraction, status: 'interpreted' })
    vi.mocked(reportApi.getReportResult).mockResolvedValue(interpreted)
    window.localStorage.setItem('mediguide.active-report-interpretation-id', '1')
    const store = useReportInterpretationStore()
    await store.restore()
    expect(store.result?.interpretation).toContain('报告范围')
  })

  it('clears the old followup department and citations before switching hospitals', async () => {
    const store = useReportInterpretationStore()
    store.reportId = 1; store.status = 'department_recommended'; store.result = { ...interpreted, status: 'department_recommended', selected_hospital_id: 1, followup_department: { id: 8, name: '内科', location: null, opening_hours: null } }
    store.followupRecommendation = { report_id: 1, hospital: { id: 1, name: '旧医院' }, followup_department: { id: 8, name: '内科', location: null, opening_hours: null }, confidence: 0.8, reason: '匹配', alternatives: [], citations: [{ document_id: 1, document: '旧资料', section: '内科', chunk_id: 2 }], disclaimer: '不构成诊断' }
    vi.mocked(reportApi.selectReportHospital).mockResolvedValue({ report_id: 1, status: 'hospital_selected', selected_hospital_id: 2, followup_department_id: null })
    await store.selectHospital(2)
    expect(store.followupRecommendation).toBeNull()
    expect(store.result).toMatchObject({ selected_hospital_id: 2, followup_department: null })
  })

  it('rejects cross-hospital followup and keeps no-evidence responses ungrounded', async () => {
    const store = useReportInterpretationStore()
    store.reportId = 1; store.status = 'hospital_selected'; store.result = { ...interpreted, status: 'hospital_selected', selected_hospital_id: 2 }
    vi.mocked(reportApi.getReportFollowupDepartment).mockResolvedValue({ report_id: 1, hospital: { id: 3, name: '其他医院' }, followup_department: null, confidence: 0, reason: '无证据', alternatives: [], citations: [], disclaimer: '不构成诊断' })
    await expect(store.fetchFollowupRecommendation()).rejects.toThrow('CROSS_HOSPITAL_FOLLOWUP_RECOMMENDATION')
    expect(store.followupRecommendation).toBeNull()

    vi.mocked(reportApi.getReportFollowupDepartment).mockResolvedValue({ report_id: 1, hospital: { id: 2, name: '当前医院' }, followup_department: null, confidence: 0, reason: '无证据', alternatives: [], citations: [], disclaimer: '不构成诊断' })
    await store.fetchFollowupRecommendation()
    expect(store.status).toBe('hospital_selected')
    expect(store.result?.followup_department).toBeNull()
  })
})
