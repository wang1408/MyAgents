import { apiClient } from './client'
import type { KnowledgeBaseDocument, KnowledgeDocumentListResponse, KnowledgeDocumentUploadPayload } from '@/types/knowledge-base'

export async function listKnowledgeDocuments(hospitalId?: number): Promise<KnowledgeBaseDocument[]> {
  const { data } = await apiClient.get<KnowledgeDocumentListResponse | KnowledgeBaseDocument[]>('/knowledge-base/documents', {
    params: hospitalId ? { hospital_id: hospitalId } : undefined,
  })
  return Array.isArray(data) ? data : data.items
}

export async function uploadKnowledgeDocuments(payload: KnowledgeDocumentUploadPayload): Promise<KnowledgeBaseDocument[]> {
  const formData = new FormData()
  payload.files.forEach((file) => formData.append('files', file))
  if (payload.departmentId) formData.append('department_id', String(payload.departmentId))
  if (payload.hospitalId) formData.append('hospital_id', String(payload.hospitalId))
  if (payload.sourceUrl) formData.append('source_url', payload.sourceUrl)
  if (payload.sourcePublishedAt) formData.append('source_published_at', payload.sourcePublishedAt)
  if (payload.verifiedAt) formData.append('verified_at', payload.verifiedAt)
  if (payload.expiresAt) formData.append('expires_at', payload.expiresAt)
  const { data } = await apiClient.post<KnowledgeBaseDocument[] | KnowledgeDocumentListResponse>('/knowledge-base/documents/upload', formData)
  return Array.isArray(data) ? data : data.items
}

export async function deleteKnowledgeDocument(id: number, hospitalId?: number): Promise<void> {
  await apiClient.delete(`/knowledge-base/documents/${id}`, {
    params: hospitalId ? { hospital_id: hospitalId } : undefined,
  })
}
