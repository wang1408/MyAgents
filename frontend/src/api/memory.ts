import { apiClient } from './client'

export interface MemoryCandidate {
  id: string
  kind: string
  key: string
  value: string
  reason: string
  source_turn_id: string
  created_at: string
}

export interface MemoryActionResponse {
  id: string
  status: string
  persisted: boolean
}

export async function getMemoryCandidates(): Promise<MemoryCandidate[]> {
  const { data } = await apiClient.get<MemoryCandidate[]>('/memory/candidates')
  return data
}

export async function confirmMemoryCandidate(id: string): Promise<MemoryActionResponse> {
  const { data } = await apiClient.post<MemoryActionResponse>(`/memory/candidates/${encodeURIComponent(id)}/confirm`)
  return data
}

export async function dismissMemoryCandidate(id: string): Promise<MemoryActionResponse> {
  const { data } = await apiClient.post<MemoryActionResponse>(`/memory/candidates/${encodeURIComponent(id)}/dismiss`)
  return data
}
