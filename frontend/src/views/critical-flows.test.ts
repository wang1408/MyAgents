import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it } from 'vitest'
import { vi } from 'vitest'

import PreConsultationView from './PreConsultationView.vue'
import ReportInterpretationView from './ReportInterpretationView.vue'
import { usePreConsultationStore } from '@/stores/pre-consultation'
import { useReportInterpretationStore } from '@/stores/report-interpretation'

vi.mock('@/api/hospitals', () => ({
  getHospital: vi.fn().mockResolvedValue({ id: 2, name: '明德医院', address: '演示路 1 号', phone: '000-0000' }),
}))

vi.mock('@/api/pre-consultations', () => ({
  getDepartmentRecommendation: vi.fn().mockResolvedValue({
    consultation_id: 1, hospital: { id: 2, name: '明德医院' }, department: { id: 9, name: '呼吸科', location: '三层', opening_hours: '工作日' },
    confidence: 0.86, reason: '该院资料与摘要相符', alternatives: [], citations: [{ document_id: 1, document: '科室范围', section: '呼吸科', chunk_id: 3 }], disclaimer: '不构成疾病诊断。',
  }),
}))

const PassThrough = { template: '<div><slot name="header"/><slot/><slot name="extra"/></div>' }
const AlertStub = { props: ['title'], template: '<div>{{ title }}<slot/></div>' }
const TagStub = { template: '<span><slot/></span>' }
const commonStubs = {
  RouterLink: PassThrough,
  ElAlert: AlertStub,
  ElButton: PassThrough,
  ElCard: PassThrough,
  ElEmpty: PassThrough,
  ElResult: { props: ['title', 'subTitle'], template: '<div>{{ title }} {{ subTitle }}<slot name="extra"/></div>' },
  ElSkeleton: PassThrough,
  ElTag: TagStub,
  ElCheckbox: PassThrough,
  ElForm: PassThrough,
  ElFormItem: PassThrough,
  ElInput: PassThrough,
  ElInputNumber: PassThrough,
}

describe('critical safety flow rendering', () => {
  beforeEach(() => { setActivePinia(createPinia()); window.localStorage.clear() })

  it('renders a grounded pre-consultation result as routing evidence, never disease probability', async () => {
    const store = usePreConsultationStore()
    store.consultation = {
      id: 1, status: 'department_recommended', risk_level: 'routine', selected_hospital_id: 2, recommended_department_id: 9,
      created_at: '2026-08-20T10:00:00Z', updated_at: '2026-08-20T10:00:00Z', messages: [], summary: { chief_complaint: '咳嗽' },
    }
    store.recommendation = {
      consultation_id: 1, hospital: { id: 2, name: '明德医院' }, department: { id: 9, name: '呼吸科', location: '三层', opening_hours: '工作日' },
      confidence: 0.86, reason: '该院资料与摘要相符', alternatives: [], citations: [{ document_id: 1, document: '科室范围', section: '呼吸科', chunk_id: 3 }], disclaimer: '不构成疾病诊断。',
    }
    const wrapper = mount(PreConsultationView, { global: { stubs: commonStubs } })
    await flushPromises()
    expect(wrapper.text()).toContain('呼吸科')
    expect(wrapper.text()).toContain('院内科室匹配参考分')
    expect(wrapper.text()).toContain('不代表疾病概率')
    expect(wrapper.text()).toContain('《科室范围》')
    wrapper.unmount()
  })

  it('keeps confirmed evidence, abnormal findings, Agent explanation and hospital evidence visibly separate', async () => {
    const store = useReportInterpretationStore()
    store.reportId = 4
    store.status = 'department_recommended'
    store.extraction = {
      report_id: 4, status: 'department_recommended', report_type: 'laboratory', raw_text: '血红蛋白 90 g/L 参考范围 115-150', extraction_confidence: 1,
      requires_manual_confirmation: false, indicators: [{ id: 10, name: '血红蛋白', value: '90', numeric_value: 90, unit: 'g/L', reference_low: 115, reference_high: 150, reference_text: '115-150', abnormal_flag: 'low', extraction_confidence: 1, source_text: '血红蛋白 90 g/L 参考范围 115-150' }],
    }
    store.result = {
      report_id: 4, status: 'department_recommended', report_type: 'laboratory', critical_findings: [],
      abnormal_findings: [{ indicator_id: 10, name: '血红蛋白', value: '90', unit: 'g/L', abnormal_flag: 'low', source_text: '血红蛋白 90 g/L 参考范围 115-150' }],
      interpretation: '该结果低于报告所列参考范围，请让医生结合完整情况判断。', evidence: [{ indicator_id: 10, source_text: '血红蛋白 90 g/L 参考范围 115-150' }],
      selected_hospital_id: 2, followup_department: { id: 9, name: '血液科', location: '三层', opening_hours: '工作日' }, disclaimer: '该解读不构成诊断。',
    }
    store.followupRecommendation = {
      report_id: 4, hospital: { id: 2, name: '明德医院' }, followup_department: { id: 9, name: '血液科', location: '三层', opening_hours: '工作日' },
      confidence: 0.82, reason: '该院资料与确认报告证据相符', alternatives: [], citations: [{ document_id: 8, document: '复诊范围', section: '血液科', chunk_id: 12 }], disclaimer: '不构成疾病诊断。',
    }
    const wrapper = mount(ReportInterpretationView, { global: { stubs: commonStubs } })
    await flushPromises()
    expect(wrapper.text()).toContain('机器提取结果（只读）')
    expect(wrapper.text()).toContain('Agent 通俗解释')
    expect(wrapper.text()).toContain('异常标记（不等于疾病确诊）')
    expect(wrapper.text()).toContain('解读事实证据')
    expect(wrapper.text()).toContain('院内科室匹配参考分')
    expect(wrapper.text()).toContain('《复诊范围》')
    wrapper.unmount()
  })
})
