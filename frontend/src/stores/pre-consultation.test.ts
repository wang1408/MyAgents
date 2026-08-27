import { createPinia, setActivePinia } from 'pinia'
import { AxiosError } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as consultationApi from '@/api/pre-consultations'
import { usePreConsultationStore } from './pre-consultation'

vi.mock('@/api/pre-consultations', () => ({
  createPreConsultation: vi.fn(),
  getPreConsultation: vi.fn(),
  sendPreConsultationMessage: vi.fn(),
  streamPreConsultationMessage: vi.fn(),
  updatePreConsultationSummary: vi.fn(),
  selectConsultationHospital: vi.fn(),
  getDepartmentRecommendation: vi.fn(),
}))

const base = {
  id: 1,
  status: 'collecting' as const,
  risk_level: null,
  selected_hospital_id: null,
  recommended_department_id: null,
  created_at: '2026-08-20T09:00:00Z',
  updated_at: '2026-08-20T09:00:00Z',
}

describe('pre-consultation store safety transitions', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
    vi.clearAllMocks()
  })

  it('persists and restores the current conversation', async () => {
    vi.mocked(consultationApi.createPreConsultation).mockResolvedValue(base)
    const first = usePreConsultationStore()
    await first.create()
    expect(window.localStorage.getItem('mediguide.active-pre-consultation-id')).toBe('1')

    setActivePinia(createPinia())
    vi.mocked(consultationApi.getPreConsultation).mockResolvedValue({ ...base, messages: [], summary: null, structured_state: {}, risk_assessments: [], summary_revisions: [] })
    const restored = usePreConsultationStore()
    await expect(restored.restore()).resolves.toBe(true)
    expect(restored.consultation?.id).toBe(1)
  })

  it('forgets an expired session instead of surfacing its expected 404', async () => {
    window.localStorage.setItem('mediguide.active-pre-consultation-id', '1')
    vi.mocked(consultationApi.getPreConsultation).mockRejectedValue(
      new AxiosError('Not Found', 'ERR_BAD_REQUEST', undefined, undefined, {
        data: { detail: { code: 'CONSULTATION_NOT_FOUND' } },
        status: 404,
        statusText: 'Not Found',
        headers: {},
        config: { headers: {} } as never,
      }),
    )
    const store = usePreConsultationStore()

    await expect(store.restore()).resolves.toBe(false)
    expect(store.consultation).toBeNull()
    expect(window.localStorage.getItem('mediguide.active-pre-consultation-id')).toBeNull()
  })

  it('restores emergency rule details from the latest persisted assessment', async () => {
    window.localStorage.setItem('mediguide.active-pre-consultation-id', '1')
    vi.mocked(consultationApi.getPreConsultation).mockResolvedValue({
      ...base,
      status: 'emergency',
      risk_level: 'emergency',
      messages: [],
      summary: null,
      structured_state: {},
      summary_revisions: [],
      risk_assessments: [{ id: 9, risk_level: 'emergency', matched_rules: [{ code: 'BREATHING', name: '呼吸困难', rule_version: '1.0.0' }], rule_version: '1.0.0', created_at: base.updated_at }],
    })
    const store = usePreConsultationStore()
    await store.restore()
    expect(store.consultation?.matched_red_flags?.[0]?.code).toBe('BREATHING')
    expect(store.policy?.isTerminal).toBe(true)
  })

  it('enters emergency terminal state and blocks further messages and summary confirmation', async () => {
    vi.mocked(consultationApi.createPreConsultation).mockResolvedValue(base)
    vi.mocked(consultationApi.streamPreConsultationMessage).mockResolvedValue({
      consultation_id: 1,
      status: 'emergency',
      agent_reply: '请立即联系急救。',
      risk_level: 'emergency',
      matched_red_flags: [{ code: 'CHEST_PAIN', name: '胸痛', rule_version: '1.0.0' }],
      missing_fields: [],
      summary: null,
    })
    const store = usePreConsultationStore()
    await store.create()
    await store.send('胸痛且呼吸困难')
    expect(store.policy).toMatchObject({ canSendMessage: false, canConfirmSummary: false, isTerminal: true })
    await expect(store.send('继续问诊')).rejects.toThrow('CONSULTATION_SEND_BLOCKED')
    await expect(store.confirmSummary({ chief_complaint: '胸痛' })).rejects.toThrow('CONSULTATION_CONFIRM_BLOCKED')
    expect(consultationApi.updatePreConsultationSummary).not.toHaveBeenCalled()
  })

  it('retains the active conversation when the model request fails so it can be retried', async () => {
    vi.mocked(consultationApi.createPreConsultation).mockResolvedValue(base)
    vi.mocked(consultationApi.streamPreConsultationMessage).mockRejectedValue(new Error('MODEL_UNAVAILABLE'))
    const store = usePreConsultationStore()
    await store.create()
    await expect(store.send('咳嗽三天')).rejects.toThrow('MODEL_UNAVAILABLE')
    expect(store.consultation?.id).toBe(1)
    expect(store.consultation?.status).toBe('collecting')
    expect(window.localStorage.getItem('mediguide.active-pre-consultation-id')).toBe('1')
  })

  it('recovers the completed turn when an SSE proxy closes before the done event', async () => {
    vi.mocked(consultationApi.createPreConsultation).mockResolvedValue(base)
    vi.mocked(consultationApi.streamPreConsultationMessage).mockRejectedValue(new Error('PRECONSULT_STREAM_INCOMPLETE'))
    vi.mocked(consultationApi.getPreConsultation).mockResolvedValue({
      ...base,
      messages: [
        { id: 1, role: 'user', content: '胃痛', structured_data: null, created_at: base.created_at },
        { id: 2, role: 'assistant', content: '请说明开始时间。', structured_data: null, created_at: base.updated_at },
      ],
      summary: null,
      structured_state: {},
      risk_assessments: [],
      summary_revisions: [],
    })
    const store = usePreConsultationStore()
    await store.create()
    await expect(store.send('胃痛')).resolves.toBeUndefined()
    expect(store.consultation?.messages).toHaveLength(2)
    expect(store.consultation?.messages.at(-1)?.content).toBe('请说明开始时间。')
  })

  it('ignores a second send while a streamed turn is still active', async () => {
    vi.mocked(consultationApi.createPreConsultation).mockResolvedValue(base)
    let finish!: (value: {
      consultation_id: number; status: 'collecting'; agent_reply: string; risk_level: null
      matched_red_flags: []; missing_fields: []; summary: null
    }) => void
    vi.mocked(consultationApi.streamPreConsultationMessage).mockReturnValue(
      new Promise((resolve) => { finish = resolve }),
    )
    const store = usePreConsultationStore()
    await store.create()
    const first = store.send('胃部难受')
    await store.send('胃部难受')
    expect(consultationApi.streamPreConsultationMessage).toHaveBeenCalledTimes(1)
    finish({ consultation_id: 1, status: 'collecting', agent_reply: '请说明开始时间。', risk_level: null, matched_red_flags: [], missing_fields: [], summary: null })
    await first
  })

  it('clears the old recommendation before switching hospitals, including when switching fails', async () => {
    const store = usePreConsultationStore()
    store.consultation = { ...base, status: 'summary_confirmed', messages: [], summary: { chief_complaint: '咳嗽' } }
    vi.mocked(consultationApi.selectConsultationHospital).mockResolvedValueOnce({ consultation_id: 1, status: 'hospital_selected', selected_hospital_id: 1, recommended_department_id: null })
    vi.mocked(consultationApi.getDepartmentRecommendation).mockResolvedValueOnce({
      consultation_id: 1,
      hospital: { id: 1, name: '明德医院' },
      department: { id: 11, name: '呼吸科', location: '三层', opening_hours: '工作日' },
      confidence: 0.86,
      reason: '资料匹配',
      alternatives: [],
      citations: [{ document_id: 1, document: '接诊范围', section: '呼吸科', chunk_id: 10 }],
      disclaimer: '不构成诊断',
    })
    await store.selectHospital(1)
    await store.fetchRecommendation()
    expect(store.recommendation?.hospital.id).toBe(1)

    vi.mocked(consultationApi.selectConsultationHospital).mockRejectedValueOnce(new Error('HOSPITAL_NOT_FOUND'))
    await expect(store.selectHospital(2)).rejects.toThrow('HOSPITAL_NOT_FOUND')
    expect(store.recommendation).toBeNull()
    expect(store.consultation.selected_hospital_id).toBe(1)
  })

  it('blocks cross-hospital recommendation responses', async () => {
    const store = usePreConsultationStore()
    store.consultation = { ...base, status: 'hospital_selected', selected_hospital_id: 1, messages: [], summary: {} }
    vi.mocked(consultationApi.getDepartmentRecommendation).mockResolvedValue({
      consultation_id: 1,
      hospital: { id: 2, name: '其他医院' },
      department: null,
      confidence: 0,
      reason: '无',
      alternatives: [],
      citations: [],
      disclaimer: '不构成诊断',
    })
    await expect(store.fetchRecommendation()).rejects.toThrow('CROSS_HOSPITAL_RECOMMENDATION')
    expect(store.recommendation).toBeNull()
  })

  it('restores a department-recommended session and can reload its grounded result', async () => {
    window.localStorage.setItem('mediguide.active-pre-consultation-id', '1')
    vi.mocked(consultationApi.getPreConsultation).mockResolvedValue({
      ...base,
      status: 'department_recommended',
      selected_hospital_id: 1,
      recommended_department_id: 11,
      messages: [],
      summary: { chief_complaint: '咳嗽' },
      structured_state: {},
      risk_assessments: [],
      summary_revisions: [],
    })
    vi.mocked(consultationApi.getDepartmentRecommendation).mockResolvedValue({
      consultation_id: 1,
      hospital: { id: 1, name: '明德医院' },
      department: { id: 11, name: '呼吸科', location: '三层', opening_hours: '工作日' },
      confidence: 0.86,
      reason: '该院资料匹配',
      alternatives: [],
      citations: [{ document_id: 1, document: '接诊范围', section: '呼吸科', chunk_id: 10 }],
      disclaimer: '不构成诊断',
    })

    const store = usePreConsultationStore()
    await store.restore()
    await expect(store.fetchRecommendation()).resolves.toBeUndefined()
    expect(store.consultation?.status).toBe('department_recommended')
    expect(store.recommendation?.department?.id).toBe(11)
  })

  it('allows switching hospitals after a recommendation and clears the old result and id', async () => {
    const store = usePreConsultationStore()
    store.consultation = {
      ...base,
      status: 'department_recommended',
      selected_hospital_id: 1,
      recommended_department_id: 11,
      messages: [],
      summary: { chief_complaint: '咳嗽' },
    }
    store.recommendation = {
      consultation_id: 1,
      hospital: { id: 1, name: '明德医院' },
      department: { id: 11, name: '呼吸科', location: null, opening_hours: null },
      confidence: 0.86,
      reason: '该院资料匹配',
      alternatives: [],
      citations: [{ document_id: 1, document: '接诊范围', section: '呼吸科', chunk_id: 10 }],
      disclaimer: '不构成诊断',
    }
    vi.mocked(consultationApi.selectConsultationHospital).mockResolvedValue({
      consultation_id: 1,
      status: 'hospital_selected',
      selected_hospital_id: 2,
      recommended_department_id: null,
    })

    await store.selectHospital(2)
    expect(store.recommendation).toBeNull()
    expect(store.consultation).toMatchObject({ status: 'hospital_selected', selected_hospital_id: 2, recommended_department_id: null })
  })

  it('keeps an explicit no-evidence response without presenting a department or stale id', async () => {
    const store = usePreConsultationStore()
    store.consultation = {
      ...base,
      status: 'department_recommended',
      selected_hospital_id: 1,
      recommended_department_id: 11,
      messages: [],
      summary: { chief_complaint: '不明确不适' },
    }
    vi.mocked(consultationApi.getDepartmentRecommendation).mockResolvedValue({
      consultation_id: 1,
      hospital: { id: 1, name: '明德医院' },
      department: null,
      confidence: 0,
      reason: '当前医院知识库中没有足够证据确定具体科室',
      alternatives: [],
      citations: [],
      disclaimer: '不构成诊断',
    })

    await store.fetchRecommendation()
    expect(store.recommendation).toMatchObject({ department: null, confidence: 0, citations: [] })
    expect(store.consultation).toMatchObject({ status: 'hospital_selected', recommended_department_id: null })
  })
})
