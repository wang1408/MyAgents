import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as consultationApi from '@/api/pre-consultations'
import type { ConsultationMessage, ConsultationSummary, DepartmentRecommendation, PreConsultationDetail } from '@/types/consultation'
import { consultationSession } from '@/utils/consultation-session'
import { getConsultationUiPolicy } from '@/utils/consultations'

export const usePreConsultationStore = defineStore('pre-consultation', () => {
  const consultation = ref<PreConsultationDetail | null>(null)
  const loading = ref(false)
  const sending = ref(false)
  const confirming = ref(false)
  const selectingHospital = ref(false)
  const recommending = ref(false)
  const recommendation = ref<DepartmentRecommendation | null>(null)

  const policy = computed(() => consultation.value ? getConsultationUiPolicy(consultation.value.status) : null)

  async function create(): Promise<void> {
    loading.value = true
    try {
      const created = await consultationApi.createPreConsultation()
      consultation.value = { ...created, messages: [], matched_red_flags: [], missing_fields: [], summary: null }
      recommendation.value = null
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
      consultationSession.set(id)
    } finally {
      loading.value = false
    }
  }

  async function restore(): Promise<boolean> {
    const id = consultationSession.get()
    if (!id) return false
    await load(id)
    return true
  }

  async function send(content: string): Promise<void> {
    const current = consultation.value
    if (!current || !getConsultationUiPolicy(current.status).canSendMessage) throw new Error('CONSULTATION_SEND_BLOCKED')
    sending.value = true
    try {
      const response = await consultationApi.sendPreConsultationMessage(current.id, content)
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
    recommending.value = true
    try {
      const result = await consultationApi.getDepartmentRecommendation(current.id)
      if (result.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_RECOMMENDATION')
      recommendation.value = result
      const grounded = result.department !== null && result.citations.length > 0
      consultation.value = {
        ...current,
        status: grounded ? 'department_recommended' : 'hospital_selected',
        recommended_department_id: grounded ? result.department?.id ?? null : null,
      }
    } finally {
      recommending.value = false
    }
  }

  function forget(): void {
    consultation.value = null
    recommendation.value = null
    consultationSession.clear()
  }

  return { consultation, loading, sending, confirming, selectingHospital, recommending, recommendation, policy, create, load, restore, send, confirmSummary, selectHospital, fetchRecommendation, forget }
})
