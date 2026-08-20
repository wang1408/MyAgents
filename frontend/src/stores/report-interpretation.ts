import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as reportApi from '@/api/reports'
import type {
  ReportExtraction,
  ReportExtractionUpdate,
  ReportFollowupRecommendation,
  ReportInterpretationResult,
  ReportStatus,
} from '@/types/report'
import { reportSession } from '@/utils/report-session'
import { getReportUiPolicy, isGroundedFollowupRecommendation } from '@/utils/reports'

export const useReportInterpretationStore = defineStore('report-interpretation', () => {
  const reportId = ref<number | null>(null)
  const status = ref<ReportStatus | null>(null)
  const fileName = ref('')
  const extraction = ref<ReportExtraction | null>(null)
  const result = ref<ReportInterpretationResult | null>(null)
  const followupRecommendation = ref<ReportFollowupRecommendation | null>(null)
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
    recommending.value = true
    try {
      const recommendation = await reportApi.getReportFollowupDepartment(reportId.value)
      if (recommendation.hospital.id !== selectedHospitalId) throw new Error('CROSS_HOSPITAL_FOLLOWUP_RECOMMENDATION')
      followupRecommendation.value = recommendation
      const grounded = isGroundedFollowupRecommendation(recommendation, selectedHospitalId)
      status.value = grounded ? 'department_recommended' : 'hospital_selected'
      if (result.value) {
        result.value = {
          ...result.value,
          status: status.value,
          followup_department: grounded ? recommendation.followup_department : null,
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
    reportId, status, fileName, extraction, result, followupRecommendation, policy,
    loading, uploading, confirming, interpreting, selectingHospital, recommending,
    upload, load, restore, confirmExtraction, generateInterpretation, selectHospital,
    fetchFollowupRecommendation, forget,
  }
})
