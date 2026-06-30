<template>
  <div class="panel-section">
    <div class="panel-title">运行统计</div>
    <div class="stats-grid">
      <div class="stat-item">
        <span class="stat-label">步骤</span>
        <span class="stat-value">{{ statsStore.steps }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">输入 Tokens</span>
        <span class="stat-value">{{ formatNumber(statsStore.inputTokens) }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">输出 Tokens</span>
        <span class="stat-value">{{ formatNumber(statsStore.outputTokens) }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">总计 Tokens</span>
        <span class="stat-value accent">{{ formatNumber(statsStore.totalTokens()) }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">费用</span>
        <span class="stat-value">${{ statsStore.totalCost.toFixed(4) }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">缓存命中</span>
        <span class="stat-value cache-value">{{ (statsStore.cacheHitRate * 100).toFixed(1) }}%</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useStatsStore } from '../stores/stats'

const statsStore = useStatsStore()

function formatNumber(n) {
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<style scoped>
.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}

.stat-item {
  background: var(--paper-white);
  padding: 8px 10px;
  border-radius: 2px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  border: 1px solid var(--ink-faint);
}

.stat-label {
  font-size: 10px;
  color: var(--ink-light);
  font-family: var(--font-serif);
  letter-spacing: 0.5px;
}

.stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-mono);
}

.stat-value.accent {
  color: var(--mountain-blue);
}

.cache-value {
  color: var(--jade-green);
}
</style>
