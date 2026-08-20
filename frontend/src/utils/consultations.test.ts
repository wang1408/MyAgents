import { describe, expect, it } from 'vitest'
import type { DepartmentRecommendation } from '@/types/consultation'
import { formatRoutingConfidence, getConsultationUiPolicy, isGroundedDepartmentRecommendation, splitListInput } from './consultations'

describe('pre-consultation safety UI policy', () => {
  it('only permits messages while collecting', () => {
    expect(getConsultationUiPolicy('collecting')).toMatchObject({ canSendMessage: true, canConfirmSummary: false, isTerminal: false })
    expect(getConsultationUiPolicy('summary_review').canSendMessage).toBe(false)
    expect(getConsultationUiPolicy('summary_confirmed').canSendMessage).toBe(false)
    expect(getConsultationUiPolicy('department_recommended')).toMatchObject({ canSendMessage: false, label: '科室建议已生成' })
  })

  it('locks every ordinary action in emergency state', () => {
    expect(getConsultationUiPolicy('emergency')).toMatchObject({ canSendMessage: false, canConfirmSummary: false, isTerminal: true, alertType: 'error', tagType: 'danger' })
  })

  it('only permits summary confirmation during review', () => {
    expect(getConsultationUiPolicy('summary_review').canConfirmSummary).toBe(true)
    expect(getConsultationUiPolicy('collecting').canConfirmSummary).toBe(false)
    expect(getConsultationUiPolicy('emergency').canConfirmSummary).toBe(false)
  })

  it('normalizes editable symptom lists', () => {
    expect(splitListInput('无发热， 无呼吸困难\n轻微头痛')).toEqual(['无发热', '无呼吸困难', '轻微头痛'])
  })

  it('treats confidence as routing confidence and clamps presentation', () => {
    expect(formatRoutingConfidence(0.86)).toBe('86%')
    expect(formatRoutingConfidence(2)).toBe('100%')
  })

  it('only displays department results grounded in the selected hospital', () => {
    const result: DepartmentRecommendation = {
      consultation_id: 1,
      hospital: { id: 1, name: '明德医院' },
      department: { id: 11, name: '呼吸科', location: '三层', opening_hours: '工作日' },
      confidence: 0.86,
      reason: '该院资料匹配',
      alternatives: [],
      citations: [{ document_id: 1, document: '接诊范围', section: '呼吸科', chunk_id: 10 }],
      disclaimer: '不构成诊断',
    }
    expect(isGroundedDepartmentRecommendation(result, 1)).toBe(true)
    expect(isGroundedDepartmentRecommendation(result, 2)).toBe(false)
    expect(isGroundedDepartmentRecommendation({ ...result, citations: [] }, 1)).toBe(false)
  })
})
