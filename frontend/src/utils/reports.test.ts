import { describe, expect, it } from 'vitest'
import { formatAbnormalFlag, getConfidenceLevel, getReportUiPolicy, isGroundedFollowupRecommendation, validateReportFile } from './reports'

describe('report safety UI policy', () => {
  it('validates report extension, MIME and the 10 MiB limit before upload', () => {
    expect(validateReportFile(new File(['ok'], 'report.pdf', { type: 'application/pdf' }))).toBeNull()
    expect(validateReportFile(new File(['bad'], 'report.exe', { type: 'application/octet-stream' }))).toContain('仅支持')
    expect(validateReportFile(new File(['bad'], 'report.pdf', { type: 'image/png' }))).toContain('MIME')
    const oversized = new File([new Uint8Array(10 * 1024 * 1024 + 1)], 'report.png', { type: 'image/png' })
    expect(validateReportFile(oversized)).toContain('10 MiB')
  })

  it('only enables actions in their report-agent states', () => {
    expect(getReportUiPolicy('extraction_review').canConfirmExtraction).toBe(true)
    expect(getReportUiPolicy('extraction_confirmed').canGenerateInterpretation).toBe(true)
    expect(getReportUiPolicy('interpreted').canSelectHospital).toBe(true)
    expect(getReportUiPolicy('hospital_selected').canRequestFollowup).toBe(true)
  })

  it('labels extraction confidence without implying medical certainty', () => {
    expect(getConfidenceLevel(0.95).label).toBe('高置信度')
    expect(getConfidenceLevel(0.8).label).toBe('中等置信度')
    expect(getConfidenceLevel(0.5).label).toBe('低置信度')
  })

  it('uses report-relative abnormal labels and requires hospital citations for followup', () => {
    expect(formatAbnormalFlag('high')).toBe('高于报告范围')
    const result = { report_id: 1, hospital: { id: 2, name: '医院' }, followup_department: { id: 9, name: '内科', location: null, opening_hours: null }, confidence: 0.8, reason: '匹配', alternatives: [], citations: [{ document_id: 1, document: '范围', section: '内科', chunk_id: 2 }], disclaimer: '不构成诊断' }
    expect(isGroundedFollowupRecommendation(result, 2)).toBe(true)
    expect(isGroundedFollowupRecommendation({ ...result, citations: [] }, 2)).toBe(false)
    expect(isGroundedFollowupRecommendation(result, 3)).toBe(false)
  })
})
