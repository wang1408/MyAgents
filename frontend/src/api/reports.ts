import { apiClient } from './client'
import type {
  ReportCreated,
  ReportExtraction,
  ReportExtractionUpdate,
  ReportFollowupRecommendation,
  ReportHospitalSelectionResponse,
  ReportInterpretationResult,
} from '@/types/report'
import type { AgentRun } from '@/types/agent-run'

export async function createReportInterpretation(file: File): Promise<ReportCreated> {
  const body = new FormData()
  body.append('file', file)
  const { data } = await apiClient.post<ReportCreated>('/report-interpretations', body, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function getReportExtraction(id: number): Promise<ReportExtraction> {
  const { data } = await apiClient.get<ReportExtraction>(`/report-interpretations/${id}/extraction`)
  return data
}

export async function updateReportExtraction(id: number, request: ReportExtractionUpdate): Promise<ReportExtraction> {
  const { data } = await apiClient.put<ReportExtraction>(`/report-interpretations/${id}/extraction`, request)
  return data
}

export async function getReportResult(id: number): Promise<ReportInterpretationResult> {
  const { data } = await apiClient.get<ReportInterpretationResult>(`/report-interpretations/${id}/result`)
  return data
}

export async function selectReportHospital(id: number, hospitalId: number): Promise<ReportHospitalSelectionResponse> {
  const { data } = await apiClient.post<ReportHospitalSelectionResponse>(`/report-interpretations/${id}/hospital-selection`, { hospital_id: hospitalId })
  return data
}

export async function getReportFollowupDepartment(id: number): Promise<ReportFollowupRecommendation> {
  const { data } = await apiClient.get<ReportFollowupRecommendation>(`/report-interpretations/${id}/followup-department`)
  return data
}

export async function createReportFollowupDecisionRun(id: number): Promise<AgentRun> {
  const { data } = await apiClient.post<AgentRun>(`/report-interpretations/${id}/followup-decision-runs`)
  return data
}
