export type ConsultationStatus = 'collecting' | 'emergency' | 'summary_review' | 'summary_confirmed' | 'hospital_selected' | 'department_recommended'
export type RiskLevel = 'emergency' | 'urgent' | 'soon' | 'routine' | string | null
export type ConsultationMessageRole = 'user' | 'assistant'

export interface MatchedRedFlag {
  code: string
  name: string
  rule_version: string
}

export interface ConsultationSummary {
  chief_complaint?: string
  onset?: string
  duration?: string
  severity?: string
  trend?: string
  associated_symptoms?: string[]
  medical_history?: string
  allergies?: string
  current_medications?: string
  patient_context?: Record<string, unknown>
  [key: string]: unknown
}

export interface ConsultationMessage {
  id?: number
  role: ConsultationMessageRole
  content: string
  created_at?: string
  structured_data?: Record<string, unknown> | null
}

export interface RiskAssessment {
  id: number
  risk_level: RiskLevel
  matched_rules: MatchedRedFlag[]
  rule_version: string
  created_at: string
}

export interface SummaryRevision {
  revision_number: number
  summary: ConsultationSummary
  confirmed: boolean
  created_at: string
}

export interface PreConsultation {
  id: number
  status: ConsultationStatus
  risk_level: RiskLevel
  selected_hospital_id: number | null
  recommended_department_id: number | null
  created_at: string
  updated_at: string
}

export interface PreConsultationDetail extends PreConsultation {
  messages: ConsultationMessage[]
  matched_red_flags?: MatchedRedFlag[]
  missing_fields?: string[]
  structured_state?: Record<string, unknown>
  risk_assessments?: RiskAssessment[]
  summary_revisions?: SummaryRevision[]
  summary: ConsultationSummary | null
}

export interface ConsultationMessageResponse {
  consultation_id: number
  status: ConsultationStatus
  agent_reply: string
  risk_level: RiskLevel
  matched_red_flags: MatchedRedFlag[]
  missing_fields: string[]
  summary: ConsultationSummary | null
}

export interface SummaryUpdateRequest {
  summary: ConsultationSummary
  confirmed: true
}

export type SummaryUpdateResponse = PreConsultationDetail

export interface HospitalSelectionResponse {
  consultation_id: number
  status: 'hospital_selected'
  selected_hospital_id: number
  recommended_department_id: null
}

export interface KnowledgeCitation {
  document_id: number
  document: string
  section: string
  chunk_id: number
}

export interface RecommendedDepartment {
  id: number
  name: string
  location: string | null
  opening_hours: string | null
}

export interface DepartmentAlternative {
  id?: number
  name?: string
  reason?: string
  [key: string]: unknown
}

export interface DepartmentRecommendation {
  consultation_id: number
  hospital: { id: number; name: string }
  department: RecommendedDepartment | null
  confidence: number
  reason: string
  alternatives: DepartmentAlternative[]
  citations: KnowledgeCitation[]
  disclaimer: string
}
