import { ref } from 'vue'
import { defineStore } from 'pinia'

import * as hospitalApi from '@/api/hospitals'
import type { HospitalSearchParams, NearbyHospital } from '@/types/hospital'
import { sortHospitalsByDistance } from '@/utils/hospitals'

export const useHospitalStore = defineStore('hospitals', () => {
  const items = ref<NearbyHospital[]>([])
  const total = ref(0)
  const loading = ref(false)
  const lastSearch = ref<HospitalSearchParams | null>(null)

  async function search(params: HospitalSearchParams): Promise<void> {
    loading.value = true
    try {
      const response = await hospitalApi.searchNearbyHospitals(params)
      items.value = sortHospitalsByDistance(response.items)
      total.value = response.total
      lastSearch.value = { ...params }
    } finally {
      loading.value = false
    }
  }

  return { items, total, loading, lastSearch, search }
})
