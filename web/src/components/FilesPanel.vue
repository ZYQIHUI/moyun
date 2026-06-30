<template>
  <div class="panel-section">
    <div class="panel-title">已读文件</div>
    <div v-if="files.length === 0" class="panel-empty">暂无</div>
    <div v-else class="file-list">
      <div v-for="file in files" :key="file" class="file-item">
        <span class="file-mark">·</span>
        <span class="file-name" :title="file">{{ file }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useAgentStore } from '../stores/agent'

const agentStore = useAgentStore()
const files = computed(() => agentStore.memory.files || [])
</script>

<style scoped>
.panel-empty {
  color: var(--ink-light);
  font-size: 12px;
  padding: 8px 0;
}

.file-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.file-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 2px;
  background: var(--paper-white);
  font-size: 12px;
  border: 1px solid var(--ink-faint);
}

.file-mark {
  font-size: 16px;
  color: var(--mountain-blue);
  flex-shrink: 0;
  font-weight: 700;
}

.file-name {
  font-family: var(--font-mono);
  color: var(--ink-medium);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
