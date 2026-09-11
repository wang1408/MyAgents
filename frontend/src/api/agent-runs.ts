import { apiClient } from './client'
import type { AgentRun, AgentRunEvent } from '@/types/agent-run'

export async function getAgentRun(id: string): Promise<AgentRun> {
  const { data } = await apiClient.get<AgentRun>(`/agent-runs/${id}`)
  return data
}

export async function getAgentRunEvents(id: string): Promise<AgentRunEvent[]> {
  const { data } = await apiClient.get<AgentRunEvent[]>(`/agent-runs/${id}/events`)
  return data
}
