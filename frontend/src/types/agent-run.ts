export type AgentRunStatus = 'queued' | 'running' | 'awaiting_human' | 'completed' | 'partial' | 'failed' | 'cancelled'

export interface AgentRunCitation {
  chunk_id: number
  document_id: number
  document: string
  section: string
  source_url: string
  verified_at: string | null
}

export interface AgentRun {
  id: string
  status: AgentRunStatus
  task_type: string
  decision_status: string | null
  review_verdict: 'approved' | 'rejected' | 'pending' | string
  handoff_reason: string | null
  department_id: number | null
  citations: AgentRunCitation[]
  result?: {
    hospital?: { id: number; name: string }
    department?: { id: number; name: string; location: string | null; opening_hours: string | null }
    reason?: string
    confidence?: number
    alternatives?: Array<{ id: number; name: string; location: string | null; opening_hours: string | null; reason?: string | null }>
    citations?: AgentRunCitation[]
    disclaimer?: string
  }
  error_code: string | null
  created_at: string
  updated_at: string
}

export interface AgentRunEvent {
  sequence: number
  event_type: string
  payload: Record<string, unknown>
  created_at: string
}
