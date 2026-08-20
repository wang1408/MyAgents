<template>
  <div class="auth-card">
    <div class="auth-heading">
      <p class="eyebrow">创建患者账号</p>
      <h2>开始使用 MediGuide</h2>
      <p>注册后可保存预问诊与报告解读记录。</p>
    </div>
    <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
    <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="submit">
      <el-form-item label="用户名" prop="username">
        <el-input v-model.trim="form.username" autocomplete="username" placeholder="请输入用户名" />
      </el-form-item>
      <el-form-item label="手机号" prop="phone">
        <el-input v-model.trim="form.phone" autocomplete="tel" maxlength="11" placeholder="请输入 11 位手机号" />
      </el-form-item>
      <el-form-item label="密码" prop="password">
        <el-input v-model="form.password" type="password" show-password autocomplete="new-password" placeholder="至少 8 位，包含字母和数字" />
      </el-form-item>
      <el-form-item label="确认密码" prop="confirmPassword">
        <el-input v-model="form.confirmPassword" type="password" show-password autocomplete="new-password" placeholder="请再次输入密码" />
      </el-form-item>
      <el-button class="submit-button" type="primary" native-type="submit" :loading="auth.loading">注册</el-button>
    </el-form>
    <p class="auth-switch">已有账号？<RouterLink to="/auth/login">返回登录</RouterLink></p>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'

import { getApiErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

interface RegisterForm {
  username: string
  phone: string
  password: string
  confirmPassword: string
}

const auth = useAuthStore()
const router = useRouter()
const formRef = ref<FormInstance>()
const errorMessage = ref('')
const form = reactive<RegisterForm>({ username: '', phone: '', password: '', confirmPassword: '' })
const rules: FormRules<RegisterForm> = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 32, message: '用户名长度应为 3–32 位', trigger: 'blur' },
  ],
  phone: [
    { required: true, message: '请输入手机号', trigger: 'blur' },
    { pattern: /^1\d{10}$/, message: '请输入有效的中国大陆手机号', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { pattern: /^(?=.*[A-Za-z])(?=.*\d).{8,64}$/, message: '密码需为 8–64 位且包含字母和数字', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'blur' },
    { validator: (_rule, value, callback) => value === form.password ? callback() : callback(new Error('两次密码不一致')), trigger: 'blur' },
  ],
}

async function submit() {
  if (!(await formRef.value?.validate().catch(() => false))) return
  errorMessage.value = ''
  try {
    await auth.register({ username: form.username, phone: form.phone, password: form.password })
    ElMessage.success('注册成功，请登录')
    await router.replace({ name: 'login' })
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  }
}
</script>
