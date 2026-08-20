import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from './client'
import { getHospital, getHospitalDepartments, getHospitalRoute, queryHospitalKnowledge, searchNearbyHospitals } from './hospitals'

describe('hospital API contract', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('passes nearby search coordinates, radius and optional clinical domain', async () => {
    const response = { items: [], total: 0 }
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: response })
    await expect(searchNearbyHospitals({ latitude: 31.2, longitude: 121.4, radius_km: 20, clinical_domain: 'respiratory' })).resolves.toEqual(response)
    expect(get).toHaveBeenCalledWith('/hospitals/nearby', { params: { latitude: 31.2, longitude: 121.4, radius_km: 20, clinical_domain: 'respiratory' } })
  })

  it('uses hospital-scoped detail and enabled department endpoints', async () => {
    const get = vi.spyOn(apiClient, 'get')
      .mockResolvedValueOnce({ data: { id: 3 } })
      .mockResolvedValueOnce({ data: { hospital_id: 3, items: [], total: 0 } })
    await getHospital(3)
    await getHospitalDepartments(3)
    expect(get).toHaveBeenNthCalledWith(1, '/hospitals/3')
    expect(get).toHaveBeenNthCalledWith(2, '/hospitals/3/departments')
  })

  it.each(['driving', 'walking', 'transit'] as const)('passes %s as a supported route mode', async (mode) => {
    const route = { hospital_id: 1, provider: 'amap', mode, distance_meters: null, duration_seconds: null, navigation_url: 'https://uri.amap.com/navigation', status: 'navigation_only' }
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: route })
    await expect(getHospitalRoute(1, { origin_latitude: 31.2, origin_longitude: 121.4, mode })).resolves.toEqual(route)
    expect(get).toHaveBeenCalledWith('/hospitals/1/route', { params: { origin_latitude: 31.2, origin_longitude: 121.4, mode } })
  })

  it('keeps knowledge queries scoped to the hospital path', async () => {
    const response = { hospital_id: 3, answer: '门诊楼三层', grounded: true, citations: [] }
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: response })
    await expect(queryHospitalKnowledge(3, '科室在哪里？')).resolves.toEqual(response)
    expect(post).toHaveBeenCalledWith('/hospitals/3/knowledge/query', { question: '科室在哪里？' })
  })
})
