<template>
  <div class="tool-call" :class="[`tool-${tool.name?.toLowerCase()}`, { expanded }]">
    <div class="tool-call-header" @click="toggleExpand">
      <span class="tool-icon">{{ toolIcon }}</span>
      <span class="tool-name">{{ toolLabel }}</span>
      <span v-if="briefText" class="tool-arg" :title="fullArgText">{{ briefText }}</span>
      <span class="tool-status-badge" :class="tool.status">
        <span v-if="tool.status === 'running'" class="spinner"></span>
        {{ tool.status === 'running' ? '运行中' : '完成' }}
      </span>
      <span v-if="tool.duration" class="tool-duration">{{ formatDuration(tool.duration) }}</span>
      <span class="expand-icon" :class="{ open: expanded }">▸</span>
    </div>
    <Transition name="expand">
      <div v-if="expanded" class="tool-call-body">
        <!-- Bash: show command + output -->
        <template v-if="tool.name === 'Bash' && tool.args?.command">
          <div class="cmd-block">
            <span class="cmd-prompt">$</span>
            <code class="cmd-text">{{ tool.args.command }}</code>
          </div>
          <div v-if="tool.result" class="result-block">
            <pre>{{ truncatedResult }}</pre>
          </div>
        </template>
        <!-- Diff tools: show DiffViewer -->
        <template v-else-if="canShowDiff">
          <DiffViewer
            :visible="expanded"
            :path="diffPath"
            :tool-result="tool.result"
            @close="expanded = false"
          />
        </template>
        <!-- Other tools: show result -->
        <template v-else>
          <div v-if="tool.result" class="result-block">
            <pre>{{ truncatedResult }}</pre>
          </div>
          <div v-else class="result-block result-empty">
            <span>无输出</span>
          </div>
        </template>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import DiffViewer from './DiffViewer.vue'

const props = defineProps({
  tool: { type: Object, required: true },
  startExpanded: { type: Boolean, default: false }
})

const expanded = ref(props.startExpanded)

function toggleExpand() {
  expanded.value = !expanded.value
}

function formatDuration(ms) {
  if (ms < 1000) return `${ms}ms`
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
  return `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`
}

const toolIcon = computed(() => {
  const icons = {
    Glob: '🔍', Read: '', Grep: '🔎',
    Write: '✏️', Edit: '✂️', Bash: '⌨️',
    WebFetch: '🌐', WebSearch: '🔎',
    TodoWrite: '', Agent: '🤖',
    GitDiff: '📊'
  }
  return icons[props.tool.name] || '️'
})

const toolLabel = computed(() => {
  const labels = {
    Glob: '搜索文件', Read: '读取文件', Grep: '搜索内容',
    Write: '写入文件', Edit: '编辑文件', Bash: '执行命令',
    WebFetch: '抓取网页', WebSearch: '网络搜索',
    TodoWrite: '更新计划', Agent: '子任务',
    GitDiff: 'Git 变更'
  }
  return labels[props.tool.name] || props.tool.name
})

const briefText = computed(() => {
  const args = props.tool.args || {}
  switch (props.tool.name) {
    case 'Glob': return args.pattern || ''
    case 'Read': return args.file_path || ''
    case 'Grep': return args.pattern || ''
    case 'Write': return args.file_path || ''
    case 'Edit': return args.file_path || ''
    case 'Bash': return (args.command || '').slice(0, 60)
    case 'WebFetch': return args.url || ''
    case 'WebSearch': return args.query || ''
    case 'TodoWrite': return `${(args.todos || []).length} 项`
    case 'Agent': return args.description || ''
    case 'GitDiff': return args.path || '.'
    default: return ''
  }
})

const fullArgText = computed(() => {
  const args = props.tool.args || {}
  switch (props.tool.name) {
    case 'Bash': return args.command || ''
    case 'WebFetch': return args.url || ''
    case 'WebSearch': return args.query || ''
    default: return briefText.value
  }
})

const canShowDiff = computed(() => {
  return ['GitDiff', 'Edit', 'Write'].includes(props.tool.name) && props.tool.status === 'done'
})

const diffPath = computed(() => {
  const args = props.tool.args || {}
  if (props.tool.name === 'GitDiff') return args.path || '.'
  return args.file_path || '.'
})

const truncatedResult = computed(() => {
  if (!props.tool.result) return ''
  const text = typeof props.tool.result === 'string' ? props.tool.result : JSON.stringify(props.tool.result, null, 2)
  if (text.length > 500) return text.slice(0, 500) + '\n... (truncated)'
  return text
})
</script>

<style scoped>
.tool-call {
  width: 100%;
  border-radius: 8px;
  overflow: hidden;
  background: rgba(43, 43, 43, 0.025);
  border: 1px solid rgba(43, 43, 43, 0.07);
  transition: border-color 0.2s, box-shadow 0.2s;
  margin: 4px 0;
}

.tool-call:hover {
  border-color: rgba(43, 43, 43, 0.15);
}

.tool-call.expanded {
  border-color: rgba(43, 43, 43, 0.14);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
}

.tool-call-header {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 12px;
  cursor: pointer;
  user-select: none;
  font-size: 12px;
  line-height: 1.4;
  min-height: 32px;
  transition: background 0.12s;
}

.tool-call-header:hover {
  background: rgba(43, 43, 43, 0.04);
}

.tool-icon {
  font-size: 13px;
  flex-shrink: 0;
  opacity: 0.65;
  width: 18px;
  text-align: center;
}

.tool-name {
  font-weight: 600;
  color: var(--ink-medium, #555);
  font-size: 12px;
  flex-shrink: 0;
  letter-spacing: 0.01em;
}

.tool-arg {
  color: var(--ink-light, #999);
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 300px;
  flex-shrink: 1;
}

.tool-status-badge {
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 10px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-family: var(--font-sans, sans-serif);
  font-weight: 500;
}

.tool-status-badge.running {
  background: rgba(184, 134, 11, 0.1);
  color: #b8860b;
}

.tool-status-badge.done {
  background: rgba(34, 134, 58, 0.08);
  color: #22863a;
}

.spinner {
  width: 8px;
  height: 8px;
  border: 1.5px solid rgba(184, 134, 11, 0.3);
  border-top-color: #b8860b;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.tool-duration {
  font-size: 10px;
  color: var(--ink-light, #aaa);
  font-family: var(--font-mono, monospace);
  flex-shrink: 0;
}

.expand-icon {
  font-size: 10px;
  color: var(--ink-light, #aaa);
  transition: transform 0.2s ease;
  flex-shrink: 0;
  margin-left: auto;
}

.expand-icon.open {
  transform: rotate(90deg);
}

/* ---- Expanded body ---- */
.tool-call-body {
  border-top: 1px solid rgba(43, 43, 43, 0.07);
  padding: 10px 12px;
  background: rgba(0, 0, 0, 0.015);
}

/* Terminal-style command block */
.cmd-block {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 12px;
  background: rgba(30, 30, 30, 0.06);
  border-radius: 6px;
  margin-bottom: 8px;
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  font-size: 12px;
  line-height: 1.6;
}

.cmd-prompt {
  color: var(--ink-light, #888);
  font-weight: 700;
  flex-shrink: 0;
  user-select: none;
  opacity: 0.5;
}

.cmd-text {
  color: var(--ink-dark, #2b2b2b);
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 12px;
}

/* Result output block */
.result-block {
  padding: 8px 12px;
  background: rgba(0, 0, 0, 0.025);
  border-radius: 6px;
  border: 1px solid rgba(43, 43, 43, 0.05);
  max-height: 220px;
  overflow: auto;
}

.result-block pre {
  margin: 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--ink-medium, #555);
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  white-space: pre-wrap;
  word-break: break-word;
}

.result-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
}

.result-empty span {
  font-size: 11px;
  color: var(--ink-light, #aaa);
  font-style: italic;
}

/* Custom scrollbar for result blocks */
.result-block::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}

.result-block::-webkit-scrollbar-track {
  background: transparent;
}

.result-block::-webkit-scrollbar-thumb {
  background: rgba(43, 43, 43, 0.12);
  border-radius: 3px;
}

.result-block::-webkit-scrollbar-thumb:hover {
  background: rgba(43, 43, 43, 0.22);
}

/* Expand/collapse animation */
.expand-enter-active,
.expand-leave-active {
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

.expand-enter-from,
.expand-leave-to {
  max-height: 0;
  opacity: 0;
}

.expand-enter-to,
.expand-leave-from {
  max-height: 800px;
  opacity: 1;
}
</style>
