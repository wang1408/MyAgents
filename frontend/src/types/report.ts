import type { KnowledgeCitation, RecommendedDepartment } from './consultation'

export type ReportStatus = 'extraction_review' | 'extraction_confirmed' | 'interpreted' | 'hospital_selected' | 'department_recommended'
export type ReportType = 'laboratory' | 'imaging' | 'other' | string
export type AbnormalFlag = 'normal' | 'high' | 'low' | 'unknown' | string

export interface ReportCreated {
  id: number
  status: ReportStatus
  report_type: ReportType
  file_name: string
  extraction_confidence: number
  requires_manual_confirmation: boolean
  created_at: string
}

export interface ReportIndicator {
  id: number
  name: string
  value: string
  numeric_value: number | null
  unit: string | null
  reference_low: number | null
  reference_high: number | null
  reference_text: string | null
  abnormal_flag: AbnormalFlag
  extraction_confidence: number
  source_text: string
}

export interface ReportExtraction {
  report_id: number
  status: ReportStatus
  report_type: ReportType
  raw_text: string
  extraction_confidence: number
  indicators: ReportIndicator[]
  requires_manual_confirmation: boolean
}

export interface EditableReportIndicator {
  name: string
  value: string
  unit: string | null
  reference_low: number | null
  reference_high: number | null
  reference_text: string | null
  source_text: string
  user_corrected_source: boolean
}

export interface ReportExtractionUpdate {
  raw_text: string
  indicators: EditableReportIndicator[]
  confirmed: true
}

export interface CriticalFinding {
  indicator_id: number
  name: string
  value: string
  unit: string | null
  reason: string
  source_text: string
  rule_version: string
}

export interface AbnormalFinding {
  indicator_id: number
  name: string
  value: string
  unit: string | null
  abnormal_flag: AbnormalFlag
  source_text: string
}

export interface ReportEvidence {
  indicator_id: number
  source_text: string
}

export interface ReportInterpretationResult {
  report_id: number
  status: ReportStatus
  report_type: ReportType
  critical_findings: CriticalFinding[]
  abnormal_findings: AbnormalFinding[]
  interpretation: string
  evidence: ReportEvidence[]
  selected_hospital_id: number | null
  followup_department: RecommendedDepartment | null
  disclaimer: string
}

export interface ReportHospitalSelectionResponse {
  report_id: number
  status: 'hospital_selected'
  selected_hospital_id: number
  followup_department_id: null
}

export interface ReportFollowupRecommendation {
  report_id: number
  hospital: { id: number; name: string }
  followup_department: RecommendedDepartment | null
  confidence: number
  reason: string
  alternatives: RecommendedDepartment[]
  citations: KnowledgeCitation[]
  disclaimer: string
}
