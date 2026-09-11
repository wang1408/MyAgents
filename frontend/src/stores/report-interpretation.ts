import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as reportApi from '@/api/reports'
import * as agentRunApi from '@/api/agent-runs'
import type {
  ReportExtraction,
  ReportExtractionUpdate,
  ReportFollowupRecommendation,
  ReportInterpretationResult,
  ReportStatus,
} from '@/types/report'
import type { AgentRun, AgentRunEvent } from '@/types/agent-run'
import { reportSession } from '@/utils/report-session'
import { getReportUiPolicy, isGroundedFollowupRecommendation } from '@/utils/reports'

export const useReportInterpretationStore = defineStore('report-interpretation', () => {
  const reportId = ref<number | null>(null)
  const status = ref<ReportStatus | null>(null)
  const fileName = ref('')
  const extraction = ref<ReportExtraction | null>(null)
  const result = ref<ReportInterpretationResult | null>(null)
  const followupRecommendation = ref<ReportFollowupRecommendation | null>(null)
  const decisionRun = ref<AgentRun | null>(null)
  const decisionEvents = ref<AgentRunEvent[]>([])
  const loading = ref(false)
  const uploading = ref(false)
  const confirming = ref(false)
  const interpreting = ref(false)
  const selectingHospital = ref(false)
  const recommending = ref(false)

  const policy = computed(() => status.value ? getReportUiPolicy(status.value) : null)

  function resetResults(): void {
    result.value = null
    followupRecommendation.value = null
    decisionRun.value = null
    decisionEvents.value = []
  }

  async function upload(file: File): Promise<void> {
    uploading.value = true
    try {
      const created = await reportApi.createReportInterpretation(file)
      reportId.value = created.id
      status.value = created.status
      fileName.value = created.file_name
      resetResults()
      extraction.value = await reportApi.getReportExtraction(created.id)
      status.value = extraction.value.status
      reportSession.set(created.id)
    } finally {
      uploading.value = false
    }
  }

  async function load(id: number): Promise<void> {
    loading.value = true
    try {
      const loadedExtraction = await reportApi.getReportExtraction(id)
      reportId.value = id
      extraction.value = loadedExtraction
      status.value = loadedExtraction.status
      result.value = null
      followupRecommendation.value = null
      reportSession.set(id)

      if (['interpreted', 'hospital_selected', 'department_recommended'].includes(loadedExtraction.status)) {
        const loadedResult = await reportApi.getReportResult(id)
        result.value = loadedResult
        status.value = loadedResult.status
        if (['hospital_selected', 'department_recommended'].includes(loadedResult.status) && loadedResult.selected_hospital_id !== null) {
          const recommendation = await reportApi.getReportFollowupDepartment(id)
          if (recommendation.hospital.id !== loadedResult.selected_hospital_id) throw new Error('CROSS_HOSPITAL_FOLLOWUP_RECOMMENDATION')
          followupRecommendation.value = recommendation
          const grounded = isGroundedFollowupRecommendation(recommendation, loadedResult.selected_hospital_id)
          status.value = grounded ? 'department_recommended' : 'hospital_selected'
          result.value = { ...loadedResult, status: status.value, followup_department: grounded ? recommendation.followup_department : null }
        }
      }
    } finally {
      loading.value = false
    }
  }

  async function restore(): Promise<boolean> {
    const id = reportSession.get()
    if (!id) return false
    await load(id)
    return true
  }

  async function confirmExtraction(request: ReportExtractionUpdate): Promise<void> {
    if (!reportId.value || !policy.value?.canConfirmExtraction) throw new Error('REPORT_CONFIRMATION_BLOCKED')
    confirming.value = true
    try {
      const updated = await reportApi.updateReportExtraction(reportId.value, request)
      extraction.value = updated
      status.value = updated.status
      resetResults()
    } finally {
      confirming.value = false
    }
  }

  async function generateInterpretation(): Promise<void> {
    if (!reportId.value || !policy.value?.canGenerateInterpretation) throw new Error('REPORT_INTERPRETATION_BLOCKED')
    interpreting.value = true
    try {
      const generated = await reportApi.getReportResult(reportId.value)
      result.value = generated
      status.value = generated.status
      followupRecommendation.value = null
    } finally {
      interpreting.value = false
    }
  }

  async function selectHospital(hospitalId: number): Promise<void> {
    if (!reportId.value || !policy.value?.canSelectHospital) throw new Error('REPORT_HOSPITAL_SELECTION_BLOCKED')
    followupRecommendation.value = null
    selectingHospital.value = true
    try {
      const selected = await reportApi.selectReportHospital(reportId.value, hospitalId)
      status.value = selected.status
      if (result.value) {
        result.value = { ...result.value, status: selected.status, selected_hospital_id: selected.selected_hospital_id, followup_department: null }
      }
    } finally {
      selectingHospital.value = false
    }
  }

  async function fetchFollowupRecommendation(): Promise<void> {
    const selectedHospitalId = result.value?.selected_hospital_id
    if (!reportId.value || selectedHospitalId === null || selectedHospitalId === undefined || !policy.value?.canRequestFollowup) {
      throw new Error('REPORT_FOLLOWUP_RECOMMENDATION_BLOCKED')
    }
    followupRecommendation.value = null
    decisionRun.value = null
    decisionEvents.value = []
    recommending.value = true
    try {
      const createDecisionRun = Reflect.has(reportApi, 'createReportFollowupDecisionRun')
        ? reportApi.createReportFollowupDecisionRun
        : undefined
      if (typeof createDecisionRun !== 'function') {
        const legacy = await reportApi.getReportFollowupDepartment(reportId.value)
        if (legacy.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_FOLLOWUP_RECOMMENDATION')
        followupRecommendation.value = legacy
        const grounded = isGroundedFollowupRecommendation(legacy, selectedHospitalId)
        status.value = grounded ? 'department_recommended' : 'hospital_selected'
        if (result.value) result.value = { ...result.value, status: status.value, followup_department: grounded ? legacy.followup_department : null }
        return
      }
      const decision = await createDecisionRun(reportId.value)
      decisionRun.value = decision
      decisionEvents.value = await agentRunApi.getAgentRunEvents(decision.id)
      const resultData = decision.result ?? {}
      const legacy: ReportFollowupRecommendation = {
        report_id: reportId.value,
        hospital: resultData.hospital ?? { id: selectedHospitalId as number, name: '当前医院' },
        followup_department: resultData.department ?? null,
        confidence: Number(resultData.confidence ?? 0),
        reason: String(resultData.reason ?? '当前医院资料不足以确定具体复诊科室'),
        alternatives: resultData.alternatives ?? [],
        citations: resultData.citations ?? decision.citations,
        disclaimer: String(resultData.disclaimer ?? '该结果用于辅助选择挂号科室，不构成疾病诊断。'),
      }
      if (legacy.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_FOLLOWUP_RECOMMENDATION')
      followupRecommendation.value = legacy
      const grounded = decision.status === 'completed' && decision.review_verdict === 'approved' && isGroundedFollowupRecommendation(legacy, selectedHospitalId)
      status.value = grounded ? 'department_recommended' : 'hospital_selected'
      if (result.value) {
        result.value = {
          ...result.value,
          status: status.value,
          followup_department: grounded ? legacy.followup_department : null,
        }
      }
    } finally {
      recommending.value = false
    }
  }

  function forget(): void {
    reportId.value = null
    status.value = null
    fileName.value = ''
    extraction.value = null
    resetResults()
    reportSession.clear()
  }

  return {
    reportId, status, fileName, extraction, result, followupRecommendation, decisionRun, decisionEvents, policy,
    loading, uploading, confirming, interpreting, selectingHospital, recommending,
    upload, load, restore, confirmExtraction, generateInterpretation, selectHospital,
    fetchFollowupRecommendation, forget,
  }
})
