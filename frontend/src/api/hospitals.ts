import { apiClient } from './client'
import type {
  HospitalDepartmentsResponse,
  HospitalDetail,
  HospitalKnowledgeResponse,
  HospitalRoute,
  HospitalSearchParams,
  NearbyHospitalResponse,
  RouteParams,
} from '@/types/hospital'

export async function searchNearbyHospitals(params: HospitalSearchParams): Promise<NearbyHospitalResponse> {
  const { data } = await apiClient.get<NearbyHospitalResponse>('/hospitals/nearby', { params })
  return data
}

export async function getHospital(id: number): Promise<HospitalDetail> {
  const { data } = await apiClient.get<HospitalDetail>(`/hospitals/${id}`)
  return data
}

export async function getHospitalDepartments(id: number): Promise<HospitalDepartmentsResponse> {
  const { data } = await apiClient.get<HospitalDepartmentsResponse>(`/hospitals/${id}/departments`)
  return data
}

export async function getHospitalRoute(id: number, params: RouteParams): Promise<HospitalRoute> {
  const { data } = await apiClient.get<HospitalRoute>(`/hospitals/${id}/route`, { params })
  return data
}

export async function queryHospitalKnowledge(id: number, question: string): Promise<HospitalKnowledgeResponse> {
  const { data } = await apiClient.post<HospitalKnowledgeResponse>(`/hospitals/${id}/knowledge/query`, { question })
  return data
}
