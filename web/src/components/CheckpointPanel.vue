<template>
  <div class="panel-section">
    <div class="panel-title">
      检查点
      <span class="cp-count">{{ checkpointStore.checkpoints.length }}</span>
    </div>
    <div v-if="checkpointStore.checkpoints.length === 0" class="cp-empty">
      暂无检查点。Agent 修改文件时会自动创建。
    </div>
    <div v-else class="cp-list">
      <div
        v-for="cp in reversedCheckpoints"
        :key="cp.id"
        class="cp-item"
      >
        <div class="cp-info">
          <span class="cp-label">{{ cp.label }}</span>
          <span class="cp-file">{{ cp.file }}</span>
          <span class="cp-time">{{ formatTime(cp.timestamp) }}</span>
        </div>
        <button
          class="cp-rollback-btn"
          @click="handleRollback(cp)"
          :disabled="rollingBack === cp.id"
          :title="'回滚到 ' + cp.label"
        >
          {{ rollingBack === cp.id ? '...' : '↩' }}
        </button>
      </div>
    </div>
    <!-- Rollback confirmation toast -->
    <Transition name="toast">
      <div v-if="toastMsg" class="cp-toast" :class="toastType">
        {{ toastMsg }}
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useCheckpointStore } from '../stores/checkpoint'

const checkpointStore = useCheckpointStore()
const rollingBack = ref(null)
const toastMsg = ref('')
const toastType = ref('success')

const reversedCheckpoints = computed(() => {
  return [...checkpointStore.checkpoints].reverse()
})

function formatTime(ts) {
  if (!ts) return ''
  try {
    const d = new Date(ts)
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return ''
  }
}

async function handleRollback(cp) {
  rollingBack.value = cp.id
  try {
    const result = await checkpointStore.rollback(cp.id)
    if (result.status === 'ok') {
      toastType.value = 'success'
      toastMsg.value = `已回滚 ${cp.label}`
    } else {
      toastType.value = 'error'
      toastMsg.value = `回滚失败: ${result.message || '未知错误'}`
    }
  } catch (e) {
    toastType.value = 'error'
    toastMsg.value = `回滚失败: ${e.message}`
  } finally {
    rollingBack.value = null
    setTimeout(() => { toastMsg.value = '' }, 3000)
  }
}
</script>

<style scoped>
.panel-section {
  position: relative;
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-serif);
  letter-spacing: 0.5px;
  margin-bottom: 8px;
}

.cp-count {
  font-size: 10px;
  font-weight: 700;
  color: var(--mountain-blue, #5a7a8a);
  background: rgba(90, 122, 138, 0.1);
  padding: 0 6px;
  border-radius: 8px;
  font-family: var(--font-mono);
}

.cp-empty {
  font-size: 11px;
  color: var(--ink-light);
  line-height: 1.5;
  padding: 4px 0;
}

.cp-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 240px;
  overflow-y: auto;
}

.cp-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  transition: background 0.15s;
}

.cp-item:hover {
  background: var(--paper-aged);
}

.cp-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.cp-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-mono);
}

.cp-file {
  font-size: 10px;
  color: var(--ink-medium);
  font-family: var(--font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cp-time {
  font-size: 10px;
  color: var(--ink-light);
  font-family: var(--font-mono);
}

.cp-rollback-btn {
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  background: transparent;
  color: var(--seal-red, #c4463a);
  font-size: 14px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}

.cp-rollback-btn:hover:not(:disabled) {
  background: var(--seal-red, #c4463a);
  color: #fff;
  border-color: var(--seal-red, #c4463a);
}

.cp-rollback-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.cp-toast {
  position: absolute;
  bottom: -8px;
  left: 0;
  right: 0;
  padding: 6px 10px;
  border-radius: 4px;
  font-size: 11px;
  text-align: center;
  z-index: 10;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.cp-toast.success {
  background: #e6ffec;
  color: #22863a;
  border: 1px solid #b7ebc5;
}

.cp-toast.error {
  background: #ffeef0;
  color: #cb2431;
  border: 1px solid #fdaeb7;
}

.toast-enter-active { transition: opacity 0.2s, transform 0.2s; }
.toast-leave-active { transition: opacity 0.15s, transform 0.15s; }
.toast-enter-from { opacity: 0; transform: translateY(4px); }
.toast-leave-to { opacity: 0; transform: translateY(-4px); }
</style>
