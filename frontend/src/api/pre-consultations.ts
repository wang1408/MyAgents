import { apiClient } from './client'
import type {
  ConsultationMessageResponse,
  DepartmentRecommendation,
  HospitalSelectionResponse,
  PreConsultation,
  PreConsultationDetail,
  SummaryUpdateRequest,
  SummaryUpdateResponse,
} from '@/types/consultation'

export async function createPreConsultation(): Promise<PreConsultation> {
  const { data } = await apiClient.post<PreConsultation>('/pre-consultations', {})
  return data
}

export async function sendPreConsultationMessage(id: number, content: string): Promise<ConsultationMessageResponse> {
  const { data } = await apiClient.post<ConsultationMessageResponse>(`/pre-consultations/${id}/messages`, { content })
  return data
}

export async function getPreConsultation(id: number): Promise<PreConsultationDetail> {
  const { data } = await apiClient.get<PreConsultationDetail>(`/pre-consultations/${id}`)
  return data
}

export async function updatePreConsultationSummary(id: number, request: SummaryUpdateRequest): Promise<SummaryUpdateResponse> {
  const { data } = await apiClient.put<SummaryUpdateResponse>(`/pre-consultations/${id}/summary`, request)
  return data
}

export async function selectConsultationHospital(id: number, hospitalId: number): Promise<HospitalSelectionResponse> {
  const { data } = await apiClient.post<HospitalSelectionResponse>(`/pre-consultations/${id}/hospital-selection`, { hospital_id: hospitalId })
  return data
}

export async function getDepartmentRecommendation(id: number): Promise<DepartmentRecommendation> {
  const { data } = await apiClient.get<DepartmentRecommendation>(`/pre-consultations/${id}/department-recommendation`)
  return data
}
