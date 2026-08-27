import type { Coordinates, HospitalKnowledgeResponse, HospitalType, NearbyHospital, RouteMode } from '@/types/hospital'

export function hospitalDataLabel(status: string | null | undefined): string {
  return status === 'official_verified' ? '已核验公开资料' : '演示数据'
}

export function hospitalDataTagType(status: string | null | undefined): 'success' | 'warning' {
  return status === 'official_verified' ? 'success' : 'warning'
}

// Unknown clinical service details must guide users to a live official source,
// never imply an unverified room, schedule, or phone number.
const departmentFallbacks = {
  location: '院内位置请以当日导诊台、院内标识或医院官方 App 为准',
  openingHours: '门诊安排可能调整，请以医院当日挂号页面或公告为准',
  phone: '暂未核验，建议通过医院官网或官方挂号平台查询',
} as const

export function formatDepartmentDetail(value: string | null | undefined, field: keyof typeof departmentFallbacks): string {
  return value?.trim() || departmentFallbacks[field]
}

export function isUnverifiedDepartmentDetail(value: string | null | undefined): boolean {
  return !value || value.includes('以当日导诊台') || value.includes('暂未核验') || value.includes('门诊安排可能调整')
}

export function sortHospitalsByDistance(items: NearbyHospital[]): NearbyHospital[] {
  return [...items].sort((left, right) => left.distance_km - right.distance_km)
}

export function formatHospitalType(type: HospitalType): string {
  const names: Record<string, string> = {
    general: '综合医院',
    maternal: '妇幼专科医院',
    children: '儿童专科医院',
  }
  return names[type] ?? '专科医院'
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '暂不可估算'
  const minutes = Math.max(1, Math.round(seconds / 60))
  return minutes >= 60 ? `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分钟` : `${minutes} 分钟`
}

export function validateCoordinates(latitude: number | null | undefined, longitude: number | null | undefined): string | null {
  if (typeof latitude !== 'number' || !Number.isFinite(latitude) || typeof longitude !== 'number' || !Number.isFinite(longitude)) {
    return '请完整输入起点纬度和经度'
  }
  if (latitude < -90 || latitude > 90) return '纬度必须在 -90～90 之间'
  if (longitude < -180 || longitude > 180) return '经度必须在 -180～180 之间'
  return null
}

export function toCoordinates(latitude: number | null | undefined, longitude: number | null | undefined): Coordinates | null {
  return validateCoordinates(latitude, longitude) === null ? { latitude: latitude as number, longitude: longitude as number } : null
}

export function formatRouteMode(mode: RouteMode): string {
  const names: Record<RouteMode, string> = { driving: '驾车', walking: '步行', transit: '公交' }
  return names[mode]
}

export function isGroundedHospitalKnowledge(result: HospitalKnowledgeResponse, currentHospitalId: number): boolean {
  return result.hospital_id === currentHospitalId && result.grounded && result.citations.length > 0
}
