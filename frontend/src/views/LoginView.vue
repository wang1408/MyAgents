<template>
  <div class="auth-card">
    <div class="auth-heading">
      <p class="eyebrow">欢迎回来</p>
      <h2>登录 MediGuide</h2>
      <p>继续你的预问诊或报告解读流程。</p>
    </div>
    <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
    <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="submit">
      <el-form-item label="用户名" prop="username">
        <el-input v-model.trim="form.username" autocomplete="username" placeholder="请输入用户名" />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input v-model="form.password" type="password" show-password autocomplete="current-password" placeholder="请输入密码" />
      </el-form-item>
      <el-button class="submit-button" type="primary" native-type="submit" :loading="auth.loading">登录</el-button>
    </el-form>
    <p class="auth-switch">还没有账号？<RouterLink to="/auth/register">立即注册</RouterLink></p>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import type { FormInstance, FormRules } from 'element-plus'

import { getApiErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type { LoginPayload } from '@/types/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const formRef = ref<FormInstance>()
const errorMessage = ref('')
const form = reactive<LoginPayload>({ username: '', password: '' })
const rules: FormRules<LoginPayload> = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function submit() {
  if (!(await formRef.value?.validate().catch(() => false))) return
  errorMessage.value = ''
  try {
    await auth.login(form)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.replace(redirect)
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  }
}
</script>
