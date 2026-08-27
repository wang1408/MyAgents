<template>
  <section class="hospital-view">
    <div class="page-title-row">
      <div>
        <p class="eyebrow">医院发现</p>
        <h1>查找附近医院</h1>
        <p>根据距离和已录入的服务能力筛选医院。服务能力不代表最终挂号科室，选择医院后仍需进一步匹配。</p>
      </div>
    </div>

    <el-card class="search-card" shadow="never">
      <el-alert v-if="locationMessage" :title="locationMessage" :type="locationError ? 'warning' : 'success'" :closable="false" show-icon />
      <el-form :model="form" label-position="top" @submit.prevent="search">
        <div class="coordinate-grid">
          <el-form-item label="纬度（-90～90）"><el-input-number v-model="form.latitude" :min="-90" :max="90" :step="0.000001" :precision="6" controls-position="right" aria-label="搜索起点纬度" /></el-form-item>
          <el-form-item label="经度（-180～180）"><el-input-number v-model="form.longitude" :min="-180" :max="180" :step="0.000001" :precision="6" controls-position="right" aria-label="搜索起点经度" /></el-form-item>
          <el-form-item label="搜索半径"><el-select v-model="form.radius_km"><el-option v-for="radius in [5, 10, 20, 50, 100]" :key="radius" :label="`${radius} 公里`" :value="radius" /></el-select></el-form-item>
          <el-form-item label="内部医学方向（可选）"><el-input v-model.trim="form.clinical_domain" clearable placeholder="例如 respiratory" /></el-form-item>
        </div>
        <div class="form-actions">
          <el-button :loading="locating" @click="locate">使用当前位置</el-button>
          <el-button type="primary" native-type="submit" :loading="store.loading">搜索附近医院</el-button>
        </div>
      </el-form>
    </el-card>

    <el-alert v-if="errorMessage" class="result-alert" :title="errorMessage" type="error" :closable="false" show-icon />
    <div v-if="store.items.length" class="hospital-list" aria-live="polite">
      <article v-for="hospital in store.items" :key="hospital.id" class="hospital-card">
        <div class="hospital-card-main">
          <div class="tag-row"><el-tag :type="hospitalDataTagType(hospital.verification_status)" effect="plain">{{ hospitalDataLabel(hospital.verification_status) }}</el-tag><el-tag v-if="hospital.emergency_available" type="danger" effect="plain">设有急诊</el-tag></div>
          <h2>{{ hospital.name }}</h2>
          <p>{{ formatHospitalType(hospital.hospital_type) }} · {{ hospital.level }} · {{ hospital.distance_km.toFixed(1) }} 公里</p>
          <p class="hospital-address">{{ hospital.address }}</p>
          <div v-if="hospital.matched_capability" class="capability-note">
            <strong>候选服务能力</strong>：{{ hospital.matched_capability }}
            <small>此信息来自已录入的结构化资料，不是最终科室推荐。</small>
          </div>
        </div>
        <RouterLink :to="{ name: 'hospital-detail', params: { id: hospital.id } }"><el-button type="primary" plain>查看医院详情</el-button></RouterLink>
      </article>
    </div>
    <el-empty v-else-if="searched && !store.loading" description="当前范围内未找到医院，请调整坐标或半径" />
  </section>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { getApiErrorMessage } from '@/api/client'
import { useHospitalStore } from '@/stores/hospitals'
import { formatHospitalType, hospitalDataLabel, hospitalDataTagType, validateCoordinates } from '@/utils/hospitals'

const store = useHospitalStore()
const form = reactive({ latitude: 31.2304, longitude: 121.4737, radius_km: 20, clinical_domain: '' })
const locating = ref(false)
const searched = ref(false)
const errorMessage = ref('')
const locationMessage = ref('可使用浏览器定位，也可手动输入坐标。默认坐标仅用于表单示例。')
const locationError = ref(false)

function locate() {
  locationError.value = false
  if (!navigator.geolocation) {
    locationError.value = true
    locationMessage.value = '当前浏览器不支持定位，请手动输入坐标。'
    return
  }
  locating.value = true
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      form.latitude = Number(coords.latitude.toFixed(6))
      form.longitude = Number(coords.longitude.toFixed(6))
      locationMessage.value = '定位成功。请确认坐标后开始搜索。'
      locating.value = false
    },
    () => {
      locationError.value = true
      locationMessage.value = '定位被拒绝或失败，请检查权限，或直接手动输入坐标。'
      locating.value = false
    },
    { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
  )
}

async function search() {
  errorMessage.value = ''
  const coordinateError = validateCoordinates(form.latitude, form.longitude)
  if (coordinateError) {
    errorMessage.value = coordinateError
    return
  }
  try {
    await store.search({
      latitude: form.latitude,
      longitude: form.longitude,
      radius_km: form.radius_km,
      clinical_domain: form.clinical_domain || undefined,
    })
    searched.value = true
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  }
}
</script>
