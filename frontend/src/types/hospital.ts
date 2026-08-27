export type HospitalType = 'general' | 'maternal' | 'children' | string
export type VerificationStatus = 'official_verified' | 'demo' | string
export type RouteMode = 'driving' | 'walking' | 'transit'
export type RouteStatus = 'available' | 'navigation_only'

export interface Coordinates {
  latitude: number
  longitude: number
}

export interface NearbyHospital {
  id: number
  name: string
  level: string
  hospital_type: HospitalType
  address: string
  latitude: number
  longitude: number
  distance_km: number
  emergency_available: boolean
  matched_capability: string | null
  verification_status: VerificationStatus | null
  verification_date: string | null
}

export interface NearbyHospitalResponse {
  items: NearbyHospital[]
  total: number
}

export interface HospitalDetail {
  id: number
  name: string
  level: string
  hospital_type: HospitalType
  address: string
  latitude: number
  longitude: number
  phone: string
  introduction: string
  emergency_available: boolean
  status: 'active' | string
  verification_status: VerificationStatus
  verification_date: string | null
}

export interface HospitalDepartment {
  id: number
  name: string
  alias: string | null
  standard_domain_code: string
  description: string
  location: string
  phone: string
  opening_hours: string
  age_min: number | null
  age_max: number | null
  gender_restriction: string | null
  requires_referral: boolean
  is_emergency: boolean
}

export interface HospitalDepartmentsResponse {
  hospital_id: number
  items: HospitalDepartment[]
  total: number
}

export interface HospitalSearchParams {
  latitude: number
  longitude: number
  radius_km?: number
  clinical_domain?: string
}

export interface RouteParams {
  origin_latitude: number
  origin_longitude: number
  mode: RouteMode
}

export interface HospitalRoute {
  hospital_id: number
  provider: 'amap'
  mode: RouteMode
  distance_meters: number | null
  duration_seconds: number | null
  navigation_url: string
  status: RouteStatus
}

export interface HospitalKnowledgeResponse {
  hospital_id: number
  answer: string
  grounded: boolean
  citations: Array<{
    document_id: number
    document: string
    section: string
    chunk_id: number
  }>
}
