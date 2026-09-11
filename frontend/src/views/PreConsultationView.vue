<template>
  <section class="consultation-view">
    <div class="consultation-heading">
      <div>
        <p class="eyebrow">预问诊 Agent</p>
        <h1>症状信息采集</h1>
        <p>用于整理就医前信息和危险信号筛查，不提供疾病诊断、处方、用药剂量或最终挂号科室。</p>
      </div>
      <el-button v-if="store.consultation && store.consultation.status !== 'emergency'" :disabled="store.loading || store.sending" @click="startNew">开始新会话</el-button>
    </div>

    <el-alert
      title="本功能不能替代医生诊断。若症状危急或持续加重，请立即联系急救或前往就近急诊。"
      type="warning"
      :closable="false"
      show-icon
    />
    <div class="temporary-memory-note"><el-tag type="info" effect="plain">临时会话</el-tag><span>本次对话仅在短期会话窗口内保留，用于完成当前预问诊；请在会话结束前确认摘要。</span></div>

    <el-alert v-if="errorMessage" class="consultation-error" :title="errorMessage" type="error" :closable="false" show-icon>
      <template #default>
        <el-button v-if="retryAction" size="small" type="danger" plain @click="retry">重试</el-button>
      </template>
    </el-alert>

    <div v-if="store.loading" class="loading-panel"><el-skeleton :rows="7" animated /></div>

    <el-card v-else-if="!store.consultation" class="consultation-start" shadow="never">
      <h2>开始一次预问诊</h2>
      <p>Agent 会每次追问 1～3 个必要问题，并优先检查确定性危险信号。刷新页面后可恢复当前会话。</p>
      <el-button type="primary" :loading="store.loading" @click="createConsultation">创建会话</el-button>
    </el-card>

    <template v-else>
      <div class="consultation-status-row">
        <el-tag :type="store.policy?.tagType" effect="dark" size="large">{{ store.policy?.label }}</el-tag>
        <span>会话 #{{ store.consultation.id }}</span>
        <span>{{ ['hospital_selected', 'department_recommended'].includes(store.consultation.status) ? '科室结果仅用于挂号辅助' : '选择医院前不会显示最终挂号科室' }}</span>
      </div>

      <el-alert
        v-if="store.consultation.status === 'emergency'"
        class="emergency-panel"
        title="危险信号已命中：请停止普通预问诊并立即寻求线下急救帮助"
        type="error"
        :closable="false"
        show-icon
      >
        <template #default>
          <p>系统已锁定普通消息和摘要确认，不能将该状态改回常规流程。</p>
          <ul v-if="store.consultation.matched_red_flags?.length">
            <li v-for="flag in store.consultation.matched_red_flags" :key="flag.code">
              {{ flag.name }}（规则 {{ flag.rule_version }}）
            </li>
          </ul>
        </template>
      </el-alert>

      <el-card class="chat-card" shadow="never">
        <div ref="messagePanel" class="message-stream" aria-live="polite">
          <div v-if="!store.consultation.messages.length" class="agent-welcome">
            <strong>预问诊助手</strong>
            <p>请描述最主要的不适、开始时间以及当前严重程度。例如：“我咳嗽三天，晚上更明显”。</p>
          </div>
          <article v-for="(message, index) in store.consultation.messages" :key="message.id ?? index" :class="['chat-message', `chat-message--${message.role}`]">
            <span>{{ message.role === 'user' ? '你' : '预问诊助手' }}</span>
            <p>{{ message.content || '正在整理你的症状信息…' }}</p>
          </article>
        </div>

        <div class="message-composer">
          <el-input
            v-model="draft"
            type="textarea"
            :rows="3"
            maxlength="1000"
            show-word-limit
            :disabled="!store.policy?.canSendMessage || store.sending"
            :placeholder="store.consultation.status === 'collecting' ? '补充症状信息，不要填写身份证号等无关敏感信息' : '当前状态不能继续发送普通消息'"
            aria-label="预问诊消息"
            @keydown.ctrl.enter.prevent="sendMessage"
          />
          <div class="composer-actions">
            <small>Ctrl + Enter 发送 · 回答仅用于信息整理，不构成诊断</small>
            <el-button type="primary" :loading="store.sending" :disabled="!draft.trim() || !store.policy?.canSendMessage" @click="sendMessage">发送</el-button>
          </div>
        </div>
      </el-card>

      <el-card v-if="store.consultation.status === 'summary_review' && store.consultation.summary" class="summary-card" shadow="never">
        <template #header>
          <div><strong>确认预问诊摘要</strong><p>请修正识别错误后再确认。原始对话不会被覆盖。</p></div>
        </template>
        <el-form label-position="top">
          <div class="summary-grid">
            <el-form-item label="主诉"><el-input v-model="summaryForm.chief_complaint" /></el-form-item>
            <el-form-item label="开始时间"><el-input v-model="summaryForm.onset" /></el-form-item>
            <el-form-item label="持续时间"><el-input v-model="summaryForm.duration" /></el-form-item>
            <el-form-item label="严重程度"><el-input v-model="summaryForm.severity" /></el-form-item>
            <el-form-item label="变化趋势"><el-input v-model="summaryForm.trend" /></el-form-item>
            <el-form-item label="伴随症状（逗号分隔）"><el-input v-model="summaryForm.associated_symptoms" /></el-form-item>
            <el-form-item label="既往病史"><el-input v-model="summaryForm.medical_history" /></el-form-item>
            <el-form-item label="过敏史"><el-input v-model="summaryForm.allergies" /></el-form-item>
            <el-form-item label="当前用药"><el-input v-model="summaryForm.current_medications" /></el-form-item>
          </div>
          <el-button type="primary" :loading="store.confirming" :disabled="!store.policy?.canConfirmSummary" @click="confirmSummary">确认摘要</el-button>
        </el-form>
      </el-card>

      <el-result v-if="store.consultation.status === 'summary_confirmed'" icon="success" title="预问诊摘要已确认" sub-title="信息采集已经完成。后续选择医院后，系统才会依据该院实际配置匹配科室；当前没有最终科室结论。" />

      <MemoryConfirmation
        v-if="memoryCandidates.length"
        :candidates="memoryCandidates"
        @confirm="confirmMemory"
        @dismiss="dismissMemory"
      />

      <el-card v-if="['summary_confirmed', 'hospital_selected', 'department_recommended'].includes(store.consultation.status)" class="hospital-selection-card" shadow="never">
        <template #header>
          <div><strong>选择目标医院</strong><p>仅从当前医院的启用科室和独立知识库生成建议；切换医院会立即清空旧结果。</p></div>
        </template>
        <el-alert v-if="!hospitalStore.items.length" title="当前没有可复用的附近医院搜索结果。请先查找医院，再返回本页选择。" type="info" :closable="false" show-icon>
          <template #default><RouterLink to="/hospitals"><el-button size="small" type="primary" plain>前往查找医院</el-button></RouterLink></template>
        </el-alert>
        <div v-else class="consultation-hospital-list">
          <article v-for="candidate in hospitalStore.items" :key="candidate.id" :class="['consultation-hospital-option', { 'is-selected': store.consultation.selected_hospital_id === candidate.id }]">
            <div>
              <div class="tag-row"><el-tag :type="hospitalDataTagType(candidate.verification_status)" effect="plain">{{ hospitalDataLabel(candidate.verification_status) }}</el-tag><el-tag v-if="store.consultation.selected_hospital_id === candidate.id" type="success">当前医院</el-tag></div>
              <h3>{{ candidate.name }}</h3>
              <p>{{ formatHospitalType(candidate.hospital_type) }} · {{ candidate.distance_km.toFixed(1) }} 公里</p>
              <small v-if="candidate.matched_capability">候选服务能力：{{ candidate.matched_capability }}。这不是最终科室推荐。</small>
            </div>
            <div class="hospital-option-actions">
              <RouterLink :to="{ name: 'hospital-detail', params: { id: candidate.id } }">查看详情</RouterLink>
              <el-button type="primary" :loading="store.selectingHospital && pendingHospitalId === candidate.id" :disabled="store.selectingHospital || store.recommending" @click="selectHospital(candidate.id)">
                {{ store.consultation.selected_hospital_id === candidate.id ? '重新生成' : '选择并匹配' }}
              </el-button>
            </div>
          </article>
        </div>
        <div v-if="selectedHospital" class="selected-hospital-banner">
          <el-tag :type="hospitalDataTagType(selectedHospital.verification_status)" effect="plain">{{ hospitalDataLabel(selectedHospital.verification_status) }}</el-tag>
          <div><strong>当前医院：{{ selectedHospital.name }}</strong><p>{{ selectedHospital.address }} · {{ selectedHospital.phone }}</p></div>
        </div>
        <div v-if="store.recommending" class="recommendation-loading"><el-skeleton :rows="4" animated /></div>
        <template v-else-if="store.recommendation && store.consultation.selected_hospital_id !== null">
          <div v-if="isGroundedDepartmentRecommendation(store.recommendation, store.consultation.selected_hospital_id)" class="recommendation-result">
            <div class="recommendation-title-row">
              <div><p class="eyebrow">该院科室建议</p><h2>{{ store.recommendation.department?.name }}</h2></div>
              <div class="confidence-badge"><strong>{{ formatRoutingConfidence(store.recommendation.confidence) }}</strong><span>院内科室匹配参考分</span></div>
            </div>
            <el-alert title="该分数仅表示当前医院资料与预问诊摘要的匹配程度，不代表疾病概率、诊断结论或医疗准确率。" type="info" :closable="false" />
            <p>{{ store.recommendation.reason }}</p>
            <dl class="recommendation-details"><dt>位置</dt><dd>{{ store.recommendation.department?.location || '请联系医院确认' }}</dd><dt>门诊时间</dt><dd>{{ store.recommendation.department?.opening_hours || '请联系医院确认' }}</dd></dl>
            <div v-if="store.recommendation.alternatives.length" class="alternative-list"><strong>其他候选</strong><span v-for="(item, index) in store.recommendation.alternatives" :key="item.id ?? index">{{ item.name }}{{ item.reason ? `：${item.reason}` : '' }}</span></div>
            <div class="citation-list"><strong>当前医院资料来源</strong><ul><li v-for="citation in store.recommendation.citations" :key="citation.chunk_id">《{{ citation.document }}》— {{ citation.section }}</li></ul></div>
            <p class="medical-disclaimer">{{ store.recommendation.disclaimer }}</p>
          </div>
          <div v-else class="recommendation-result recommendation-result--ungrounded">
            <el-result icon="warning" title="当前资料不足以确定科室" :sub-title="store.recommendation.reason || `请联系${selectedHospital?.name ?? '当前医院'}导诊台或医院工作人员确认。`" />
            <el-alert title="本次没有可靠的当前医院资料引用，因此系统不会展示科室、匹配分或虚构兜底科室。" type="warning" :closable="false" show-icon />
            <p class="medical-disclaimer">{{ store.recommendation.disclaimer }}</p>
          </div>
        </template>
        <AgentRunPanel v-if="store.decisionRun" :run="store.decisionRun" :events="store.decisionEvents" />
      </el-card>
    </template>
  </section>
</template>

<script setup lang="ts">
import { nextTick, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getApiErrorMessage } from '@/api/client'
import { getHospital } from '@/api/hospitals'
import { useHospitalStore } from '@/stores/hospitals'
import { usePreConsultationStore } from '@/stores/pre-consultation'
import AgentRunPanel from '@/components/AgentRunPanel.vue'
import MemoryConfirmation from '@/components/MemoryConfirmation.vue'
import * as memoryApi from '@/api/memory'
import type { ConsultationSummary } from '@/types/consultation'
import type { HospitalDetail } from '@/types/hospital'
import { formatRoutingConfidence, isGroundedDepartmentRecommendation, splitListInput } from '@/utils/consultations'
import { formatHospitalType, hospitalDataLabel, hospitalDataTagType } from '@/utils/hospitals'

type RetryAction = 'restore' | 'create' | 'send' | 'confirm' | 'select' | 'recommend'

const store = usePreConsultationStore()
const hospitalStore = useHospitalStore()
const draft = ref('')
const errorMessage = ref('')
const retryAction = ref<RetryAction | null>(null)
const messagePanel = ref<HTMLElement | null>(null)
const selectedHospital = ref<HospitalDetail | null>(null)
const pendingHospitalId = ref<number | null>(null)
const retryHospitalId = ref<number | null>(null)
const summaryForm = reactive({ chief_complaint: '', onset: '', duration: '', severity: '', trend: '', associated_symptoms: '', medical_history: '', allergies: '', current_medications: '' })
const memoryCandidates = ref<Array<{ id: string | number; field: string; value: string }>>([])

function showError(error: unknown, action: RetryAction) {
  const message = getApiErrorMessage(error)
  errorMessage.value = message
  // A TTL session cannot be retried with its old id. Start a fresh short-lived
  // session instead; the unsent draft remains available for one click resend.
  retryAction.value = message.includes('会话不存在或已过期') ? 'create' : action
}

function fillSummary(summary: ConsultationSummary | null) {
  if (!summary) return
  summaryForm.chief_complaint = String(summary.chief_complaint ?? '')
  summaryForm.onset = String(summary.onset ?? '')
  summaryForm.duration = String(summary.duration ?? '')
  summaryForm.severity = String(summary.severity ?? '')
  summaryForm.trend = String(summary.trend ?? '')
  summaryForm.associated_symptoms = Array.isArray(summary.associated_symptoms) ? summary.associated_symptoms.join('，') : ''
  summaryForm.medical_history = String(summary.medical_history ?? '')
  summaryForm.allergies = String(summary.allergies ?? '')
  summaryForm.current_medications = String(summary.current_medications ?? '')
}

async function scrollToLatest() {
  await nextTick()
  if (messagePanel.value) messagePanel.value.scrollTop = messagePanel.value.scrollHeight
}

async function createConsultation() {
  errorMessage.value = ''
  retryAction.value = null
  try { await store.create() } catch (error) { showError(error, 'create') }
}

async function startNew() {
  draft.value = ''
  await createConsultation()
}

async function sendMessage() {
  const content = draft.value.trim()
  if (!content || store.sending || !store.policy?.canSendMessage) return
  errorMessage.value = ''
  retryAction.value = null
  try {
    await store.send(content)
    draft.value = ''
    fillSummary(store.consultation?.summary ?? null)
    await scrollToLatest()
  } catch (error) {
    showError(error, 'send')
  }
}

async function confirmSummary() {
  if (!store.policy?.canConfirmSummary) return
  const original = store.consultation?.summary ?? {}
  const edited: ConsultationSummary = {
    ...original,
    chief_complaint: summaryForm.chief_complaint.trim(),
    onset: summaryForm.onset.trim(),
    duration: summaryForm.duration.trim(),
    severity: summaryForm.severity.trim(),
    trend: summaryForm.trend.trim(),
    associated_symptoms: splitListInput(summaryForm.associated_symptoms),
    medical_history: summaryForm.medical_history.trim(),
    allergies: summaryForm.allergies.trim(),
    current_medications: summaryForm.current_medications.trim(),
  }
  errorMessage.value = ''
  retryAction.value = null
  try {
    await store.confirmSummary(edited)
    await loadMemoryCandidates()
  } catch (error) { showError(error, 'confirm') }
}

async function loadMemoryCandidates() {
  try {
    const candidates = await memoryApi.getMemoryCandidates()
    memoryCandidates.value = candidates.map((item) => ({ id: item.id, field: item.key, value: item.value }))
  } catch {
    // Memory is an optional consent surface; a transient failure must not
    // block the already-confirmed consultation.
    memoryCandidates.value = []
  }
}

async function confirmMemory(candidates: Array<{ id: string | number; field: string; value: string }>) {
  await Promise.all(candidates.map((candidate) => memoryApi.confirmMemoryCandidate(String(candidate.id))))
  memoryCandidates.value = memoryCandidates.value.filter((item) => !candidates.some((candidate) => candidate.id === item.id))
}

async function dismissMemory() {
  await Promise.all(memoryCandidates.value.map((candidate) => memoryApi.dismissMemoryCandidate(String(candidate.id))))
  memoryCandidates.value = []
}

async function fetchRecommendation() {
  errorMessage.value = ''
  retryAction.value = null
  try { await store.fetchRecommendation() } catch (error) { showError(error, 'recommend') }
}

async function selectHospital(hospitalId: number) {
  pendingHospitalId.value = hospitalId
  retryHospitalId.value = hospitalId
  selectedHospital.value = null
  errorMessage.value = ''
  retryAction.value = null
  try {
    await store.selectHospital(hospitalId)
    selectedHospital.value = await getHospital(hospitalId)
    await fetchRecommendation()
  } catch (error) {
    showError(error, 'select')
  } finally {
    pendingHospitalId.value = null
  }
}

async function retry() {
  if (retryAction.value === 'restore') return restore()
  if (retryAction.value === 'create') return createConsultation()
  if (retryAction.value === 'send') return sendMessage()
  if (retryAction.value === 'confirm') return confirmSummary()
  if (retryAction.value === 'select' && retryHospitalId.value !== null) return selectHospital(retryHospitalId.value)
  if (retryAction.value === 'recommend') return fetchRecommendation()
}

async function restore() {
  errorMessage.value = ''
  retryAction.value = null
  try {
    await store.restore()
    fillSummary(store.consultation?.summary ?? null)
    if (store.consultation?.selected_hospital_id) {
      selectedHospital.value = await getHospital(store.consultation.selected_hospital_id)
      await fetchRecommendation()
    }
    if (store.consultation?.status === 'summary_confirmed') await loadMemoryCandidates()
    await scrollToLatest()
  } catch (error) {
    showError(error, 'restore')
  }
}

watch(() => store.consultation?.summary ?? null, (summary) => fillSummary(summary))
// Scroll during token arrival, not only after the complete response.
watch(() => store.consultation?.messages.at(-1)?.content, scrollToLatest)
onMounted(restore)
</script>
