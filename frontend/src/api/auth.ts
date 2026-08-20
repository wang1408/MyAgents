import { apiClient } from './client'
import type { LoginPayload, RegisterPayload, TokenResponse, UpdatePatientProfilePayload, User } from '@/types/auth'

export async function register(payload: RegisterPayload): Promise<User> {
  const { data } = await apiClient.post<User>('/auth/register', payload)
  return data
}

export async function login(payload: LoginPayload): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>('/auth/login', payload)
  return data
}

export async function getCurrentUser(): Promise<User> {
  const { data } = await apiClient.get<User>('/users/me')
  return data
}

export async function updatePatientProfile(payload: UpdatePatientProfilePayload): Promise<User> {
  const { data } = await apiClient.put<User>('/users/me/profile', payload)
  return data
}
