<template>
  <div class="panel-section">
    <div class="panel-title">上下文 <span class="ctx-live-dot" :class="{ active: statsStore.apiCalls > 0 }"></span></div>

    <!-- Context window usage bar -->
    <div class="ctx-bar-row">
      <div class="ctx-bar-bg">
        <div class="ctx-bar-fill" :class="usageBarClass" :style="{ width: usagePercent + '%' }"></div>
      </div>
      <span class="ctx-bar-label">{{ formatK(statsStore.contextTokens) }}<span class="ctx-bar-sep"> / </span>{{ formatK(configStore.contextWindow) }}</span>
    <span class="ctx-pct-badge" :class="usageBarClass">{{ usagePercent }}%</span>
    </div>

    <!-- Smart tag: show when context usage is high -->
    <div v-if="usagePercent >= 70" class="ctx-tag-row">
      <span class="ctx-tag" :title="'当前上下文主要讨论: ' + (agentStore.memory.task || '未知任务')">
        {{ contextTag }}
      </span>
    </div>

    <!-- Token breakdown -->
    <div class="ctx-stats">
      <div class="ctx-stat-row">
        <span class="ctx-stat-label">输入</span>
        <span class="ctx-stat-value">{{ formatK(statsStore.inputTokens) }}</span>
      </div>
      <div class="ctx-stat-row">
        <span class="ctx-stat-label">输出</span>
        <span class="ctx-stat-value">{{ formatK(statsStore.outputTokens) }}</span>
      </div>
      <div class="ctx-stat-row" v-if="statsStore.totalCost > 0">
        <span class="ctx-stat-label">费用</span>
        <span class="ctx-stat-value">${{ statsStore.totalCost.toFixed(4) }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useConfigStore } from '../stores/config'
import { useStatsStore } from '../stores/stats'
import { useAgentStore } from '../stores/agent'

const configStore = useConfigStore()
const statsStore = useStatsStore()
const agentStore = useAgentStore()

const usagePercent = computed(() => {
  const max = configStore.contextWindow || 200000
  if (max <= 0) return 0
  return Math.min(Math.round((statsStore.contextTokens / max) * 100), 100)
})

const usageBarClass = computed(() => {
  const p = usagePercent.value
  if (p >= 80) return 'bar-danger'
  if (p >= 50) return 'bar-warning'
  return 'bar-safe'
})

const contextTag = computed(() => {
  const task = agentStore.memory.task || ''
  if (task) return '#' + task.slice(0, 30).replace(/[^\w\u4e00-\u9fff]/g, '')
  return '#当前对话'
})

function formatK(n) {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

async function clearContext() {
  if (clearing.value) return
  clearing.value = true
  try {
    await apiFetch('/api/context/clear', { method: 'POST' })
    chatStore.clear()
    agentStore.resetMemory()
  } catch {
    // Backend may not support this yet; reset locally as fallback
    chatStore.clear()
    agentStore.resetMemory()
  } finally {
    clearing.value = false
  }
}
</script>

<style scoped>
.ctx-bar-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
}

.ctx-bar-bg {
  flex: 1;
  height: 6px;
  background: var(--ink-faint);
  border-radius: 2px;
  overflow: hidden;
}

.ctx-bar-fill {
  height: 100%;
  border-radius: 2px;
  transition: width 0.4s ease, background 0.3s;
  min-width: 0;
}

.bar-safe { background: var(--jade-green, #4a9e6e); }
.bar-warning { background: var(--accent-orange, #b8860b); }
.bar-danger { background: var(--seal-red, #c4463a); }

.ctx-bar-label {
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--ink-light);
  white-space: nowrap;
  min-width: 88px;
  text-align: right;
}

/* Smart tag */
.ctx-tag-row {
  margin-top: 6px;
}

.ctx-tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 8px;
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--accent-orange, #b8860b);
  background: rgba(184, 134, 11, 0.1);
  border: 1px solid rgba(184, 134, 11, 0.2);
  cursor: default;
}

/* Clear button */
/* Token breakdown rows */
.ctx-stats {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.ctx-stat-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1px 0;
}

.ctx-stat-label {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-sans);
}

.ctx-stat-value {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--ink-medium);
  font-weight: 500;
}

/* Live indicator dot */
.ctx-live-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ink-wash);
  margin-left: 4px;
  vertical-align: middle;
  transition: background 0.3s;
}
.ctx-live-dot.active {
  background: var(--jade-green);
  box-shadow: 0 0 4px var(--jade-green);
  animation: pulse-dot 2s ease-in-out infinite;
}
@keyframes pulse-dot {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

/* Percentage badge */
.ctx-pct-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  margin-left: 4px;
  font-family: var(--font-mono);
  white-space: nowrap;
}
.ctx-pct-badge.bar-safe { background: rgba(74,158,110,0.1); color: var(--jade-green); }
.ctx-pct-badge.bar-warning { background: rgba(184,134,11,0.1); color: var(--accent-orange, #b8860b); }
.ctx-pct-badge.bar-danger { background: rgba(196,70,58,0.1); color: var(--seal-red); }

.ctx-bar-sep {
  opacity: 0.4;
}
</style>
