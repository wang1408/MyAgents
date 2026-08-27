<template>
  <div class="app-shell">
    <header class="app-header">
      <RouterLink class="app-logo" to="/">MediGuide Agent</RouterLink>
      <div class="user-actions">
        <RouterLink to="/pre-consultation">预问诊</RouterLink>
        <RouterLink to="/report-interpretation">报告解读</RouterLink>
        <RouterLink to="/hospitals">查找医院</RouterLink>
        <RouterLink v-if="auth.user?.role === 'hospital_admin' || auth.user?.role === 'platform_admin'" to="/knowledge-base">知识库管理</RouterLink>
        <span>{{ auth.user?.profile?.nickname || auth.user?.username }}</span>
        <RouterLink to="/profile">个人资料</RouterLink>
        <el-button link type="primary" @click="handleLogout">退出登录</el-button>
      </div>
    </header>
    <main class="app-content"><RouterView /></main>
  </div>
</template>

<script setup lang="ts">
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

function handleLogout() {
  auth.logout()
  void router.push({ name: 'login' })
}
</script>
