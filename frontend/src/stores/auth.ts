import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as authApi from '@/api/auth'
import type { LoginPayload, RegisterPayload, UpdatePatientProfilePayload, User } from '@/types/auth'
import { tokenStorage } from '@/utils/token-storage'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(tokenStorage.get())
  const user = ref<User | null>(null)
  const loading = ref(false)
  const initialized = ref(false)

  const isAuthenticated = computed(() => Boolean(token.value))

  async function login(payload: LoginPayload): Promise<void> {
    loading.value = true
    try {
      const response = await authApi.login(payload)
      tokenStorage.set(response.access_token)
      token.value = response.access_token
      user.value = await authApi.getCurrentUser()
    } catch (error) {
      tokenStorage.clear()
      token.value = null
      user.value = null
      throw error
    } finally {
      loading.value = false
    }
  }

  async function register(payload: RegisterPayload): Promise<User> {
    loading.value = true
    try {
      return await authApi.register(payload)
    } finally {
      loading.value = false
    }
  }

  async function restoreSession(): Promise<void> {
    if (initialized.value) return
    try {
      if (token.value) user.value = await authApi.getCurrentUser()
    } catch {
      tokenStorage.clear()
      token.value = null
      user.value = null
    } finally {
      initialized.value = true
    }
  }

  async function updateProfile(payload: UpdatePatientProfilePayload): Promise<void> {
    loading.value = true
    try {
      user.value = await authApi.updatePatientProfile(payload)
    } finally {
      loading.value = false
    }
  }

  function logout(): void {
    tokenStorage.clear()
    token.value = null
    user.value = null
  }

  return { token, user, loading, initialized, isAuthenticated, login, register, restoreSession, updateProfile, logout }
})
