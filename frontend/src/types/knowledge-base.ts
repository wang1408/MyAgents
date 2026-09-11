export type KnowledgeDocumentStatus = 'processing' | 'active' | 'failed' | string

export interface KnowledgeBaseDocument {
  id: number
  title: string
  file_name: string
  content_type: string
  status: KnowledgeDocumentStatus
  department_id: number | null
  created_at: string
}

export interface KnowledgeDocumentListResponse {
  items: KnowledgeBaseDocument[]
  total: number
}

export interface KnowledgeDocumentUploadPayload {
  files: File[]
  departmentId?: number
  hospitalId?: number
  sourceUrl?: string
  sourcePublishedAt?: string
  verifiedAt?: string
  expiresAt?: string
}
