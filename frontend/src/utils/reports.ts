import type { AbnormalFlag, ReportFollowupRecommendation, ReportStatus } from '@/types/report'

const MAX_REPORT_SIZE = 10 * 1024 * 1024
const ALLOWED_REPORT_TYPES: Record<string, string[]> = {
  pdf: ['application/pdf'],
  png: ['image/png'],
  jpg: ['image/jpeg'],
  jpeg: ['image/jpeg'],
  txt: ['text/plain'],
}

export interface ReportUiPolicy {
  canConfirmExtraction: boolean
  canGenerateInterpretation: boolean
  canSelectHospital: boolean
  canRequestFollowup: boolean
  label: string
}

export function validateReportFile(file: File): string | null {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!ALLOWED_REPORT_TYPES[extension]) return '仅支持 PDF、PNG、JPG、JPEG 或 TXT 文件'
  if (!ALLOWED_REPORT_TYPES[extension].includes(file.type)) return '文件扩展名与 MIME 类型不一致'
  if (file.size <= 0) return '文件不能为空'
  if (file.size > MAX_REPORT_SIZE) return '文件不能超过 10 MiB'
  return null
}

export function getReportUiPolicy(status: ReportStatus): ReportUiPolicy {
  const policies: Record<ReportStatus, ReportUiPolicy> = {
    extraction_review: { canConfirmExtraction: true, canGenerateInterpretation: false, canSelectHospital: false, canRequestFollowup: false, label: '提取结果待确认' },
    extraction_confirmed: { canConfirmExtraction: false, canGenerateInterpretation: true, canSelectHospital: false, canRequestFollowup: false, label: '提取结果已确认' },
    interpreted: { canConfirmExtraction: false, canGenerateInterpretation: false, canSelectHospital: true, canRequestFollowup: false, label: '报告已解读' },
    hospital_selected: { canConfirmExtraction: false, canGenerateInterpretation: false, canSelectHospital: true, canRequestFollowup: true, label: '已选择复诊医院' },
    department_recommended: { canConfirmExtraction: false, canGenerateInterpretation: false, canSelectHospital: true, canRequestFollowup: true, label: '复诊科室建议已生成' },
  }
  return policies[status]
}

export function getConfidenceLevel(confidence: number): { label: string; type: 'success' | 'warning' | 'danger' } {
  if (confidence >= 0.9) return { label: '高置信度', type: 'success' }
  if (confidence >= 0.75) return { label: '中等置信度', type: 'warning' }
  return { label: '低置信度', type: 'danger' }
}

export function formatAbnormalFlag(flag: AbnormalFlag): string {
  const labels: Record<string, string> = { normal: '报告范围内', high: '高于报告范围', low: '低于报告范围', unknown: '无法判定' }
  return labels[flag] ?? '待医生核对'
}

export function isGroundedFollowupRecommendation(result: ReportFollowupRecommendation, hospitalId: number): boolean {
  // A verified hospital directory can support a cautious candidate even before
  // every newly imported department has been indexed into RAG.
  return result.hospital.id === hospitalId && result.followup_department !== null
}
