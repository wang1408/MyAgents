<template>
  <section class="knowledge-admin-view">
    <div class="admin-hero">
      <div>
        <p class="eyebrow">医院知识库管理</p>
        <h1>让院内资料保持可追溯</h1>
        <p>上传的文件仅归入当前授权医院；处理完成后才会用于该院知识检索。</p>
      </div>
      <el-tag type="success" effect="dark">{{ auth.user?.role === 'platform_admin' ? '平台管理员' : '医院知识库管理员' }}</el-tag>
    </div>

    <el-alert title="请仅上传已经审核、允许用于患者服务的院内资料，避免包含患者个人信息。" type="warning" :closable="false" show-icon />

    <el-card class="admin-upload-card" shadow="never">
      <template #header><div><strong>上传资料</strong><p>支持 PDF、Word 和常见文本格式，可一次选择多个文件。</p></div></template>
      <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
      <div class="admin-form-grid">
        <el-form-item v-if="auth.user?.role === 'platform_admin'" label="医院编号">
          <el-input-number v-model="hospitalId" :min="1" :precision="0" placeholder="必填" />
        </el-form-item>
        <el-form-item label="关联科室编号（可选）">
          <el-input-number v-model="departmentId" :min="1" :precision="0" placeholder="不关联具体科室" />
        </el-form-item>
        <el-form-item label="官方来源 URL"><el-input v-model="sourceUrl" placeholder="https://医院官方域名/…" /></el-form-item>
        <el-form-item label="来源发布时间"><el-date-picker v-model="sourcePublishedAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" /></el-form-item>
        <el-form-item label="核验日期"><el-date-picker v-model="verifiedAt" type="datetime" value-format="YYYY-MM-DDTHH:mm:ssZ" /></el-form-item>
        <el-form-item label="失效日期（可选）"><el-date-picker v-model="expiresAt" type="date" value-format="YYYY-MM-DD" /></el-form-item>
      </div>
      <label class="knowledge-file-picker" for="knowledge-files">
        <input id="knowledge-files" ref="fileInput" type="file" multiple accept=".pdf,.doc,.docx,.txt,.md,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown" @change="selectFiles" />
        <strong>{{ files.length ? `已选择 ${files.length} 个文件` : '选择知识库文件' }}</strong>
        <small>{{ files.length ? files.map((file) => file.name).join('、') : 'PDF、DOC、DOCX、TXT、MD' }}</small>
      </label>
      <div class="admin-upload-actions">
        <small v-if="auth.user?.role !== 'platform_admin'">文件将自动归入当前管理员绑定的医院。</small>
        <el-button type="primary" :loading="uploading" :disabled="!canUpload" @click="upload">上传并处理</el-button>
      </div>
    </el-card>

    <el-card class="admin-document-card" shadow="never">
      <template #header><div class="document-card-heading"><div><strong>已上传资料</strong><p>处理中的文件暂不会进入知识库检索。</p></div><el-button link type="primary" :loading="loading" @click="load">刷新</el-button></div></template>
      <el-skeleton v-if="loading" :rows="4" animated />
      <el-empty v-else-if="!documents.length" description="尚未上传资料" />
      <div v-else class="knowledge-document-list">
        <article v-for="document in documents" :key="document.id" class="knowledge-document-row">
          <div class="document-file-mark">文</div>
          <div class="document-main"><strong>{{ document.title || document.file_name }}</strong><p>{{ document.file_name }} · {{ document.content_type || '未知格式' }}</p><small>上传于 {{ formatDate(document.created_at) }}{{ document.department_id ? ` · 科室 #${document.department_id}` : ' · 全院资料' }}</small></div>
          <div class="document-actions"><el-tag :type="statusType(document.status)" effect="plain">{{ statusLabel(document.status) }}</el-tag><el-button link type="danger" :loading="deletingId === document.id" @click="remove(document)">移除</el-button></div>
        </article>
      </div>
    </el-card>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deleteKnowledgeDocument, listKnowledgeDocuments, uploadKnowledgeDocuments } from '@/api/knowledge-base'
import { getApiErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type { KnowledgeBaseDocument } from '@/types/knowledge-base'

const auth = useAuthStore()
const documents = ref<KnowledgeBaseDocument[]>([])
const files = ref<File[]>([])
const fileInput = ref<HTMLInputElement | null>(null)
const hospitalId = ref<number | undefined>()
const departmentId = ref<number | undefined>()
const loading = ref(false)
const uploading = ref(false)
const deletingId = ref<number | null>(null)
const errorMessage = ref('')
const isPlatformAdmin = computed(() => auth.user?.role === 'platform_admin')
const sourceUrl = ref('')
const sourcePublishedAt = ref('')
const verifiedAt = ref('')
const expiresAt = ref('')
const canUpload = computed(() => files.value.length > 0 && /^https?:\/\//.test(sourceUrl.value) && Boolean(sourcePublishedAt.value) && Boolean(verifiedAt.value) && (!isPlatformAdmin.value || Boolean(hospitalId.value)))

function selectFiles(event: Event) { files.value = Array.from((event.target as HTMLInputElement).files ?? []) }
function formatDate(value: string) { return new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) }
function statusLabel(status: string) { return ({ active: '可用', processing: '处理中', failed: '处理失败' } as Record<string, string>)[status] ?? status }
function statusType(status: string) { return status === 'active' ? 'success' : status === 'failed' ? 'danger' : 'warning' }

async function load() {
  errorMessage.value = ''
  loading.value = true
  try { documents.value = await listKnowledgeDocuments(isPlatformAdmin.value ? hospitalId.value : undefined) } catch (error) { errorMessage.value = getApiErrorMessage(error) } finally { loading.value = false }
}

async function upload() {
  if (!canUpload.value) return
  errorMessage.value = ''
  uploading.value = true
  try {
    await uploadKnowledgeDocuments({ files: files.value, departmentId: departmentId.value, hospitalId: isPlatformAdmin.value ? hospitalId.value : undefined, sourceUrl: sourceUrl.value.trim(), sourcePublishedAt: sourcePublishedAt.value, verifiedAt: verifiedAt.value, expiresAt: expiresAt.value || undefined })
    files.value = []
    if (fileInput.value) fileInput.value.value = ''
    ElMessage.success('文件已提交处理')
    await load()
  } catch (error) { errorMessage.value = getApiErrorMessage(error) } finally { uploading.value = false }
}

async function remove(document: KnowledgeBaseDocument) {
  try {
    await ElMessageBox.confirm(`确定移除“${document.title || document.file_name}”吗？该操作会使其不再参与知识检索。`, '移除知识库文件', { type: 'warning', confirmButtonText: '移除', cancelButtonText: '取消' })
  } catch { return }
  deletingId.value = document.id
  try {
    await deleteKnowledgeDocument(document.id, isPlatformAdmin.value ? hospitalId.value : undefined)
    documents.value = documents.value.filter((item) => item.id !== document.id)
    ElMessage.success('文件已移除')
  } catch (error) { errorMessage.value = getApiErrorMessage(error) } finally { deletingId.value = null }
}

onMounted(load)
</script>
