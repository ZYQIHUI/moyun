<template>
  <div class="diff-viewer" v-if="visible">
    <div class="diff-header">
      <span class="diff-title">{{ title }}</span>
      <div class="diff-stats" v-if="lines.length">
        <span class="diff-stat-add">+{{ addCount }}</span>
        <span class="diff-stat-del">-{{ delCount }}</span>
      </div>
      <button class="diff-close" @click="$emit('close')">&times;</button>
    </div>
    <div class="diff-body" v-if="lines.length">
      <div
        v-for="(line, i) in lines"
        :key="i"
        class="diff-line"
        :class="line.type"
      >
        <span class="line-no" v-if="line.type !== 'header'">{{ line.no }}</span>
        <span class="line-gutter" v-else></span>
        <span class="line-prefix" v-if="line.type !== 'header'">{{ line.prefix }}</span>
        <span class="line-content">{{ line.text }}</span>
      </div>
    </div>
    <div class="diff-empty" v-else-if="loading">加载中...</div>
    <div class="diff-empty" v-else>没有检测到变更</div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  path: { type: String, default: '.' },
  toolResult: { type: String, default: null }
})

defineEmits(['close'])

const rawDiff = ref('')
const loading = ref(false)

// Fetch diff from API when opened
watch(() => props.visible, async (val) => {
  if (!val) return
  // If we already have data, don't refetch
  if (rawDiff.value) return
  // If toolResult contains a real diff (starts with "Diff:" or has diff lines), use it
  if (props.toolResult && props.toolResult.length > 200 && props.toolResult.includes('\ndiff ')) {
    rawDiff.value = props.toolResult
    return
  }
  // Otherwise fetch fresh diff from API
  loading.value = true
  try {
    const url = props.path && props.path !== '.'
      ? `/api/diff?path=${encodeURIComponent(props.path)}`
      : '/api/diff'
    const res = await fetch(url)
    const data = await res.json()
    rawDiff.value = data.diff || ''
  } catch (e) {
    console.error('[DiffViewer] fetch failed:', e)
    rawDiff.value = ''
  } finally {
    loading.value = false
  }
})

const title = computed(() => {
  if (props.path && props.path !== '.') return props.path
  return '工作区变更'
})

// Parse unified diff into structured lines
const lines = computed(() => {
  const text = rawDiff.value
  if (!text) return []
  const result = []
  let addCount = 0
  let delCount = 0

  // Extract the diff portion (after "Summary:" section if present)
  let diffText = text
  const diffIdx = text.indexOf('\nDiff:\n')
  if (diffIdx >= 0) {
    diffText = text.slice(diffIdx + 7)
  }

  const rawLines = diffText.split('\n')
  let lineNo = 0

  for (const line of rawLines) {
    if (line.startsWith('+++') || line.startsWith('---')) {
      result.push({ type: 'header', text: line, prefix: '', no: '' })
    } else if (line.startsWith('@@')) {
      result.push({ type: 'header', text: line, prefix: '', no: '' })
      // Try to extract line number
      const match = line.match(/@@ -\d+(?:,\d+)? \+(\d+)/)
      if (match) lineNo = parseInt(match[1])
    } else if (line.startsWith('diff --git') || line.startsWith('index ') || line.startsWith('new file') || line.startsWith('deleted file')) {
      result.push({ type: 'header', text: line, prefix: '', no: '' })
    } else if (line.startsWith('+')) {
      result.push({ type: 'add', text: line.slice(1), prefix: '+', no: lineNo })
      lineNo++
      addCount++
    } else if (line.startsWith('-')) {
      result.push({ type: 'del', text: line.slice(1), prefix: '-', no: '' })
      delCount++
    } else if (line.startsWith(' ')) {
      result.push({ type: 'ctx', text: line.slice(1), prefix: ' ', no: lineNo })
      lineNo++
    } else if (line.trim()) {
      result.push({ type: 'ctx', text: line, prefix: '', no: '' })
    }
  }

  return result
})

const addCount = computed(() => lines.value.filter(l => l.type === 'add').length)
const delCount = computed(() => lines.value.filter(l => l.type === 'del').length)
</script>

<style scoped>
.diff-viewer {
  margin-top: 8px;
  border: 1px solid rgba(90, 122, 138, 0.15);
  border-radius: 6px;
  overflow: hidden;
  background: #fafbfc;
}

.diff-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  background: #f0f2f5;
  border-bottom: 1px solid rgba(90, 122, 138, 0.12);
  font-size: 12px;
}

.diff-title {
  font-family: var(--font-mono, monospace);
  color: var(--ink-dark, #333);
  font-weight: 600;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.diff-stats {
  display: flex;
  gap: 6px;
  font-size: 11px;
  font-family: var(--font-mono, monospace);
  flex-shrink: 0;
}

.diff-stat-add {
  color: #22863a;
  font-weight: 600;
}

.diff-stat-del {
  color: #cb2431;
  font-weight: 600;
}

.diff-close {
  background: none;
  border: none;
  font-size: 16px;
  color: #999;
  cursor: pointer;
  padding: 0 2px;
  line-height: 1;
  flex-shrink: 0;
}

.diff-close:hover {
  color: #333;
}

.diff-body {
  max-height: 360px;
  overflow: auto;
  font-family: var(--font-mono, monospace);
  font-size: 12px;
  line-height: 1.55;
}

.diff-line {
  display: flex;
  min-height: 20px;
  padding: 0 12px 0 0;
  white-space: pre-wrap;
  word-break: break-all;
}

.diff-line.add {
  background: #e6ffec;
  color: #22863a;
}

.diff-line.del {
  background: #ffeef0;
  color: #cb2431;
}

.diff-line.header {
  background: #f0f2f5;
  color: #666;
  font-style: italic;
  padding: 0 12px;
}

.diff-line.ctx {
  background: transparent;
  color: #444;
}

.line-no {
  width: 44px;
  flex-shrink: 0;
  text-align: right;
  padding-right: 8px;
  color: #999;
  font-size: 11px;
  user-select: none;
  border-right: 1px solid rgba(0,0,0,0.06);
}

.line-gutter {
  width: 44px;
  flex-shrink: 0;
}

.line-prefix {
  width: 16px;
  flex-shrink: 0;
  text-align: center;
  font-weight: 700;
  user-select: none;
}

.line-content {
  flex: 1;
  padding-left: 4px;
  white-space: pre-wrap;
  word-break: break-all;
}

.diff-empty {
  padding: 20px;
  text-align: center;
  color: #999;
  font-size: 12px;
}
</style>
