<template>
  <el-card class="agent-run-panel" shadow="never">
    <template #header><div><strong>证据决策运行</strong><p>检索与安全审校相互独立；系统不会用未核验内容替代院内证据。</p></div></template>
    <el-tag :type="statusTagType" effect="dark">{{ label }}</el-tag>
    <p v-if="run.status === 'completed'">审校已通过。匹配结果仅依据当前医院已审核资料，科室编号：#{{ run.department_id }}。</p>
    <p v-else-if="run.status === 'partial'">已完成可验证部分，仍有资料不足；请查看缺失材料并联系医院导诊台核实。</p>
    <el-alert v-else-if="['awaiting_human', 'failed', 'cancelled'].includes(run.status)" title="当前不能依据院内资料确认科室" :description="run.handoff_reason || '请稍后重试或联系医院导诊台核实。'" type="warning" :closable="false" show-icon />
    <p v-else>系统正在检索并核验当前医院资料，请稍候。</p>
    <ToolExecutionStatus
      v-if="latestTool"
      :status="latestTool.status"
      :tool-name="latestTool.name"
      :detail="latestTool.detail"
    />
    <EvidenceReferences :references="run.citations" />
    <div v-if="events.length" class="agent-run-events"><strong>运行轨迹</strong><ol><li v-for="event in events" :key="event.sequence">{{ event.sequence }}. {{ eventLabel(event.event_type) }}</li></ol></div>
    <small>运行 #{{ run.id }} · 审校结论：{{ run.review_verdict }}</small>
  </el-card>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import EvidenceReferences from './EvidenceReferences.vue'
import ToolExecutionStatus from './ToolExecutionStatus.vue'
import type { AgentRun, AgentRunEvent } from '@/types/agent-run'

const props = defineProps<{ run: AgentRun; events?: AgentRunEvent[] }>()
const events = computed(() => props.events ?? [])
const label = computed(() => ({ completed: '证据审校通过', partial: '部分完成', awaiting_human: '等待人工确认', failed: '运行失败', cancelled: '已取消' } as Record<string, string>)[props.run.status] ?? '正在处理')
const statusTagType = computed(() => {
  if (props.run.status === 'completed') return 'success'
  if (props.run.status === 'partial' || props.run.status === 'awaiting_human') return 'warning'
  if (props.run.status === 'failed') return 'danger'
  return 'info'
})
const latestTool = computed(() => {
  const event = [...events.value].reverse().find((item) => item.event_type === 'tool_started' || item.event_type === 'tool_completed')
  if (!event) return null
  const rawStatus = event.event_type === 'tool_started' ? 'running' : String(event.payload.status ?? 'success')
  const status = ['queued', 'running', 'success', 'error', 'cancelled'].includes(rawStatus)
    ? rawStatus as 'queued' | 'running' | 'success' | 'error' | 'cancelled'
    : 'error'
  return {
    status,
    name: String(event.payload.tool_name ?? event.payload.name ?? '工具调用'),
    detail: typeof event.payload.message === 'string' ? event.payload.message : '',
  }
})
function eventLabel(value: string) { return ({ run_started: '运行已创建', model_requested: '模型已收到结构化上下文', decision_made: 'Agent 已作出下一步决策', retrieval_requested: '正在检索当前医院证据', retrieval_completed: '检索已返回候选证据', draft_requested: '已将证据包交给草稿模型', draft_completed: '草稿已返回待核验结果', draft_degraded: '草稿模型不可用，已降级为确定性整理', fact_check_completed: '独立事实核验已完成', tool_started: '工具开始执行', tool_completed: '工具执行结束', observation_added: '观察结果已写入状态', validation_failed: '结构化校验未通过', review_completed: '事实与安全审校已完成', human_input_requested: '需要人工确认', human_input_received: '已收到人工确认', usage_reported: '已记录本次资源消耗', run_completed: '运行已完成', run_failed: '运行失败', run_cancelled: '运行已取消' } as Record<string, string>)[value] ?? value }
</script>
