<template>
  <section class="hospital-view">
    <RouterLink class="back-link" to="/hospitals">← 返回附近医院</RouterLink>
    <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
    <template v-if="hospital">
      <div class="detail-hero">
        <div>
          <div class="tag-row"><el-tag :type="hospitalDataTagType(hospital.verification_status)" effect="plain">{{ hospitalDataLabel(hospital.verification_status) }}</el-tag><el-tag v-if="hospital.emergency_available" type="danger" effect="plain">设有急诊</el-tag></div>
          <h1>{{ hospital.name }}</h1>
          <p>{{ formatHospitalType(hospital.hospital_type) }} · {{ hospital.level }}</p>
          <p>{{ hospital.address }} · {{ hospital.phone }}</p><small v-if="hospital.verification_date">核验日期：{{ hospital.verification_date }}</small>
        </div>
        <div class="detail-coordinate">{{ hospital.latitude }}, {{ hospital.longitude }}</div>
      </div>
      <p class="introduction">{{ hospital.introduction }}</p>

      <el-card class="knowledge-card" shadow="never">
        <template #header>
          <div><strong>{{ hospital.name }} · 医院知识问答</strong><p>当前问答仅检索这家医院的演示知识库，不用于诊断、处方或用药建议。</p></div>
        </template>
        <el-alert v-if="knowledgeError" :title="knowledgeError" type="error" :closable="false" show-icon />
        <div class="knowledge-query-form">
          <el-input v-model.trim="knowledgeQuestion" maxlength="500" show-word-limit placeholder="例如：门诊楼几点开放？" aria-label="医院知识问题" @keyup.enter="askKnowledge" />
          <el-button type="primary" :loading="knowledgeLoading" :disabled="!knowledgeQuestion" @click="askKnowledge">询问当前医院</el-button>
        </div>
        <div v-if="knowledgeResult" class="knowledge-answer">
          <div class="tag-row"><el-tag :type="hospitalDataTagType(hospital.verification_status)" effect="plain">{{ hospitalDataLabel(hospital.verification_status) }}</el-tag><el-tag :type="groundedKnowledge ? 'success' : 'warning'">{{ groundedKnowledge ? '有资料依据' : '资料不足' }}</el-tag></div>
          <p>{{ knowledgeResult.answer }}</p>
          <div v-if="groundedKnowledge" class="citation-list"><strong>当前医院资料来源</strong><ul><li v-for="citation in knowledgeResult.citations" :key="citation.chunk_id">《{{ citation.document }}》— {{ citation.section }}</li></ul></div>
          <el-alert v-else title="当前医院知识库没有可靠证据，请联系该院工作人员或导诊台确认。" type="warning" :closable="false" show-icon />
        </div>
      </el-card>

      <el-card class="route-card" shadow="never">
        <template #header><strong>路线与导航</strong></template>
        <el-alert
          class="amap-note"
          :title="amapJsKeyConfigured ? '已配置高德地图 JS Key；路线数据仍以后端结果为准。' : '未配置高德地图 JS Key；医院列表与高德导航入口仍可正常使用。'"
          type="info"
          :closable="false"
        />
        <div class="route-origin-grid">
          <el-form-item label="起点纬度（可手动输入）">
            <el-input-number v-model="originLatitude" :min="-90" :max="90" :step="0.000001" :precision="6" controls-position="right" aria-label="路线起点纬度" />
          </el-form-item>
          <el-form-item label="起点经度（可手动输入）">
            <el-input-number v-model="originLongitude" :min="-180" :max="180" :step="0.000001" :precision="6" controls-position="right" aria-label="路线起点经度" />
          </el-form-item>
        </div>
        <div class="route-form">
          <el-select v-model="mode" aria-label="路线方式"><el-option label="驾车" value="driving" /><el-option label="步行" value="walking" /><el-option label="公交" value="transit" /></el-select>
          <el-button :loading="locating" @click="locateForRoute">使用当前位置</el-button>
          <el-button type="primary" :loading="routeLoading" @click="planRoute">生成导航路线</el-button>
        </div>
        <p class="route-help">定位被拒绝时，可直接输入起点坐标。路线方式：{{ formatRouteMode(mode) }}。</p>
        <div v-if="route" class="route-result">
          <span>预计路程：{{ route.distance_meters === null ? '暂不可估算' : `${(route.distance_meters / 1000).toFixed(1)} 公里` }}</span>
          <span>预计用时：{{ formatDuration(route.duration_seconds) }}</span>
          <el-tag v-if="route.status === 'navigation_only'" type="warning">仅提供导航入口</el-tag>
          <a :href="route.navigation_url" target="_blank" rel="noopener noreferrer"><el-button type="success">打开高德导航</el-button></a>
        </div>
      </el-card>

      <section class="department-section">
        <div class="section-heading"><p class="eyebrow">院内科室</p><h2>当前启用科室</h2><p>以下为医院演示配置，并非针对你的最终挂号建议。</p></div>
        <div class="department-grid">
          <article v-for="department in departments" :key="department.id" class="department-card">
            <h3>{{ department.name }} <small v-if="department.alias">{{ department.alias }}</small></h3>
            <p>{{ department.description }}</p>
            <dl><dt>位置</dt><dd :class="{ 'detail-pending': isUnverifiedDepartmentDetail(department.location) }">{{ isUnverifiedDepartmentDetail(department.location) ? '待院内导诊确认' : formatDepartmentDetail(department.location, 'location') }}</dd><dt>门诊时间</dt><dd :class="{ 'detail-pending': isUnverifiedDepartmentDetail(department.opening_hours) }">{{ isUnverifiedDepartmentDetail(department.opening_hours) ? '以当日挂号安排为准' : formatDepartmentDetail(department.opening_hours, 'openingHours') }}</dd><dt>联系电话</dt><dd :class="{ 'detail-pending': isUnverifiedDepartmentDetail(department.phone) }">{{ isUnverifiedDepartmentDetail(department.phone) ? '请通过官网或挂号平台查询' : formatDepartmentDetail(department.phone, 'phone') }}</dd></dl>
            <p v-if="isUnverifiedDepartmentDetail(department.location) || isUnverifiedDepartmentDetail(department.opening_hours) || isUnverifiedDepartmentDetail(department.phone)" class="department-pending-note">部分门诊信息待核验，请以医院当日安排为准。</p>
          </article>
        </div>
        <el-empty v-if="!departments.length && !loading" description="暂无启用科室资料" />
      </section>
    </template>
    <div v-else-if="loading" class="loading-panel"><el-skeleton :rows="8" animated /></div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getHospital, getHospitalDepartments, getHospitalRoute, queryHospitalKnowledge } from '@/api/hospitals'
import { getApiErrorMessage } from '@/api/client'
import { useHospitalStore } from '@/stores/hospitals'
import type { HospitalDepartment, HospitalDetail, HospitalKnowledgeResponse, HospitalRoute, RouteMode } from '@/types/hospital'
import { formatDepartmentDetail, formatDuration, formatHospitalType, formatRouteMode, hospitalDataLabel, hospitalDataTagType, isGroundedHospitalKnowledge, isUnverifiedDepartmentDetail, toCoordinates, validateCoordinates } from '@/utils/hospitals'

const pageRoute = useRoute()
const hospitalStore = useHospitalStore()
const hospital = ref<HospitalDetail | null>(null)
const departments = ref<HospitalDepartment[]>([])
const loading = ref(true)
const routeLoading = ref(false)
const locating = ref(false)
const errorMessage = ref('')
const knowledgeQuestion = ref('')
const knowledgeResult = ref<HospitalKnowledgeResponse | null>(null)
const knowledgeLoading = ref(false)
const knowledgeError = ref('')
const mode = ref<RouteMode>('driving')
const route = ref<HospitalRoute | null>(null)
const originLatitude = ref<number | undefined>(hospitalStore.lastSearch?.latitude)
const originLongitude = ref<number | undefined>(hospitalStore.lastSearch?.longitude)
const amapJsKeyConfigured = Boolean(import.meta.env.VITE_AMAP_JS_KEY?.trim())
const hospitalId = computed(() => Number(pageRoute.params.id))
const groundedKnowledge = computed(() => knowledgeResult.value !== null && isGroundedHospitalKnowledge(knowledgeResult.value, hospitalId.value))

async function load() {
  const requestedHospitalId = hospitalId.value
  hospital.value = null
  departments.value = []
  route.value = null
  knowledgeQuestion.value = ''
  knowledgeResult.value = null
  knowledgeError.value = ''
  errorMessage.value = ''
  loading.value = true
  if (!Number.isInteger(requestedHospitalId) || requestedHospitalId <= 0) {
    errorMessage.value = '医院编号无效'
    loading.value = false
    return
  }
  try {
    const [detail, departmentResponse] = await Promise.all([getHospital(requestedHospitalId), getHospitalDepartments(requestedHospitalId)])
    if (hospitalId.value !== requestedHospitalId) return
    hospital.value = detail
    departments.value = departmentResponse.items
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    loading.value = false
  }
}

async function askKnowledge() {
  const question = knowledgeQuestion.value.trim()
  const requestedHospitalId = hospitalId.value
  if (!question || !hospital.value) return
  knowledgeResult.value = null
  knowledgeError.value = ''
  knowledgeLoading.value = true
  try {
    const result = await queryHospitalKnowledge(requestedHospitalId, question)
    if (hospitalId.value !== requestedHospitalId || result.hospital_id !== requestedHospitalId) {
      knowledgeError.value = '知识问答返回的医院与当前医院不一致，结果已拦截。'
      return
    }
    knowledgeResult.value = result
  } catch (error) {
    knowledgeError.value = getApiErrorMessage(error)
  } finally {
    knowledgeLoading.value = false
  }
}

function locateForRoute() {
  errorMessage.value = ''
  if (!navigator.geolocation) {
    errorMessage.value = '当前浏览器不支持定位，请在上方手动输入起点坐标。'
    return
  }
  locating.value = true
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      originLatitude.value = Number(coords.latitude.toFixed(6))
      originLongitude.value = Number(coords.longitude.toFixed(6))
      locating.value = false
    },
    () => {
      errorMessage.value = '定位被拒绝或失败，请在上方手动输入起点坐标。'
      locating.value = false
    },
    { timeout: 10_000 },
  )
}

async function planRoute() {
  const coordinateError = validateCoordinates(originLatitude.value, originLongitude.value)
  if (coordinateError) {
    errorMessage.value = coordinateError
    return
  }
  const origin = toCoordinates(originLatitude.value, originLongitude.value)
  if (!origin) return
  routeLoading.value = true
  errorMessage.value = ''
  try {
    route.value = await getHospitalRoute(hospitalId.value, {
      origin_latitude: origin.latitude,
      origin_longitude: origin.longitude,
      mode: mode.value,
    })
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    routeLoading.value = false
  }
}

watch(() => pageRoute.params.id, load, { immediate: true })
</script>
