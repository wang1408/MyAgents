<template>
  <section
    class="tool-execution-status"
    data-testid="tool-execution-status"
    :data-status="props.status"
    role="status"
    aria-live="polite"
    aria-atomic="true"
    :aria-busy="props.status === 'running' ? 'true' : 'false'"
    :aria-label="`工具${props.toolName}状态：${statusMeta.label}`"
  >
    <span
      class="tool-execution-status__indicator"
      :class="`tool-execution-status__indicator--${props.status}`"
      aria-hidden="true"
    />

    <div class="tool-execution-status__content">
      <div class="tool-execution-status__heading">
        <strong>{{ props.toolName }}</strong>
        <el-tag :type="statusMeta.tagType" effect="plain" size="small">
          {{ statusMeta.label }}
        </el-tag>
      </div>

      <p class="tool-execution-status__state">
        {{ statusMeta.label }}
        <span class="tool-execution-status__code">({{ props.status }})</span>
      </p>

      <p v-if="props.detail" class="tool-execution-status__detail">{{ props.detail }}</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ElTag } from 'element-plus'

type ToolStatus = 'queued' | 'running' | 'success' | 'error' | 'cancelled'
type TagType = 'primary' | 'success' | 'info' | 'warning' | 'danger'

interface ToolStatusMeta {
  label: string
  tagType: TagType
}

const STATUS_META: Record<ToolStatus, ToolStatusMeta> = {
  queued: { label: '排队中', tagType: 'info' },
  running: { label: '执行中', tagType: 'warning' },
  success: { label: '已完成', tagType: 'success' },
  error: { label: '执行失败', tagType: 'danger' },
  cancelled: { label: '已取消', tagType: 'info' },
}

const props = withDefaults(defineProps<{
  status: ToolStatus
  toolName?: string
  detail?: string
}>(), {
  toolName: '工具调用',
  detail: '',
})

const statusMeta = computed(() => STATUS_META[props.status])
</script>

<style scoped>
.tool-execution-status {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: 100%;
  padding: 14px 16px;
  border: 1px solid #dce7e3;
  border-radius: 14px;
  background: #fff;
}

.tool-execution-status__indicator {
  flex: 0 0 10px;
  width: 10px;
  height: 10px;
  margin-top: 6px;
  border-radius: 50%;
  background: #82938f;
}

.tool-execution-status__indicator--queued,
.tool-execution-status__indicator--cancelled {
  background: #82938f;
}

.tool-execution-status__indicator--running {
  background: #e6a23c;
  box-shadow: 0 0 0 4px rgba(230, 162, 60, .16);
}

.tool-execution-status__indicator--success {
  background: #2f8b7a;
}

.tool-execution-status__indicator--error {
  background: #d92d20;
}

.tool-execution-status__content {
  min-width: 0;
  flex: 1;
}

.tool-execution-status__heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.tool-execution-status__heading strong {
  min-width: 0;
  color: #17342f;
  overflow-wrap: anywhere;
}

.tool-execution-status__state {
  margin: 6px 0 0;
  color: #405d57;
  font-size: 14px;
  line-height: 1.5;
}

.tool-execution-status__code {
  color: #82938f;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 12px;
}

.tool-execution-status__detail {
  margin: 6px 0 0;
  color: #71847f;
  font-size: 13px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

@media (max-width: 480px) {
  .tool-execution-status {
    padding: 12px;
  }

  .tool-execution-status__heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }
}
</style>
