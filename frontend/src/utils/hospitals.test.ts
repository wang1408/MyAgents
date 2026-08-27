import { describe, expect, it } from 'vitest'
import type { NearbyHospital } from '@/types/hospital'
import { formatDuration, formatHospitalType, formatRouteMode, isGroundedHospitalKnowledge, sortHospitalsByDistance, toCoordinates, validateCoordinates } from './hospitals'

function hospital(id: number, distance: number): NearbyHospital {
  return { id, distance_km: distance, name: `医院${id}`, level: '三级', hospital_type: 'general', address: '演示地址', latitude: 0, longitude: 0, emergency_available: false, matched_capability: null, verification_status: null, verification_date: null }
}

describe('hospital presentation utilities', () => {
  it('sorts a copy of hospitals by ascending distance', () => {
    const source = [hospital(1, 8.2), hospital(2, 1.4), hospital(3, 3)]
    expect(sortHospitalsByDistance(source).map((item) => item.id)).toEqual([2, 3, 1])
    expect(source.map((item) => item.id)).toEqual([1, 2, 3])
  })

  it('formats known hospital types and route durations', () => {
    expect(formatHospitalType('children')).toBe('儿童专科医院')
    expect(formatDuration(900)).toBe('15 分钟')
    expect(formatDuration(null)).toBe('暂不可估算')
  })

  it('validates manual coordinates for location denial fallback', () => {
    expect(validateCoordinates(undefined, 121.4)).toBe('请完整输入起点纬度和经度')
    expect(validateCoordinates(91, 121.4)).toBe('纬度必须在 -90～90 之间')
    expect(validateCoordinates(31.2, -181)).toBe('经度必须在 -180～180 之间')
    expect(validateCoordinates(31.2304, 121.4737)).toBeNull()
    expect(toCoordinates(31.2304, 121.4737)).toEqual({ latitude: 31.2304, longitude: 121.4737 })
  })

  it('formats every supported route mode', () => {
    expect(formatRouteMode('driving')).toBe('驾车')
    expect(formatRouteMode('walking')).toBe('步行')
    expect(formatRouteMode('transit')).toBe('公交')
  })

  it('rejects ungrounded or cross-hospital knowledge answers', () => {
    const result = { hospital_id: 1, answer: '三层', grounded: true, citations: [{ document_id: 1, document: '楼层', section: '门诊', chunk_id: 3 }] }
    expect(isGroundedHospitalKnowledge(result, 1)).toBe(true)
    expect(isGroundedHospitalKnowledge(result, 2)).toBe(false)
    expect(isGroundedHospitalKnowledge({ ...result, grounded: false, citations: [] }, 1)).toBe(false)
  })
})
