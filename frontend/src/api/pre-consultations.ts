import { apiClient, UserFacingError } from './client'
import { tokenStorage } from '@/utils/token-storage'
import type {
  ConsultationMessageResponse,
  DepartmentRecommendation,
  HospitalSelectionResponse,
  PreConsultation,
  PreConsultationDetail,
  SummaryUpdateRequest,
  SummaryUpdateResponse,
} from '@/types/consultation'
import type { AgentRun } from '@/types/agent-run'

export async function createPreConsultation(): Promise<PreConsultation> {
  const { data } = await apiClient.post<PreConsultation>('/pre-consultations', {})
  return data
}

export async function sendPreConsultationMessage(id: number, content: string): Promise<ConsultationMessageResponse> {
  const { data } = await apiClient.post<ConsultationMessageResponse>(`/pre-consultations/${id}/messages`, { content })
  return data
}

interface StreamEvent {
  event: string
  data: string
}

function parseSseFrame(frame: string): StreamEvent | null {
  // SSE may contain comments and multiple data lines; ignore protocol metadata.
  let event = 'message'
  const data: string[] = []
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
  }
  return data.length ? { event, data: data.join('\n') } : null
}

export async function streamPreConsultationMessage(
  id: number,
  content: string,
  onToken: (token: string) => void,
): Promise<ConsultationMessageResponse> {
  /** Consume POST-based SSE because EventSource cannot send JSON or auth headers. */
  const baseUrl = String(apiClient.defaults.baseURL ?? '/api/v1').replace(/\/$/, '')
  const token = tokenStorage.get()
  const response = await fetch(`${baseUrl}/pre-consultations/${id}/messages/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ content }),
  })
  if (!response.ok || !response.body) throw new Error('PRECONSULT_STREAM_UNAVAILABLE')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let completed: ConsultationMessageResponse | null = null
  while (true) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, '\n')
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''
    for (const rawFrame of frames) {
      const frame = parseSseFrame(rawFrame)
      if (!frame) continue
      if (frame.event === 'token') {
        // The server uses a JSON envelope so token events can evolve without
        // making the client parse Python reprs. Accept plain text for older
        // deployments as well.
        try {
          const tokenPayload = JSON.parse(frame.data) as { text?: string }
          onToken(tokenPayload.text ?? frame.data)
        } catch {
          onToken(frame.data)
        }
      }
      if (frame.event === 'done') completed = JSON.parse(frame.data) as ConsultationMessageResponse
      if (frame.event === 'error') {
        const detail = JSON.parse(frame.data) as { message?: string }
        throw new UserFacingError(detail.message ?? '预问诊回复生成失败，请稍后重试')
      }
    }
    if (done) break
  }
  if (!completed) throw new Error('PRECONSULT_STREAM_INCOMPLETE')
  return completed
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

export async function createDepartmentDecisionRun(id: number): Promise<AgentRun> {
  const { data } = await apiClient.post<AgentRun>(`/pre-consultations/${id}/department-decision-runs`)
  return data
}
