<template>
  <section
    v-if="props.candidates.length > 0"
    class="memory-confirmation"
    data-testid="memory-confirmation"
    aria-labelledby="memory-confirmation-title"
  >
    <div class="memory-confirmation__heading">
      <p class="memory-confirmation__eyebrow">Memory</p>
      <h2 id="memory-confirmation-title">确认保存长期事实</h2>
      <p id="memory-confirmation-description">
        请选择希望在后续对话中使用的事实。未点击确认前，系统不会保存这些候选信息。
      </p>
    </div>

    <fieldset
      class="memory-confirmation__candidates"
      aria-describedby="memory-confirmation-description"
    >
      <legend class="sr-only">选择需要保存的长期事实</legend>

      <label
        v-for="(candidate, index) in props.candidates"
        :key="`${candidate.id}-${index}`"
        class="memory-candidate"
        :for="candidateInputId(candidate, index)"
      >
        <input
          :id="candidateInputId(candidate, index)"
          v-model="selectedIds"
          type="checkbox"
          :value="candidate.id"
          :aria-label="`选择保存${candidate.field}`"
        >
        <span class="memory-candidate__content">
          <strong>{{ candidate.field }}</strong>
          <span>{{ candidate.value }}</span>
        </span>
      </label>
    </fieldset>

    <div class="memory-confirmation__actions" role="group" aria-label="长期事实保存操作">
      <el-button
        data-testid="memory-confirm"
        type="primary"
        :disabled="selectedCandidates.length === 0"
        @click="confirmSelection"
      >
        确认保存所选事实
      </el-button>
      <el-button data-testid="memory-dismiss" plain @click="dismiss">
        暂不保存
      </el-button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElButton } from 'element-plus'

interface MemoryCandidate {
  id: string | number
  field: string
  value: string
}

const props = defineProps<{
  candidates: MemoryCandidate[]
}>()

const emit = defineEmits<{
  confirm: [candidates: MemoryCandidate[]]
  dismiss: []
}>()

const selectedIds = ref<Array<string | number>>([])
const selectedCandidates = computed(() => props.candidates.filter((candidate) => selectedIds.value.includes(candidate.id)))

function candidateInputId(candidate: MemoryCandidate, index: number): string {
  const safeId = String(candidate.id).replace(/[^a-zA-Z0-9_-]/g, '-')
  return `memory-candidate-${safeId}-${index}`
}

function confirmSelection(): void {
  if (selectedCandidates.value.length === 0) return
  emit('confirm', selectedCandidates.value)
}

function dismiss(): void {
  emit('dismiss')
}
</script>

<style scoped>
.memory-confirmation {
  width: 100%;
  padding: 20px;
  border: 1px solid #dce7e3;
  border-radius: 16px;
  background: #fff;
}

.memory-confirmation__heading {
  margin-bottom: 16px;
}

.memory-confirmation__eyebrow {
  margin: 0 0 4px;
  color: #3d8f7f;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .14em;
  text-transform: uppercase;
}

.memory-confirmation h2 {
  margin: 0;
  color: #17342f;
  font-size: 20px;
}

.memory-confirmation__heading > p:last-child {
  margin: 8px 0 0;
  color: #657a75;
  line-height: 1.6;
}

.memory-confirmation__candidates {
  display: grid;
  gap: 10px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.memory-candidate {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 13px 14px;
  border: 1px solid #e1e9e6;
  border-radius: 12px;
  background: #f8fbfa;
  cursor: pointer;
}

.memory-candidate:hover {
  border-color: #9dcfc3;
  background: #f2faf7;
}

.memory-candidate input {
  flex: 0 0 auto;
  width: 18px;
  height: 18px;
  margin: 2px 0 0;
  accent-color: #176f61;
}

.memory-candidate input:focus-visible {
  outline: 3px solid rgba(23, 111, 97, .28);
  outline-offset: 2px;
}

.memory-candidate__content {
  display: grid;
  gap: 3px;
  min-width: 0;
  color: #405d57;
  line-height: 1.5;
}

.memory-candidate__content strong {
  color: #17342f;
}

.memory-candidate__content span {
  overflow-wrap: anywhere;
}

.memory-confirmation__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 480px) {
  .memory-confirmation {
    padding: 16px;
  }

  .memory-confirmation__actions {
    flex-direction: column;
  }

  .memory-confirmation__actions :deep(.el-button) {
    width: 100%;
    margin-left: 0;
  }
}
</style>
