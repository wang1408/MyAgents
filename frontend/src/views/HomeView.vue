<template>
  <section class="home-view">
    <p class="eyebrow">第一阶段 · 账户基础</p>
    <h1>你好，{{ auth.user?.profile?.nickname || auth.user?.username }}</h1>
    <p>预问诊 Agent 已可用于结构化信息采集与危险信号筛查，所有输出均不构成诊断。</p>
    <div class="feature-grid">
      <article><span>01</span><h2>症状预问诊</h2><p>结构化采集症状，优先进行危险信号筛查。</p><RouterLink to="/pre-consultation">开始预问诊 →</RouterLink></article>
      <article><span>02</span><h2>报告解读</h2><p>区分报告原文、机器提取、用户修正与 Agent 解释。</p><RouterLink to="/report-interpretation">上传报告 →</RouterLink></article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
</script>
