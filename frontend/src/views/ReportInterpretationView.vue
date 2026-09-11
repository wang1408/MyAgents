<template>
  <section class="report-view">
    <div class="consultation-heading">
      <div>
        <p class="eyebrow">报告解读 Agent</p>
        <h1>检查报告解读</h1>
        <p>先核对报告文字和机器提取指标，再生成可追溯的通俗解释。异常指标不等于疾病确诊。</p>
      </div>
      <el-button v-if="store.reportId" :disabled="isBusy" @click="startNew">解读新报告</el-button>
    </div>

    <el-alert title="本功能不提供诊断、处方、具体用药剂量或停药建议；危急不适请立即线下就医。" type="warning" :closable="false" show-icon />
    <el-alert v-if="errorMessage" class="consultation-error" :title="errorMessage" type="error" :closable="false" show-icon>
      <template #default><el-button v-if="retryAction" size="small" type="danger" plain @click="retry">重试</el-button></template>
    </el-alert>

    <div v-if="store.loading" class="loading-panel report-loading"><el-skeleton :rows="9" animated /></div>

    <el-card v-else-if="!store.reportId" class="report-upload-card" shadow="never">
      <template #header><div><strong>上传报告</strong><p>文件在上传前会检查扩展名、MIME 类型和大小；后端还会校验文件内容。</p></div></template>
      <label class="report-file-picker">
        <input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain" @change="chooseFile" />
        <span>{{ selectedFile?.name || '选择 PDF、PNG、JPG、JPEG 或 TXT 文件' }}</span>
        <small>单个文件不超过 10 MiB；TXT 仅用于演示和可重复测试。</small>
      </label>
      <el-alert v-if="fileError" :title="fileError" type="error" :closable="false" show-icon />
      <div class="form-actions report-upload-actions"><el-button type="primary" :loading="store.uploading" :disabled="!selectedFile || Boolean(fileError)" @click="upload">上传并提取</el-button></div>
    </el-card>

    <template v-else-if="store.extraction">
      <div class="consultation-status-row">
        <el-tag type="success" effect="dark" size="large">{{ store.policy?.label }}</el-tag>
        <span>报告 #{{ store.reportId }}</span>
        <span>{{ store.fileName || '已恢复的报告任务' }}</span>
      </div>

      <el-alert
        v-if="needsManualReview"
        class="report-review-warning"
        title="提取结果包含低置信度内容，必须逐项对照原报告人工确认后才能解读。"
        type="warning"
        :closable="false"
        show-icon
      />

      <div class="report-two-column">
        <el-card class="report-source-card" shadow="never">
          <template #header>
            <div><strong>{{ store.status === 'extraction_review' ? '报告原文提取（只读）' : '已确认的报告文本版本（只读）' }}</strong><p>这是后端保存的文本证据，不是 Agent 解释。</p></div>
          </template>
          <pre class="report-raw-text">{{ store.extraction.raw_text || '未提取到可靠文本，请勿继续生成解读。' }}</pre>
        </el-card>

        <el-card class="report-machine-card" shadow="never">
          <template #header><div><strong>机器提取结果（只读）</strong><p>置信度仅表示文字/字段提取质量，不表示医学风险。</p></div></template>
          <div class="confidence-summary">
            <el-tag :type="confidenceLevel(store.extraction.extraction_confidence).type">{{ confidenceLevel(store.extraction.extraction_confidence).label }}</el-tag>
            <strong>{{ confidencePercent(store.extraction.extraction_confidence) }}</strong>
          </div>
          <article v-for="indicator in store.extraction.indicators" :key="indicator.id" class="machine-indicator">
            <div><strong>{{ indicator.name }}</strong><el-tag :type="confidenceLevel(indicator.extraction_confidence).type" size="small">{{ confidencePercent(indicator.extraction_confidence) }}</el-tag></div>
            <p>{{ indicator.value }} {{ indicator.unit || '单位缺失' }} · {{ formatAbnormalFlag(indicator.abnormal_flag) }}</p>
            <small>原文证据：{{ indicator.source_text || '缺失' }}</small>
          </article>
          <el-empty v-if="!store.extraction.indicators.length" description="没有提取到可确认的指标" />
        </el-card>
      </div>

      <el-card v-if="store.policy?.canConfirmExtraction" class="report-edit-card" shadow="never">
        <template #header><div><strong>用户核对与修正</strong><p>以下内容是你的确认版本，与上方机器提取结果分开保存；请以原报告为准。</p></div></template>
        <el-form label-position="top">
          <el-form-item label="确认后的报告文本"><el-input v-model="editedRawText" type="textarea" :rows="8" aria-label="确认后的报告文本" /></el-form-item>
          <article v-for="(indicator, index) in editedIndicators" :key="index" class="editable-indicator">
            <div class="editable-indicator-title"><strong>用户确认指标 {{ index + 1 }}</strong><el-button link type="danger" @click="editedIndicators.splice(index, 1)">移除</el-button></div>
            <div class="report-edit-grid">
              <el-form-item label="项目名"><el-input v-model="indicator.name" /></el-form-item>
              <el-form-item label="结果原值"><el-input v-model="indicator.value" /></el-form-item>
              <el-form-item label="单位"><el-input v-model="indicator.unit" /></el-form-item>
              <el-form-item label="参考范围下限"><el-input-number v-model="indicator.reference_low" :controls="false" /></el-form-item>
              <el-form-item label="参考范围上限"><el-input-number v-model="indicator.reference_high" :controls="false" /></el-form-item>
              <el-form-item label="参考范围原文"><el-input v-model="indicator.reference_text" /></el-form-item>
            </div>
            <el-form-item label="该指标对应的报告文本证据"><el-input v-model="indicator.source_text" type="textarea" :rows="2" /></el-form-item>
            <el-checkbox v-model="indicator.user_corrected_source">这段证据由我根据原报告人工修正（不再宣称是机器逐字提取）</el-checkbox>
          </article>
          <div class="report-edit-actions">
            <el-button @click="addIndicator">添加用户确认指标</el-button>
            <el-button type="primary" :loading="store.confirming" :disabled="!editedRawText.trim()" @click="confirmExtraction">确认提取结果</el-button>
          </div>
        </el-form>
      </el-card>

      <el-card v-if="store.policy?.canGenerateInterpretation" class="report-action-card" shadow="never">
        <el-result icon="success" title="用户确认已保存" sub-title="下一步将仅依据确认后的文本、指标、单位和参考范围生成解释。">
          <template #extra><el-button type="primary" :loading="store.interpreting" @click="generateInterpretation">生成安全解读</el-button></template>
        </el-result>
      </el-card>

      <template v-if="store.result">
        <el-card class="report-interpretation-card" shadow="never">
          <template #header><div><strong>Agent 通俗解释</strong><p>以下为基于用户确认数据的解释层，不是原报告文字，也不构成诊断。</p></div></template>
          <el-alert v-if="store.result.critical_findings.length" class="critical-findings" title="报告原文或版本化规则提示可能需要立即核对" type="error" :closable="false" show-icon>
            <template #default><ul><li v-for="finding in store.result.critical_findings" :key="`${finding.indicator_id}-${finding.rule_version}`"><strong>{{ finding.name }} {{ finding.value }} {{ finding.unit || '' }}</strong>：{{ finding.reason }}（规则 {{ finding.rule_version }}）<small>证据：{{ finding.source_text }}</small></li></ul></template>
          </el-alert>
          <section v-if="store.result.abnormal_findings.length" class="finding-section">
            <h3>异常标记（不等于疾病确诊）</h3>
            <article v-for="finding in store.result.abnormal_findings" :key="finding.indicator_id"><strong>{{ finding.name }}：{{ finding.value }} {{ finding.unit || '' }}</strong><span>{{ formatAbnormalFlag(finding.abnormal_flag) }}</span><small>用户确认的证据：{{ finding.source_text }}</small></article>
          </section>
          <el-alert v-else title="确认数据中没有可依据报告范围标记的异常项；仍需由医生结合症状和完整报告判断。" type="info" :closable="false" />
          <div class="agent-interpretation"><p>{{ store.result.interpretation }}</p></div>
          <div class="citation-list"><strong>解读事实证据</strong><ul><li v-for="item in store.result.evidence" :key="`${item.indicator_id}-${item.source_text}`">指标 #{{ item.indicator_id }}：{{ item.source_text }}</li></ul></div>
          <p class="medical-disclaimer">{{ store.result.disclaimer }}</p>
        </el-card>

        <el-card v-if="store.policy?.canSelectHospital" class="hospital-selection-card" shadow="never">
          <template #header><div><strong>选择复诊医院</strong><p>选择后才会依据该院实际启用科室和知识证据建议复诊科室；切换医院会清空旧建议和引用。</p></div></template>
          <el-alert v-if="!hospitalStore.items.length" title="没有可复用的附近医院搜索结果，请先查找医院。" type="info" :closable="false" show-icon>
            <template #default><RouterLink to="/hospitals"><el-button size="small" type="primary" plain>前往查找医院</el-button></RouterLink></template>
          </el-alert>
          <div v-else class="consultation-hospital-list">
            <article v-for="hospital in hospitalStore.items" :key="hospital.id" :class="['consultation-hospital-option', { 'is-selected': store.result.selected_hospital_id === hospital.id }]">
              <div><div class="tag-row"><el-tag :type="hospitalDataTagType(hospital.verification_status)" effect="plain">{{ hospitalDataLabel(hospital.verification_status) }}</el-tag><el-tag v-if="store.result.selected_hospital_id === hospital.id" type="success">当前医院</el-tag></div><h3>{{ hospital.name }}</h3><p>{{ hospital.address }}</p></div>
              <el-button type="primary" :loading="store.selectingHospital && pendingHospitalId === hospital.id" :disabled="store.selectingHospital || store.recommending" @click="selectHospital(hospital.id)">{{ store.result.selected_hospital_id === hospital.id ? '重新匹配' : '选择并匹配' }}</el-button>
            </article>
          </div>
          <div v-if="selectedHospital" class="selected-hospital-banner"><el-tag :type="hospitalDataTagType(selectedHospital.verification_status)" effect="plain">{{ hospitalDataLabel(selectedHospital.verification_status) }}</el-tag><div><strong>当前复诊医院：{{ selectedHospital.name }}</strong><p>{{ selectedHospital.address }} · {{ selectedHospital.phone }}</p></div></div>
          <div v-if="store.recommending" class="recommendation-loading"><el-skeleton :rows="4" animated /></div>
          <template v-else-if="store.followupRecommendation && store.result.selected_hospital_id !== null">
            <div v-if="isGroundedFollowupRecommendation(store.followupRecommendation, store.result.selected_hospital_id)" class="recommendation-result">
              <div class="recommendation-title-row"><div><p class="eyebrow">该院复诊科室建议</p><h2>{{ store.followupRecommendation.followup_department?.name }}</h2></div><div class="confidence-badge"><strong>{{ confidencePercent(store.followupRecommendation.confidence) }}</strong><span>院内科室匹配参考分</span></div></div>
              <el-alert title="该分数只表示当前医院资料与确认报告证据的匹配程度，不代表疾病概率或诊断准确率。" type="info" :closable="false" />
              <p>{{ store.followupRecommendation.reason }}</p>
              <dl class="recommendation-details"><dt>位置</dt><dd>{{ formatDepartmentDetail(store.followupRecommendation.followup_department?.location, 'location') }}</dd><dt>门诊时间</dt><dd>{{ formatDepartmentDetail(store.followupRecommendation.followup_department?.opening_hours, 'openingHours') }}</dd></dl>
              <div class="citation-list"><strong>当前医院资料来源</strong><ul><li v-for="citation in store.followupRecommendation.citations" :key="citation.chunk_id">《{{ citation.document }}》— {{ citation.section }}</li></ul></div>
              <p class="medical-disclaimer">{{ store.followupRecommendation.disclaimer }}</p>
            </div>
            <div v-else class="recommendation-result recommendation-result--ungrounded"><el-result icon="warning" title="当前医院资料不足以确定复诊科室" :sub-title="store.followupRecommendation.reason" /><el-alert title="没有可靠的当前医院资料引用，因此系统不会展示科室或匹配分。请联系该院导诊台。" type="warning" :closable="false" show-icon /></div>
          </template>
          <AgentRunPanel v-if="store.decisionRun" :run="store.decisionRun" :events="store.decisionEvents" />
        </el-card>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { getApiErrorMessage } from '@/api/client'
import { getHospital } from '@/api/hospitals'
import { useHospitalStore } from '@/stores/hospitals'
import { useReportInterpretationStore } from '@/stores/report-interpretation'
import AgentRunPanel from '@/components/AgentRunPanel.vue'
import type { EditableReportIndicator, ReportExtractionUpdate } from '@/types/report'
import type { HospitalDetail } from '@/types/hospital'
import { formatDepartmentDetail, hospitalDataLabel, hospitalDataTagType } from '@/utils/hospitals'
import { formatAbnormalFlag, getConfidenceLevel, isGroundedFollowupRecommendation, validateReportFile } from '@/utils/reports'

type RetryAction = 'restore' | 'upload' | 'confirm' | 'interpret' | 'select' | 'recommend'

const store = useReportInterpretationStore()
const hospitalStore = useHospitalStore()
const selectedFile = ref<File | null>(null)
const fileError = ref('')
const errorMessage = ref('')
const retryAction = ref<RetryAction | null>(null)
const retryHospitalId = ref<number | null>(null)
const pendingHospitalId = ref<number | null>(null)
const selectedHospital = ref<HospitalDetail | null>(null)
const editedRawText = ref('')
const editedIndicators = ref<EditableReportIndicator[]>([])
const isBusy = computed(() => store.loading || store.uploading || store.confirming || store.interpreting || store.selectingHospital || store.recommending)
const needsManualReview = computed(() => Boolean(store.extraction && (store.extraction.requires_manual_confirmation || store.extraction.extraction_confidence < 0.75 || store.extraction.indicators.some((item) => item.extraction_confidence < 0.75))))

function confidenceLevel(value: number) { return getConfidenceLevel(value) }
function confidencePercent(value: number) { return `${Math.round(Math.min(1, Math.max(0, value)) * 100)}%` }
function showError(error: unknown, action: RetryAction) { errorMessage.value = getApiErrorMessage(error); retryAction.value = action }

function initializeEditor() {
  if (!store.extraction) return
  editedRawText.value = store.extraction.raw_text
  editedIndicators.value = store.extraction.indicators.map((item) => ({
    name: item.name, value: item.value, unit: item.unit, reference_low: item.reference_low,
    reference_high: item.reference_high, reference_text: item.reference_text, source_text: item.source_text, user_corrected_source: false,
  }))
}

function chooseFile(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0] ?? null
  selectedFile.value = file
  fileError.value = file ? validateReportFile(file) ?? '' : ''
}

async function upload() {
  if (!selectedFile.value) return
  fileError.value = validateReportFile(selectedFile.value) ?? ''
  if (fileError.value) return
  errorMessage.value = ''; retryAction.value = null
  try { await store.upload(selectedFile.value); initializeEditor() } catch (error) { showError(error, 'upload') }
}

function addIndicator() {
  editedIndicators.value.push({ name: '', value: '', unit: null, reference_low: null, reference_high: null, reference_text: null, source_text: '', user_corrected_source: true })
}

async function confirmExtraction() {
  const rawText = editedRawText.value.trim()
  if (!rawText) return
  const invalidEvidence = editedIndicators.value.some((item) => item.source_text.trim() && !rawText.includes(item.source_text.trim()) && !item.user_corrected_source)
  if (invalidEvidence) { errorMessage.value = '无法在确认文本中找到的指标证据，必须明确标记为用户人工修正。'; retryAction.value = null; return }
  const request: ReportExtractionUpdate = { raw_text: rawText, indicators: editedIndicators.value.map((item) => ({ ...item, name: item.name.trim(), value: item.value.trim(), unit: item.unit?.trim() || null, reference_text: item.reference_text?.trim() || null, source_text: item.source_text.trim() })), confirmed: true }
  errorMessage.value = ''; retryAction.value = null
  try { await store.confirmExtraction(request); initializeEditor() } catch (error) { showError(error, 'confirm') }
}

async function generateInterpretation() { errorMessage.value = ''; retryAction.value = null; try { await store.generateInterpretation() } catch (error) { showError(error, 'interpret') } }

async function selectHospital(hospitalId: number) {
  pendingHospitalId.value = hospitalId; retryHospitalId.value = hospitalId; selectedHospital.value = null
  errorMessage.value = ''; retryAction.value = null
  try { await store.selectHospital(hospitalId); selectedHospital.value = await getHospital(hospitalId); await fetchFollowup() } catch (error) { showError(error, 'select') } finally { pendingHospitalId.value = null }
}

async function fetchFollowup() { errorMessage.value = ''; retryAction.value = null; try { await store.fetchFollowupRecommendation() } catch (error) { showError(error, 'recommend') } }

async function restore() {
  errorMessage.value = ''; retryAction.value = null
  try { const restored = await store.restore(); if (restored) { initializeEditor(); const id = store.result?.selected_hospital_id; if (id) selectedHospital.value = await getHospital(id) } } catch (error) { showError(error, 'restore') }
}

function startNew() { store.forget(); selectedFile.value = null; fileError.value = ''; errorMessage.value = ''; retryAction.value = null; selectedHospital.value = null; editedRawText.value = ''; editedIndicators.value = [] }
async function retry() { if (retryAction.value === 'restore') return restore(); if (retryAction.value === 'upload') return upload(); if (retryAction.value === 'confirm') return confirmExtraction(); if (retryAction.value === 'interpret') return generateInterpretation(); if (retryAction.value === 'select' && retryHospitalId.value) return selectHospital(retryHospitalId.value); if (retryAction.value === 'recommend') return fetchFollowup() }

onMounted(restore)
</script>
