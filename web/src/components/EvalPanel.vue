<template>
  <!-- Embedded mode -->
  <div v-if="embedded" class="eval-embedded">
    <div class="eval-cards">
      <div class="eval-card">
        <div class="eval-card-label">Agent 步骤</div>
        <div class="eval-card-value">{{ stats.steps }}</div>
      </div>
      <div class="eval-card">
        <div class="eval-card-label">总 Tokens</div>
        <div class="eval-card-value">{{ formatNum(stats.inputTokens + stats.outputTokens) }}</div>
      </div>
      <div class="eval-card">
        <div class="eval-card-label">缓存命中率</div>
        <div class="eval-card-value" :class="cacheClass">{{ (stats.cacheHitRate * 100).toFixed(1) }}%</div>
      </div>
      <div class="eval-card">
        <div class="eval-card-label">费用</div>
        <div class="eval-card-value">${{ stats.totalCost.toFixed(4) }}</div>
      </div>
    </div>

    <div class="eval-section">
      <div class="eval-section-title">Coding Agent</div>
      <div class="eval-metrics">
        <div class="eval-metric">
          <span class="metric-label">工具调用</span>
          <span class="metric-value">{{ toolCallCount }} 次</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">文件修改</span>
          <span class="metric-value">{{ fileEditCount }} 次</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">检查点</span>
          <span class="metric-value">{{ checkpointCount }} 个</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">输入 Tokens</span>
          <span class="metric-value">{{ formatNum(stats.inputTokens) }}</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">输出 Tokens</span>
          <span class="metric-value">{{ formatNum(stats.outputTokens) }}</span>
        </div>
      </div>
    </div>

    <div class="eval-section">
      <div class="eval-section-title">文档解析</div>
      <div class="eval-metrics">
        <div class="eval-metric">
          <span class="metric-label">已上传文档</span>
          <span class="metric-value">{{ docStats.total }} 个</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">解析成功</span>
          <span class="metric-value good">{{ docStats.parsed }} 个</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">解析失败</span>
          <span class="metric-value" :class="{ bad: docStats.failed > 0 }">{{ docStats.failed }} 个</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">总分块数</span>
          <span class="metric-value">{{ docStats.chunks }} 块</span>
        </div>
      </div>
    </div>

    <div class="eval-section">
      <div class="eval-section-title">Skill 系统</div>
      <div class="eval-metrics">
        <div class="eval-metric">
          <span class="metric-label">已安装 Skill</span>
          <span class="metric-value">{{ skillCount }} 个</span>
        </div>
        <div class="eval-metric">
          <span class="metric-label">可用工具</span>
          <span class="metric-value">{{ toolCount }} 个</span>
        </div>
      </div>
    </div>

    <div class="eval-section">
      <div class="eval-section-title">Token 分布</div>
      <div class="token-bar-wrap">
        <div class="token-bar">
          <div class="token-seg input-seg" :style="{ width: inputPct + '%' }" :title="'输入: ' + formatNum(stats.inputTokens)"></div>
          <div class="token-seg output-seg" :style="{ width: outputPct + '%' }" :title="'输出: ' + formatNum(stats.outputTokens)"></div>
        </div>
        <div class="token-legend">
          <span class="legend-item"><span class="legend-dot input-dot"></span>输入 {{ inputPct }}%</span>
          <span class="legend-item"><span class="legend-dot output-dot"></span>输出 {{ outputPct }}%</span>
        </div>
      </div>
    </div>
  </div>

  <!-- Modal mode -->
  <Transition v-else name="modal">
    <div v-if="modelValue" class="modal-overlay" @click.self="$emit('update:modelValue', false)">
      <div class="modal-box eval-modal">
        <div class="modal-header">
          <span class="modal-title">实验评测</span>
          <button class="modal-close" @click="$emit('update:modelValue', false)">&times;</button>
        </div>
        <div class="eval-body">
          <div class="eval-cards">
            <div class="eval-card">
              <div class="eval-card-label">Agent 步骤</div>
              <div class="eval-card-value">{{ stats.steps }}</div>
            </div>
            <div class="eval-card">
              <div class="eval-card-label">总 Tokens</div>
              <div class="eval-card-value">{{ formatNum(stats.inputTokens + stats.outputTokens) }}</div>
            </div>
            <div class="eval-card">
              <div class="eval-card-label">缓存命中率</div>
              <div class="eval-card-value" :class="cacheClass">{{ (stats.cacheHitRate * 100).toFixed(1) }}%</div>
            </div>
            <div class="eval-card">
              <div class="eval-card-label">费用</div>
              <div class="eval-card-value">${{ stats.totalCost.toFixed(4) }}</div>
            </div>
          </div>

          <div class="eval-section">
            <div class="eval-section-title">Coding Agent</div>
            <div class="eval-metrics">
              <div class="eval-metric">
                <span class="metric-label">工具调用</span>
                <span class="metric-value">{{ toolCallCount }} 次</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">文件修改</span>
                <span class="metric-value">{{ fileEditCount }} 次</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">检查点</span>
                <span class="metric-value">{{ checkpointCount }} 个</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">输入 Tokens</span>
                <span class="metric-value">{{ formatNum(stats.inputTokens) }}</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">输出 Tokens</span>
                <span class="metric-value">{{ formatNum(stats.outputTokens) }}</span>
              </div>
            </div>
          </div>

          <div class="eval-section">
            <div class="eval-section-title">文档解析</div>
            <div class="eval-metrics">
              <div class="eval-metric">
                <span class="metric-label">已上传文档</span>
                <span class="metric-value">{{ docStats.total }} 个</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">解析成功</span>
                <span class="metric-value good">{{ docStats.parsed }} 个</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">解析失败</span>
                <span class="metric-value" :class="{ bad: docStats.failed > 0 }">{{ docStats.failed }} 个</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">总分块数</span>
                <span class="metric-value">{{ docStats.chunks }} 块</span>
              </div>
            </div>
          </div>

          <div class="eval-section">
            <div class="eval-section-title">Skill 系统</div>
            <div class="eval-metrics">
              <div class="eval-metric">
                <span class="metric-label">已安装 Skill</span>
                <span class="metric-value">{{ skillCount }} 个</span>
              </div>
              <div class="eval-metric">
                <span class="metric-label">可用工具</span>
                <span class="metric-value">{{ toolCount }} 个</span>
              </div>
            </div>
          </div>

          <div class="eval-section">
            <div class="eval-section-title">Token 分布</div>
            <div class="token-bar-wrap">
              <div class="token-bar">
                <div class="token-seg input-seg" :style="{ width: inputPct + '%' }" :title="'输入: ' + formatNum(stats.inputTokens)"></div>
                <div class="token-seg output-seg" :style="{ width: outputPct + '%' }" :title="'输出: ' + formatNum(stats.outputTokens)"></div>
              </div>
              <div class="token-legend">
                <span class="legend-item"><span class="legend-dot input-dot"></span>输入 {{ inputPct }}%</span>
                <span class="legend-item"><span class="legend-dot output-dot"></span>输出 {{ outputPct }}%</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useStatsStore } from '../stores/stats'
import { useCheckpointStore } from '../stores/checkpoint'
import { useChatStore } from '../stores/chat'

const props = defineProps({
  modelValue: Boolean,
  embedded: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const statsStore = useStatsStore()
const checkpointStore = useCheckpointStore()
const chatStore = useChatStore()

const docStats = ref({ total: 0, parsed: 0, failed: 0, chunks: 0 })
const skillCount = ref(0)

const stats = computed(() => statsStore)
const checkpointCount = computed(() => checkpointStore.checkpoints.length)

const toolCallCount = computed(() => {
  return chatStore.messages.filter(m => m.role === 'tool').length
})

const fileEditCount = computed(() => {
  return chatStore.messages.filter(m => m.role === 'tool' && (m.name === 'Edit' || m.name === 'Write')).length
})

const toolCount = computed(() => 11)

const totalTokens = computed(() => statsStore.inputTokens + statsStore.outputTokens)
const inputPct = computed(() => {
  if (!totalTokens.value) return 50
  return Math.round((statsStore.inputTokens / totalTokens.value) * 100)
})
const outputPct = computed(() => 100 - inputPct.value)

const cacheClass = computed(() => {
  const r = statsStore.cacheHitRate
  if (r >= 0.6) return 'good'
  if (r >= 0.3) return 'warn'
  return 'bad'
})

function formatNum(n) {
  if (!n) return '0'
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}

async function fetchData() {
  try {
    const res = await fetch('/api/documents')
    const data = await res.json()
    const docs = data.documents || []
    docStats.value = {
      total: docs.length,
      parsed: docs.filter(d => d.status === 'parsed').length,
      failed: docs.filter(d => d.status === 'error').length,
      chunks: docs.reduce((sum, d) => sum + (d.chunk_count || 0), 0),
    }
  } catch {}
  try {
    const res = await fetch('/api/skills')
    const data = await res.json()
    skillCount.value = (data.skills || []).length
  } catch {}
}

// Modal mode: fetch when opened
watch(() => props.modelValue, (val) => {
  if (val) fetchData()
})

// Embedded mode: fetch on mount
if (props.embedded) {
  onMounted(() => fetchData())
}
</script>

<style scoped>
.eval-embedded {
  height: 100%;
  overflow-y: auto;
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.eval-modal {
  width: 640px;
  max-width: 90vw;
  max-height: 80vh;
}

.eval-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.eval-cards {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr 1fr;
  gap: 8px;
}

.eval-card {
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.eval-card-label {
  font-size: 10px;
  color: var(--ink-light);
  font-family: var(--font-serif);
  letter-spacing: 0.3px;
}

.eval-card-value {
  font-size: 18px;
  font-weight: 700;
  color: var(--ink-dark);
  font-family: var(--font-mono);
}

.eval-card-value.good { color: var(--jade-green, #4a9e6e); }
.eval-card-value.warn { color: var(--accent-orange, #b8860b); }
.eval-card-value.bad { color: var(--seal-red, #c4463a); }

.eval-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.eval-section-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-serif);
  padding-bottom: 4px;
  border-bottom: 1px solid var(--ink-faint);
}

.eval-metrics {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
}

.eval-metric {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 8px;
  font-size: 12px;
}

.metric-label {
  color: var(--ink-light);
}

.metric-value {
  color: var(--ink-dark);
  font-family: var(--font-mono);
  font-weight: 600;
}

.metric-value.good { color: var(--jade-green, #4a9e6e); }
.metric-value.bad { color: var(--seal-red, #c4463a); }

/* Token bar */
.token-bar-wrap {
  padding: 4px 0;
}

.token-bar {
  display: flex;
  height: 8px;
  border-radius: 4px;
  overflow: hidden;
  background: var(--ink-faint);
}

.token-seg {
  height: 100%;
  transition: width 0.4s ease;
  min-width: 2px;
}

.input-seg { background: var(--mountain-blue); }
.output-seg { background: var(--jade-green, #4a9e6e); }

.token-legend {
  display: flex;
  gap: 16px;
  margin-top: 6px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
}

.legend-dot {
  width: 8px;
  height: 8px;
  border-radius: 2px;
}

.input-dot { background: var(--mountain-blue); }
.output-dot { background: var(--jade-green, #4a9e6e); }
</style>
