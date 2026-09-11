import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { AxiosError } from 'axios'

import * as consultationApi from '@/api/pre-consultations'
import * as agentRunApi from '@/api/agent-runs'
import type { ConsultationMessage, ConsultationSummary, DepartmentRecommendation, PreConsultationDetail } from '@/types/consultation'
import type { AgentRun, AgentRunEvent } from '@/types/agent-run'
import { consultationSession } from '@/utils/consultation-session'
import { getConsultationUiPolicy, isGroundedDepartmentRecommendation } from '@/utils/consultations'

export const usePreConsultationStore = defineStore('pre-consultation', () => {
  const consultation = ref<PreConsultationDetail | null>(null)
  const loading = ref(false)
  const sending = ref(false)
  const confirming = ref(false)
  const selectingHospital = ref(false)
  const recommending = ref(false)
  const recommendation = ref<DepartmentRecommendation | null>(null)
  const decisionRun = ref<AgentRun | null>(null)
  const decisionEvents = ref<AgentRunEvent[]>([])

  const policy = computed(() => consultation.value ? getConsultationUiPolicy(consultation.value.status) : null)

  async function create(): Promise<void> {
    loading.value = true
    try {
      const created = await consultationApi.createPreConsultation()
      consultation.value = { ...created, messages: [], matched_red_flags: [], missing_fields: [], summary: null }
      recommendation.value = null
      decisionRun.value = null
      decisionEvents.value = []
      consultationSession.set(created.id)
    } finally {
      loading.value = false
    }
  }

  async function load(id: number): Promise<void> {
    loading.value = true
    try {
      const detail = await consultationApi.getPreConsultation(id)
      const latestAssessment = detail.risk_assessments?.[detail.risk_assessments.length - 1]
      consultation.value = {
        ...detail,
        messages: detail.messages ?? [],
        summary: detail.summary ?? null,
        matched_red_flags: detail.matched_red_flags ?? latestAssessment?.matched_rules ?? [],
      }
      recommendation.value = null
      decisionRun.value = null
      decisionEvents.value = []
      consultationSession.set(id)
    } finally {
      loading.value = false
    }
  }

  async function restore(): Promise<boolean> {
    const id = consultationSession.get()
    if (!id) return false
    try {
      await load(id)
      return true
    } catch (error) {
      // A TTL session naturally disappears after expiry or a development
      // restart. It must not trap the UI in an unrecoverable 404 state.
      if (error instanceof AxiosError && error.response?.status === 404) {
        forget()
        return false
      }
      throw error
    }
  }

  async function send(content: string): Promise<void> {
    const current = consultation.value
    if (!current || !getConsultationUiPolicy(current.status).canSendMessage) throw new Error('CONSULTATION_SEND_BLOCKED')
    // A Ctrl+Enter and a button click can arrive in the same render tick.
    // Keep one authoritative turn per short-lived session.
    if (sending.value) return
    sending.value = true
    // Optimistic rows make the user's message visible before the model responds.
    consultation.value = {
      ...current,
      messages: [...current.messages, { role: 'user', content }, { role: 'assistant', content: '' }],
    }
    try {
      const onToken = (token: string) => {
          const active = consultation.value
          if (!active) return
          const messages = [...active.messages]
          const last = messages.at(-1)
          if (last?.role === 'assistant') {
            // Immutable replacement guarantees Vue observes every streamed chunk.
            messages[messages.length - 1] = { ...last, content: last.content + token }
            consultation.value = { ...active, messages }
          }
        }
      // Fallback keeps older embedded clients and isolated test doubles compatible.
      const response = consultationApi.streamPreConsultationMessage
        ? await consultationApi.streamPreConsultationMessage(current.id, content, onToken)
        : await consultationApi.sendPreConsultationMessage(current.id, content)
      const appended: ConsultationMessage[] = [
        ...current.messages,
        { role: 'user', content },
        { role: 'assistant', content: response.agent_reply },
      ]
      consultation.value = {
        ...current,
        status: response.status,
        risk_level: response.risk_level,
        messages: appended,
        matched_red_flags: response.matched_red_flags,
        missing_fields: response.missing_fields,
        summary: response.summary,
      }
    } catch (error) {
      // A proxy can close a valid SSE response after the server has completed
      // the turn. Re-read the short-lived session before reporting failure so
      // the user never has to resend the same medical information.
      try {
        const remote = await consultationApi.getPreConsultation(current.id)
        const remoteMessages = remote.messages ?? []
        if (remoteMessages.at(-1)?.role === 'assistant') {
          const latestAssessment = remote.risk_assessments?.at(-1)
          consultation.value = {
            ...remote,
            messages: remoteMessages,
            summary: remote.summary ?? null,
            matched_red_flags: remote.matched_red_flags ?? latestAssessment?.matched_rules ?? [],
          }
          return
        }
      } catch {
        // Keep the original stream error; recovery is best-effort only.
      }
      // Remove the empty assistant placeholder but retain one local user row.
      consultation.value = {
        ...current,
        messages: [...current.messages, { role: 'user', content }],
      }
      throw error
    } finally {
      sending.value = false
    }
  }

  async function confirmSummary(summary: ConsultationSummary): Promise<void> {
    const current = consultation.value
    if (!current || !getConsultationUiPolicy(current.status).canConfirmSummary) throw new Error('CONSULTATION_CONFIRM_BLOCKED')
    confirming.value = true
    try {
      const updated = await consultationApi.updatePreConsultationSummary(current.id, { summary, confirmed: true })
      consultation.value = {
        ...current,
        ...updated,
        status: 'summary_confirmed',
        messages: updated.messages ?? current.messages,
        summary: updated.summary ?? summary,
      }
    } finally {
      confirming.value = false
    }
  }

  async function selectHospital(hospitalId: number): Promise<void> {
    const current = consultation.value
    if (!current || !['summary_confirmed', 'hospital_selected', 'department_recommended'].includes(current.status)) throw new Error('CONSULTATION_HOSPITAL_SELECTION_BLOCKED')
    recommendation.value = null
    decisionRun.value = null
    decisionEvents.value = []
    selectingHospital.value = true
    try {
      const response = await consultationApi.selectConsultationHospital(current.id, hospitalId)
      consultation.value = {
        ...current,
        status: response.status,
        selected_hospital_id: response.selected_hospital_id,
        recommended_department_id: null,
      }
    } finally {
      selectingHospital.value = false
    }
  }

  async function fetchRecommendation(): Promise<void> {
    const current = consultation.value
    const selectedHospitalId = current?.selected_hospital_id
    if (!current || !['hospital_selected', 'department_recommended'].includes(current.status) || selectedHospitalId === null) throw new Error('CONSULTATION_RECOMMENDATION_BLOCKED')
    recommendation.value = null
    decisionRun.value = null
    decisionEvents.value = []
    recommending.value = true
    try {
      // The decision-run contract is the product path. Keep the old read
      // endpoint only as a compatibility bridge for older shells/test doubles
      // that have not exposed the run API yet.
      const createDecisionRun = Reflect.has(consultationApi, 'createDepartmentDecisionRun')
        ? consultationApi.createDepartmentDecisionRun
        : undefined
      if (typeof createDecisionRun !== 'function') {
        const legacy = await consultationApi.getDepartmentRecommendation(current.id)
        if (legacy.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_RECOMMENDATION')
        recommendation.value = legacy
        const grounded = isGroundedDepartmentRecommendation(legacy, selectedHospitalId)
        consultation.value = {
          ...current,
          status: grounded ? 'department_recommended' : 'hospital_selected',
          recommended_department_id: grounded ? legacy.department?.id ?? null : null,
        }
        return
      }
      const result = await createDecisionRun(current.id)
      decisionRun.value = result
      decisionEvents.value = await agentRunApi.getAgentRunEvents(result.id)
      const resultData = result.result ?? {}
      const department = resultData.department ?? null
      const citations = resultData.citations ?? result.citations
      const legacy: DepartmentRecommendation = {
        consultation_id: current.id,
        hospital: resultData.hospital ?? { id: selectedHospitalId as number, name: '当前医院' },
        department,
        confidence: Number(resultData.confidence ?? 0),
        reason: String(resultData.reason ?? '当前医院资料不足以确定具体科室'),
        alternatives: (resultData.alternatives ?? []).map((item) => ({ ...item, reason: item.reason ?? undefined })),
        citations,
        disclaimer: String(resultData.disclaimer ?? '该结果用于辅助选择挂号科室，不构成疾病诊断。'),
      }
      if (legacy.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_RECOMMENDATION')
      recommendation.value = legacy
      const grounded = result.status === 'completed' && result.review_verdict === 'approved' && isGroundedDepartmentRecommendation(legacy, selectedHospitalId)
      consultation.value = {
        ...current,
        status: grounded ? 'department_recommended' : 'hospital_selected',
        recommended_department_id: grounded ? legacy.department?.id ?? null : null,
      }
    } finally {
      recommending.value = false
    }
  }

  function forget(): void {
    consultation.value = null
    recommendation.value = null
    decisionRun.value = null
    decisionEvents.value = []
    consultationSession.clear()
  }

  return { consultation, loading, sending, confirming, selectingHospital, recommending, recommendation, decisionRun, decisionEvents, policy, create, load, restore, send, confirmSummary, selectHospital, fetchRecommendation, forget }
})
