export type UserRole = 'patient' | 'hospital_admin' | 'platform_admin'
export type UserStatus = 'active' | 'disabled'

export interface PatientProfile {
  nickname: string | null
  birth_date: string | null
  biological_sex: string | null
  allergies: string | null
  medical_history: string | null
  current_medications: string | null
}

export type UpdatePatientProfilePayload = Partial<PatientProfile>

export interface User {
  id: number
  username: string
  phone: string
  role: UserRole
  status: UserStatus
  created_at?: string
  profile?: PatientProfile
}

export interface RegisterPayload {
  username: string
  password: string
  phone: string
}

export interface LoginPayload {
  username: string
  password: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
}

export interface ApiErrorDetail {
  code: string
  message: string
}

export interface ApiErrorResponse {
  detail: ApiErrorDetail
}
