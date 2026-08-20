<template>
  <main class="auth-layout">
    <section class="brand-panel" aria-label="产品介绍">
      <div class="brand-mark">M</div>
      <p class="eyebrow">MEDIGUIDE AGENT</p>
      <h1>把复杂的就医准备，变成清晰的下一步</h1>
      <p>双 Agent 协作完成症状预问诊与检查报告解读。医疗建议仅用于辅助就医决策，不替代医生诊断。</p>
    </section>
    <section class="auth-content">
      <RouterView />
    </section>
  </main>
</template>

<script setup lang="ts">
import { RouterView } from 'vue-router'
</script>
