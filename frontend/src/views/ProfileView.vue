<template>
  <section class="profile-view">
    <div class="section-heading">
      <p class="eyebrow">患者资料</p>
      <h1>完善就医背景</h1>
      <p>这些信息仅用于辅助预问诊。请勿填写与就医无关的敏感信息。</p>
    </div>
    <el-card shadow="never">
      <el-alert v-if="errorMessage" :title="errorMessage" type="error" :closable="false" show-icon />
      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <div class="profile-grid">
          <el-form-item label="昵称"><el-input v-model.trim="form.nickname" maxlength="32" /></el-form-item>
          <el-form-item label="出生日期"><el-date-picker v-model="form.birth_date" type="date" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item>
          <el-form-item label="生理性别">
            <el-select v-model="form.biological_sex" clearable style="width:100%">
              <el-option label="男" value="male" /><el-option label="女" value="female" /><el-option label="其他/不便透露" value="other" />
            </el-select>
          </el-form-item>
        </div>
        <el-form-item label="过敏史"><el-input v-model="form.allergies" type="textarea" :rows="2" placeholder="如无可填写“无”" /></el-form-item>
        <el-form-item label="既往病史"><el-input v-model="form.medical_history" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="当前用药"><el-input v-model="form.current_medications" type="textarea" :rows="2" /></el-form-item>
        <el-button type="primary" native-type="submit" :loading="auth.loading">保存资料</el-button>
      </el-form>
    </el-card>
  </section>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type { PatientProfile } from '@/types/auth'

const auth = useAuthStore()
const errorMessage = ref('')
const profile = auth.user?.profile
const form = reactive<PatientProfile>({
  nickname: profile?.nickname ?? null,
  birth_date: profile?.birth_date ?? null,
  biological_sex: profile?.biological_sex ?? null,
  allergies: profile?.allergies ?? null,
  medical_history: profile?.medical_history ?? null,
  current_medications: profile?.current_medications ?? null,
})

async function submit() {
  errorMessage.value = ''
  try {
    await auth.updateProfile(form)
    ElMessage.success('个人资料已保存')
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  }
}
</script>
