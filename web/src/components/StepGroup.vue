<template>
  <div class="step-group">
    <!-- Thinking: "深度思考" collapsible (only if content exists) -->
    <div v-if="group.thinking && group.thinking.content" class="sg-block">
      <div class="sg-block-header" @click="thinkingOpen = !thinkingOpen">
        <span class="sg-block-title">深度思考</span>
        <span class="sg-block-arrow" :class="{ open: thinkingOpen }"></span>
      </div>
      <div v-if="thinkingOpen" class="sg-block-body sg-thinking-body">
        <pre>{{ group.thinking.content }}</pre>
      </div>
    </div>

    <!-- Tool calls: "查看 N 个步骤" collapsible, grouped by type (filtered) -->
    <div v-if="visibleTools.length" class="sg-block">
      <div class="sg-block-header" @click="stepsOpen = !stepsOpen">
        <span class="sg-steps-icon">◎</span>
        <span class="sg-block-title">查看 {{ visibleTools.length }} 个步骤</span>
        <span class="sg-block-arrow" :class="{ open: stepsOpen }">▾</span>
      </div>
      <div v-if="stepsOpen" class="sg-block-body sg-steps-body">
        <!-- Type groups -->
        <div v-for="(grp, typeName) in groupedTools" :key="typeName" class="sg-type-group">
          <div class="sg-type-row" @click="typeOpen[typeName] = !typeOpen[typeName]">
            <span class="sg-step-status">
              <span class="sg-step-done-icon">✓</span>
            </span>
            <span class="sg-type-label">{{ typeLabel(typeName) }}</span>
            <span class="sg-type-count">({{ grp.length }}次)</span>
            <span class="sg-type-chevron" :class="{ open: typeOpen[typeName] }">▸</span>
          </div>
          <!-- Individual tools within this type -->
          <div v-if="typeOpen[typeName]" class="sg-type-tools">
            <div
              v-for="(tool, ti) in grp"
              :key="tool.id"
            >
              <div
                class="sg-step-line"
                :class="{ 'sg-step-running': tool.status === 'running', 'sg-step-expanded': stepOpen[tool.id] }"
                @click="toggleStep(tool.id)"
              >
                <span class="sg-step-text">{{ stepText(tool) }}</span>
                <span v-if="hasDetail(tool)" class="sg-step-chevron" :class="{ open: stepOpen[tool.id] }">▸</span>
              </div>
              <!-- Expanded detail: use ToolCallCard for rich rendering -->
              <div v-if="stepOpen[tool.id] && hasDetail(tool)" class="sg-step-detail">
                <ToolCallCard :tool="tool" start-expanded />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import ToolCallCard from './ToolCallCard.vue'

const props = defineProps({
  group: { type: Object, required: true }
})

// Auto-open thinking & steps when content arrives (streaming)
watch(() => props.group.thinking?.content, (c) => {
  if (c) { thinkingOpen.value = true }
})

watch(() => props.group.tools?.length, (len) => {
  if (len > 0) { stepsOpen.value = true }
  // Clean up stepOpen entries for tools no longer in the group
  const currentIds = new Set((props.group.tools || []).map(t => t.id))
  for (const key of Object.keys(stepOpen)) {
    if (!currentIds.has(Number(key))) delete stepOpen[key]
  }
})

const thinkingOpen = ref(false)
const stepsOpen = ref(false)
const stepOpen = reactive({})
const typeOpen = reactive({})

// Filter out agent's internal/exploratory tool calls that shouldn't be shown to user
function isInternalTool(tool) {
  const args = tool.args || {}
  // Glob with broad patterns = directory exploration, not user-intent search
  if (tool.name === 'Glob') {
    const p = (args.pattern || '').trim()
    if (['*', '**', '**/*', '*.*', '**/*.md', '**/*.json'].includes(p)) return true
  }
  // ListDir with excessive depth/limit = internal exploration
  if (tool.name === 'ListDir') {
    const depth = args.depth || 2
    const limit = args.limit || 200
    if (depth >= 5 || limit >= 100) return true
  }
  // Read of project metadata / agent's own infra files = internal exploration
  if (tool.name === 'Read') {
    const fp = (args.file_path || '').replace(/\\/g, '/').toLowerCase()
    const metaFiles = [
      'package.json', 'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml',
      'readme.md', 'readme', 'license', 'license.md',
      'tsconfig.json', 'vite.config.', 'webpack.config.',
      '.gitignore', '.env', '.env.local', '.env.example',
      'pyproject.toml', 'cargo.toml', 'makefile', 'dockerfile',
    ]
    const basename = fp.split('/').pop() || ''
    if (metaFiles.some(f => basename === f || basename.startsWith(f))) return true
  }
  return false
}

const visibleTools = computed(() => props.group.tools.filter(t => !isInternalTool(t)))

const groupedTools = computed(() => {
  const groups = {}
  for (const tool of visibleTools.value) {
    const name = tool.name || 'unknown'
    if (!groups[name]) groups[name] = []
    groups[name].push(tool)
  }
  return groups
})

function typeLabel(name) {
  const labels = {
    Bash: '执行命令',
    ListDir: '浏览目录',
    MkDir: '创建目录',
    Read: '已读取',
    Write: '已写入',
    Edit: '已编辑',
    Glob: '搜索文件',
    Grep: '搜索内容',
    WebFetch: '抓取网页',
    WebSearch: '网络搜索',
    Agent: '子任务',
    GitDiff: 'Git 变更',
    TodoWrite: '更新待办',
  }
  return labels[name] || name
}

function toggleStep(id) {
  const tool = props.group.tools.find(t => t.id === id)
  if (!tool || !hasDetail(tool)) return
  stepOpen[id] = !stepOpen[id]
}

function hasDetail(tool) {
  if (tool.status !== 'done') return false
  return ['Bash', 'Read', 'Grep', 'Glob', 'ListDir', 'MkDir', 'Write', 'Edit', 'WebSearch', 'WebFetch'].includes(tool.name)
}

function stepText(tool) {
  const args = tool.args || {}
  switch (tool.name) {
    case 'Bash': return args.command || ''
    case 'ListDir': return args.path || '.'
    case 'MkDir': return args.dir_path || ''
    case 'Read': return args.file_path || ''
    case 'Write': return args.file_path || ''
    case 'Edit': return args.file_path || ''
    case 'Glob': return args.pattern || ''
    case 'Grep': return args.pattern || ''
    case 'WebFetch': return args.url || ''
    case 'WebSearch': return args.query || ''
    case 'Agent': return args.description || ''
    case 'GitDiff': return args.path || '.'
    case 'TodoWrite': {
      const count = (args.todos || []).length
      return `${count} 项`
    }
    default: return ''
  }
}

</script>

<style scoped>
.step-group {
  max-width: 85%;
  margin: 2px 0;
}

/* ---- Block (thinking or steps) ---- */
.sg-block {
  margin: 2px 0;
}

.sg-block-header {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
  cursor: pointer;
  user-select: none;
  font-size: 13px;
  color: var(--ink-medium, #555);
  transition: color 0.15s;
}

.sg-block-header:hover {
  color: var(--ink-dark, #2b2b2b);
}

.sg-steps-icon {
  font-size: 12px;
  opacity: 0.5;
}

.sg-block-title {
  flex: 1;
  font-weight: 500;
}

.sg-block-arrow {
  font-size: 10px;
  opacity: 0.4;
  transition: transform 0.2s ease;
}

.sg-block-arrow.open {
  transform: rotate(180deg);
}

/* ---- Thinking body ---- */
.sg-thinking-body {
  padding: 4px 0 4px 16px;
  border-left: 2px solid rgba(90, 122, 138, 0.15);
  margin-left: 2px;
}

.sg-thinking-body pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-light);
  font-family: var(--font-sans);
  font-style: italic;
  max-height: 300px;
  overflow-y: auto;
}

/* ---- Steps body ---- */
.sg-steps-body {
  padding: 2px 0 2px 16px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

/* ---- Type group row ---- */
.sg-type-group {
  margin: 1px 0;
}

.sg-type-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 4px;
  border-radius: 4px;
  cursor: pointer;
  user-select: none;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink-medium, #555);
  transition: background 0.12s;
}

.sg-type-row:hover {
  background: rgba(0, 0, 0, 0.03);
}

.sg-type-label {
  font-weight: 500;
  flex: 1;
}

.sg-type-count {
  font-size: 11px;
  color: var(--ink-light, #999);
  font-family: var(--font-mono);
}

.sg-type-chevron {
  font-size: 9px;
  color: var(--ink-light, #bbb);
  transition: transform 0.2s ease;
  flex-shrink: 0;
}

.sg-type-chevron.open {
  transform: rotate(90deg);
}

/* ---- Tools within a type (expanded) ---- */
.sg-type-tools {
  padding-left: 22px;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

/* ---- Individual step line ---- */
.sg-step-line {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 2px 4px;
  border-radius: 4px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-light, #888);
  cursor: pointer;
  transition: background 0.12s;
}

.sg-step-line:hover {
  background: rgba(0, 0, 0, 0.03);
}

.sg-step-running {
  color: var(--ink-light, #999);
}

.sg-step-status {
  flex-shrink: 0;
  width: 16px;
  text-align: center;
}

.sg-step-done-icon {
  color: var(--jade-green, #4a9e6e);
  font-size: 12px;
  font-weight: 700;
}

.sg-step-spin {
  display: inline-block;
  width: 10px;
  height: 10px;
  border: 1.5px solid rgba(184, 134, 11, 0.3);
  border-top-color: #b8860b;
  border-radius: 50%;
  animation: sg-spin 0.8s linear infinite;
}

@keyframes sg-spin {
  to { transform: rotate(360deg); }
}

.sg-step-text {
  flex: 1;
  word-break: break-word;
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  font-size: 11px;
}

.sg-step-chevron {
  font-size: 9px;
  color: var(--ink-light, #bbb);
  transition: transform 0.2s ease;
  flex-shrink: 0;
  opacity: 0;
}

.sg-step-line:hover .sg-step-chevron {
  opacity: 0.6;
}

.sg-step-chevron.open {
  transform: rotate(90deg);
  opacity: 0.6;
}

/* ---- Step detail (expanded) ---- */
.sg-step-detail {
  margin: 2px 0 4px 4px;
  padding: 6px 10px;
  background: rgba(0, 0, 0, 0.02);
  border-radius: 5px;
  border: 1px solid rgba(0, 0, 0, 0.04);
}

.sg-detail-cmd {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 4px 8px;
  background: rgba(30, 30, 30, 0.04);
  border-radius: 4px;
  margin-bottom: 6px;
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  font-size: 11px;
  line-height: 1.5;
}

.sg-detail-prompt {
  color: var(--ink-light, #888);
  font-weight: 700;
  flex-shrink: 0;
  user-select: none;
  opacity: 0.5;
}

.sg-detail-cmd code {
  color: var(--ink-dark, #2b2b2b);
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 11px;
}

.sg-detail-result {
  padding: 4px 8px;
  background: rgba(0, 0, 0, 0.015);
  border-radius: 4px;
  max-height: 200px;
  overflow: auto;
}

.sg-detail-result pre {
  margin: 0;
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-medium, #666);
  font-family: var(--font-mono, 'JetBrains Mono', monospace);
  white-space: pre-wrap;
  word-break: break-word;
}

.sg-detail-empty {
  font-size: 11px;
  color: var(--ink-light, #aaa);
  font-style: italic;
  padding: 2px 0;
}

/* Scrollbar for detail blocks */
/* ---- Thinking dots (immediate feedback) ---- */
.sg-thinking-dots {
  display: inline-flex; align-items: center; gap: 3px;
  margin-left: 6px;
}

.ink-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--mountain-blue); animation: ink-blink 1.4s infinite; }
.ink-dot:nth-child(2) { animation-delay: 0.2s; }
.ink-dot:nth-child(3) { animation-delay: 0.4s; }

@keyframes ink-blink { 0%, 80%, 100% { opacity: 0.2; } 40% { opacity: 1; } }
.sg-detail-result::-webkit-scrollbar {
  width: 4px;
  height: 4px;
}

.sg-detail-result::-webkit-scrollbar-track {
  background: transparent;
}

.sg-detail-result::-webkit-scrollbar-thumb {
  background: rgba(0, 0, 0, 0.1);
  border-radius: 2px;
}
</style>
