import type { ConsultationStatus, DepartmentRecommendation } from '@/types/consultation'

export interface ConsultationUiPolicy {
  canSendMessage: boolean
  canConfirmSummary: boolean
  isTerminal: boolean
  alertType: 'info' | 'warning' | 'error' | 'success'
  tagType: 'info' | 'warning' | 'danger' | 'success'
  label: string
}

export function getConsultationUiPolicy(status: ConsultationStatus): ConsultationUiPolicy {
  const policies: Record<ConsultationStatus, ConsultationUiPolicy> = {
    collecting: { canSendMessage: true, canConfirmSummary: false, isTerminal: false, alertType: 'info', tagType: 'info', label: '信息采集中' },
    emergency: { canSendMessage: false, canConfirmSummary: false, isTerminal: true, alertType: 'error', tagType: 'danger', label: '紧急就医提示' },
    summary_review: { canSendMessage: false, canConfirmSummary: true, isTerminal: false, alertType: 'warning', tagType: 'warning', label: '摘要待确认' },
    summary_confirmed: { canSendMessage: false, canConfirmSummary: false, isTerminal: true, alertType: 'success', tagType: 'success', label: '摘要已确认' },
    hospital_selected: { canSendMessage: false, canConfirmSummary: false, isTerminal: true, alertType: 'success', tagType: 'success', label: '已选择医院' },
    department_recommended: { canSendMessage: false, canConfirmSummary: false, isTerminal: true, alertType: 'success', tagType: 'success', label: '科室建议已生成' },
  }
  return policies[status]
}

export function isGroundedDepartmentRecommendation(result: DepartmentRecommendation, selectedHospitalId: number): boolean {
  // A verified structured hospital directory is sufficient for a candidate;
  // citations remain available when the richer RAG evidence exists.
  return result.hospital.id === selectedHospitalId && result.department !== null
}

export function formatRoutingConfidence(confidence: number): string {
  const normalized = Math.min(1, Math.max(0, confidence))
  return `${Math.round(normalized * 100)}%`
}

export function splitListInput(value: string): string[] {
  return value.split(/[，,、\n]/).map((item) => item.trim()).filter(Boolean)
}
