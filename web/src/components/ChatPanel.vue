<template>
  <div class="chat-panel">
    <!-- EMPTY STATE -->
    <div v-if="chatStore.messages.length === 0" class="empty-hero">
      <div class="hero-logo">
        <div class="empty-seal">墨</div>
        <div class="empty-title">墨韵 Coding Agent</div>
      </div>

      <div class="hero-card">
        <div class="input-inner hero-inner" @drop.prevent="onFileDrop" @dragover.prevent>
          <textarea
            ref="inputRef"
            v-model="inputText"
            class="hero-input"
            placeholder="输入任务... (Enter 发送, Shift+Enter 换行)"
            :disabled="agentStore.status === 'running'"
            @keydown="onKeydown"
            @blur="onTextareaBlur"
          />
          <!-- File attachment chips (hero) -->
          <div v-if="attachedFiles.length" class="file-chips">
            <div v-for="(f, i) in attachedFiles" :key="i" class="file-chip">
              <span class="file-chip-name">{{ f.name }}</span>
              <span class="file-chip-size">{{ formatFileSize(f.size) }}</span>
              <button class="file-chip-remove" @click="removeFile(i)">&times;</button>
            </div>
          </div>
          <!-- Slash command popup (empty state) -->
          <div v-if="showSlashMenu && filteredSlashSkills.length" class="slash-menu">
            <div
              v-for="(skill, i) in filteredSlashSkills" :key="skill.name"
              class="slash-item"
              :class="{ active: i === slashIndex }"
              @mousedown.prevent
              @click="applySlash(skill)"
            >
              <span class="slash-icon">/</span>
              <div class="slash-text">
                <span class="slash-name">{{ skill.name }}</span>
                <span v-if="skill.description" class="slash-desc">{{ skill.description }}</span>
              </div>
            </div>
          </div>
          <div class="hero-bottom">
            <div class="hero-tools">
              <div class="hero-dropdown" ref="projDropdownRef">
                <button class="hero-dropdown-btn" @click="toggleProjMenu">
                  <span class="hero-dropdown-label">{{ projectLabel }}</span>
                  <span class="hero-dropdown-arrow" :class="{ open: showProjMenu }">▾</span>
                </button>
                <div v-if="showProjMenu" class="dd-menu">
                  <div class="dd-item" @click="openProjBrowser">选择现有项目</div>
                  <div class="dd-item" @click="openProjCreate">新建项目</div>

                  <div class="dd-item dd-divider" @click="clearProject">不使用项目</div>
                  <div v-if="currentProject" class="dd-foot">当前: {{ shortPath(currentProject) }}</div>
                </div>
              </div>

              <button class="upload-btn" @click="triggerSelect" title="上传文件">+</button>

              <div class="hero-spacer"></div>

              <span v-if="!projectStore.activeId" class="readonly-badge hero-badge" title="非项目模式：只读，不可编辑文件">只读</span>
              <div class="hero-dropdown" ref="modelDropdownRef">
                <button class="hero-dropdown-btn" @click="showModelMenu = !showModelMenu">
                  <span class="hero-dropdown-label">{{ displayModel || '选择模型' }}</span>
                  <span class="hero-dropdown-arrow" :class="{ open: showModelMenu }"></span>
                </button>
                <div v-if="showModelMenu" class="dd-menu">
                  <template v-if="uniqueModels.length">
                    <div
                      v-for="m in uniqueModels" :key="m.providerId + ':' + m.model"
                      class="dd-item"
                      :class="{ selected: isModelSelected(m) }"
                      @click="selectModel(m)"
                    >
                      <span class="dd-model-name">{{ m.model }}</span>
                      <span class="dd-model-provider">{{ m.providerName }}</span>
                      <span v-if="isModelSelected(m)" class="dd-model-check">&#10003;</span>
                    </div>
                    <div class="dd-divider"></div>
                  </template>
                  <div class="dd-item dd-add-model" @click.stop="emit('open-settings', 'provider'); showModelMenu = false">
                     添加模型
                  </div>
                </div>
              </div>

              <button
                class="send-btn"
                :class="{ 'stop-mode': agentStore.status === 'running' }"
                :disabled="!inputText.trim() && agentStore.status !== 'running'"
                @click="agentStore.status === 'running' ? stopAgent() : send()"
                :title="agentStore.status === 'running' ? '停止生成' : '发送'"
              >{{ agentStore.status === 'running' ? '■' : '↑' }}</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- NORMAL STATE -->
    <template v-else>
      <div ref="messagesRef" class="messages-area">
        <div class="messages-inner">
          <template v-for="(item, idx) in groupedMessages" :key="item.type === 'single' ? item.msg.id : 'sg-' + idx">
            <!-- Single message: user / agent / error / streaming -->
            <template v-if="item.type === 'single'">
              <div v-if="item.msg.role === 'user'" class="message user-message">
                <div class="user-bubble" @click="editMessage(item.msg)" title="点击编辑">
                  <pre class="bubble-text">{{ item.msg.content }}</pre>
                </div>
              </div>

              <div v-else-if="item.msg.role === 'agent'" class="message agent-message">
                <div class="agent-bubble">
                  <MarkdownRenderer :content="item.msg.content" />
                  <div class="bubble-footer">
                    <span class="reply-duration" v-if="getDuration(item.msg, idx)">{{ getDuration(item.msg, idx) }}</span>
                    <button class="copy-btn" @click="copyText(item.msg.content)" :title="copiedId === item.msg.id ? '已复制' : '复制'">
                      {{ copiedId === item.msg.id ? '✓' : '⧉' }}
                    </button>
                  </div>
                </div>
              </div>

              <div v-else-if="item.msg.streaming" class="message agent-message">
                <div class="agent-bubble streaming-bubble">
                  <pre class="bubble-text streaming-text">{{ item.msg.content }}<span class="streaming-cursor"></span></pre>
                </div>
              </div>

              <div v-else-if="item.msg.role === 'error'" class="message agent-message">
                <div class="error-bubble">
                  <div v-if="hasFoldMarkers(item.msg.content)" class="bubble-text">
                    <div class="error-summary">{{ errorSummary(item.msg.content) }}</div>
                    <details class="error-details">
                      <summary class="error-toggle">查看原始报错</summary>
                      <pre class="error-raw">{{ errorRaw(item.msg.content) }}</pre>
                    </details>
                  </div>
                  <pre v-else class="bubble-text">{{ item.msg.content }}</pre>
                </div>
              </div>
            </template>

            <!-- Step group: thinking + tool calls -->
            <div v-else-if="item.type === 'step-group'" class="message agent-message">
              <StepGroup :group="item" />
            </div>
            <!-- Commentary: thin status lines -->
            <div v-else-if="item.type === 'commentary'" class="commentary-line">
              <span class="commentary-text">{{ item.msg.content }}</span>
            </div>
          </template>
          <div ref="scrollAnchor"></div>
        </div>
        <button
          v-if="showScrollBtn"
          class="scroll-bottom-btn"
          @click="scrollToBottom"
          title="回到底部"
        >↓</button>
      </div>

      <div class="input-area">
        <div class="input-inner" @drop.prevent="onFileDrop" @dragover.prevent>
          <div class="input-card">
            <textarea
              ref="inputRef"
              v-model="inputText"
              class="chat-input"
              placeholder="输入任务... (Enter 发送, Shift+Enter 换行)"
              :disabled="agentStore.status === 'running'"
              @keydown="onKeydown"
              @blur="onTextareaBlur"
            />
            <!-- File attachment chips (normal) -->
            <div v-if="attachedFiles.length" class="file-chips">
              <div v-for="(f, i) in attachedFiles" :key="i" class="file-chip">
                <span class="file-chip-name">{{ f.name }}</span>
                <span class="file-chip-size">{{ formatFileSize(f.size) }}</span>
                <button class="file-chip-remove" @click="removeFile(i)">&times;</button>
              </div>
            </div>
            <!-- Slash command popup (normal state) -->
            <div v-if="showSlashMenu && filteredSlashSkills.length" class="slash-menu">
              <div
                v-for="(skill, i) in filteredSlashSkills" :key="skill.name"
                class="slash-item"
                :class="{ active: i === slashIndex }"
                @mousedown.prevent
                @click="applySlash(skill)"
              >
                <span class="slash-icon">/</span>
                <div class="slash-text">
                  <span class="slash-name">{{ skill.name }}</span>
                  <span v-if="skill.description" class="slash-desc">{{ skill.description }}</span>
                </div>
              </div>
            </div>
            <div class="input-bottom">
              <div class="input-actions">
                <ProjectSelector @select="agentStore.fetchContext(); emit('project-changed')" />
                <button class="upload-btn" @click="triggerSelect" title="上传文件">+</button>
                <div class="input-spacer"></div>
                <span v-if="!projectStore.activeId" class="readonly-badge" title="非项目模式：只读，不可编辑文件">只读</span>
                <div class="model-selector" ref="modelDropdownRef">
                  <button class="model-tag model-tag-btn" @click="showModelMenu = !showModelMenu" title="切换模型">
                    <span class="model-tag-text">{{ displayModel || '未配置' }}</span>
                    <span class="model-tag-arrow" :class="{ open: showModelMenu }">▾</span>
                  </button>
                  <div v-if="showModelMenu" class="model-menu">
                    <template v-if="uniqueModels.length">
                      <div
                        v-for="m in uniqueModels" :key="m.providerId + ':' + m.model"
                        class="model-menu-item"
                        :class="{ selected: isModelSelected(m) }"
                        @click="selectModel(m)"
                      >
                        <span class="model-menu-name">{{ m.model }}</span>
                        <span class="model-menu-provider">{{ m.providerName }}</span>
                        <span v-if="isModelSelected(m)" class="model-menu-check">&#10003;</span>
                      </div>
                    </template>
                    <div v-else class="model-menu-empty">
                      暂无模型
                      <span class="model-menu-link" @click.stop="emit('open-settings', 'provider'); showModelMenu = false">添加模型</span>
                    </div>
                  </div>
                </div>
                <button
                  class="send-btn"
                  :class="{ 'stop-mode': agentStore.status === 'running' }"
                  :disabled="!inputText.trim() && agentStore.status !== 'running'"
                  @click="agentStore.status === 'running' ? stopAgent() : send()"
                  :title="agentStore.status === 'running' ? '停止生成' : '发送'"
                >{{ agentStore.status === 'running' ? '■' : '↑' }}</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>

  <!-- Project browser modal -->
  <Transition name="modal">
    <div v-if="showProjBrowser" class="modal-overlay" @click.self="showProjBrowser = false">
      <div class="modal-box modal-large">
        <div class="modal-header">
          <span class="modal-title">选择项目文件夹</span>
          <button class="modal-close" @click="showProjBrowser = false">&times;</button>
        </div>
        <div class="path-bar">
          <button class="nav-btn" :disabled="!projBrowseData.parent" @click="fetchProjDirs(projBrowseData.parent)">&#8592;</button>
          <span class="path-text">{{ projBrowseData.current === 'drives' ? '此电脑' : projBrowseData.current }}</span>
        </div>
        <div class="search-bar">
          <span class="search-icon">⌕</span>
          <input v-model="projSearchQuery" class="search-input" placeholder="搜索文件夹..." />
          <span v-if="projSearchQuery" class="search-clear" @click="projSearchQuery = ''">&times;</span>
          <span v-if="projSearchQuery" class="search-count">{{ projFilteredDirs.length }} 个结果</span>
        </div>
        <div class="dir-list">
          <div v-for="dir in projFilteredDirs" :key="dir.path" class="dir-item"
            :class="{ selected: dir.path === projSelectedPath }"
            @click="projSelectedPath = dir.path" @dblclick="fetchProjDirs(dir.path)">
            <span class="dir-mark">·</span>
            <span class="dir-name">{{ dir.name }}</span>
          </div>
          <div v-if="projFilteredDirs.length === 0 && projBrowseData.dirs?.length > 0 && projSearchQuery" class="dir-empty">没有匹配的文件夹</div>
          <div v-else-if="!projBrowseData.dirs?.length" class="dir-empty">(空文件夹)</div>
        </div>
        <div class="modal-footer">
          <button class="btn-secondary" @click="showProjBrowser = false">取消</button>
          <button class="btn-primary" :disabled="!projSelectedPath" @click="confirmProjSelect">选择此文件夹</button>
        </div>
      </div>
    </div>
  </Transition>

  <!-- Create project modal -->
  <Transition name="modal">
    <div v-if="showProjCreate" class="modal-overlay" @click.self="showProjCreate = false">
      <div class="modal-box modal-small">
        <div class="modal-header">
          <span class="modal-title">新建项目</span>
          <button class="modal-close" @click="showProjCreate = false">&times;</button>
        </div>
        <div class="create-body">
          <label>父目录</label>
          <input v-model="projCreateParent" class="text-input" placeholder="例如: D:\Projects" />
          <label>项目名称</label>
          <input v-model="projCreateName" class="text-input" placeholder="my-project" />
        </div>
        <div class="modal-footer">
          <button class="btn-secondary" @click="showProjCreate = false">取消</button>
          <button class="btn-primary" :disabled="!projCreateParent || !projCreateName" @click="confirmProjCreate">创建</button>
        </div>
      </div>
    </div>
  </Transition>

  <!-- Keyboard shortcuts -->
  <div v-if="showShortcuts" class="shortcuts-overlay" @click="showShortcuts = false">
    <div class="shortcuts-modal" @click.stop>
      <h3>快捷键</h3>
      <div class="shortcuts-grid">
        <div class="shortcut-row"><kbd>Enter</kbd><span>发送消息</span></div>
        <div class="shortcut-row"><kbd>Shift</kbd> + <kbd>Enter</kbd><span>换行</span></div>
        <div class="shortcut-row"><kbd>Ctrl</kbd> + <kbd>/</kbd><span>显示快捷键</span></div>
        <div class="shortcut-row"><kbd>↑</kbd> <kbd>↓</kbd><span>斜杠菜单导航</span></div>
        <div class="shortcut-row"><kbd>Enter</kbd> / <kbd>Tab</kbd><span>选中斜杠命令</span></div>
        <div class="shortcut-row"><kbd>Esc</kbd><span>关闭菜单 / 面板</span></div>
        <div class="shortcut-row"><kbd>/</kbd><span>打开技能命令面板</span></div>
        <div class="shortcut-row"><kbd>↓</kbd><span>回到底部（滚动条出现时）</span></div>
      </div>
    </div>
  </div>

  <!-- Hidden file input for upload (must be outside v-if overlay) -->
  <input
    ref="fileInputRef"
    type="file"
    multiple
    accept=".png,.jpg,.jpeg,.bmp,.tiff,.txt,.csv,.md,.json,.pdf,.docx,.doc,.pptx,.ppt,.xlsx,.xls"
    style="display:none"
    @change="onFileSelected"
  />

  <!-- Upload error toast -->
  <Transition name="toast">
    <div v-if="uploadError" class="upload-toast" @click="uploadError = ''">
      {{ uploadError }}
    </div>
  </Transition>
</template>

<script setup>
import { ref, watch, nextTick, computed, onMounted, onBeforeUnmount } from 'vue'
import { useChatStore } from '../stores/chat'
import { useAgentStore } from '../stores/agent'
import { useConfigStore } from '../stores/config'
import { useStatsStore } from '../stores/stats'
import { useProviderStore } from '../stores/provider'
import { useProjectStore } from '../stores/project'
import { useSessionStore } from '../stores/session'
import { useCheckpointStore } from '../stores/checkpoint'
import StepGroup from './StepGroup.vue'
import ProjectSelector from './ProjectSelector.vue'
import MarkdownRenderer from './MarkdownRenderer.vue'
import { useFileUpload } from '../composables/useFileUpload'
import { apiFetch } from '../utils/request'

const emit = defineEmits(['submit-task', 'open-settings', 'project-changed'])

const chatStore = useChatStore()
const agentStore = useAgentStore()
const configStore = useConfigStore()
const statsStore = useStatsStore()
const providerStore = useProviderStore()
const projectStore = useProjectStore()
const sessionStore = useSessionStore()
const checkpointStore = useCheckpointStore()
const { attachedFiles, fileInputRef, uploadError, triggerSelect, onFileSelected, removeFile, clearFiles, formatFileSize, readFilesAsBase64 } = useFileUpload()

/**
 * Group consecutive thinking + tool messages into step-groups.
 * Other messages (user/agent/error/streaming) remain as single items.
 */
const groupedMessages = computed(() => {
  const groups = []
  const msgs = chatStore.messages
  let i = 0
  while (i < msgs.length) {
    const msg = msgs[i]
    if (msg.role === 'thinking' || msg.role === 'thinking_done' || msg.role === 'tool') {
      const group = { type: 'step-group', thinking: null, tools: [] }
      while (i < msgs.length) {
        const cur = msgs[i]
        if (cur.role === 'thinking' || cur.role === 'thinking_done') {
          // New thinking after tools -> split into a new group
          if (group.tools.length > 0) break
          group.thinking = cur
        } else if (cur.role === 'tool') {
          group.tools.push(cur)
        } else {
          break
        }
        i++
      }
      groups.push(group)
    } else if (msg.role === 'commentary') {
      groups.push({ type: 'commentary', msg })
      i++
    } else {
      groups.push({ type: 'single', msg })
      i++
    }
  }
  return groups
})

const messagesRef = ref(null)
const scrollAnchor = ref(null)
const inputRef = ref(null)
const inputText = ref('')
const copiedId = ref(null)

// Slash-command autocomplete
const showSlashMenu = ref(false)
const slashFilter = ref('')
const slashIndex = ref(0)
const slashSkills = ref([])  // Array<{name, description}>
const showScrollBtn = ref(false)
const showShortcuts = ref(false)

// Fetch skills list for slash autocomplete
async function fetchSlashSkills() {
  try {
    const res = await fetch('/api/skills')
    const data = await res.json()
    slashSkills.value = (data.skills || []).map(s => ({ name: s.name, description: s.description || '' }))
  } catch (e) {
    slashSkills.value = []
  }
}
// Skills are fetched on-demand when slash menu opens (see detectSlash)

const filteredSlashSkills = computed(() => {
  if (!slashFilter.value) return slashSkills.value
  const q = slashFilter.value.toLowerCase()
  return slashSkills.value.filter(s =>
    s.name.toLowerCase().includes(q) || s.description.toLowerCase().includes(q)
  )
})

function detectSlash() {
  const text = inputText.value
  const cursor = inputRef.value?.selectionStart ?? text.length
  const beforeCursor = text.slice(0, cursor)
  const match = beforeCursor.match(/(?:^|\s)\/([^\s]*)$/)
  if (match) {
    slashFilter.value = match[1]
    slashIndex.value = 0
    // Re-fetch skills when menu first opens (not on every keystroke)
    if (!showSlashMenu.value) {
      fetchSlashSkills().then(() => {
        showSlashMenu.value = true
      })
    }
  } else {
    showSlashMenu.value = false
    slashFilter.value = ''
    slashIndex.value = 0
  }
}

// Close slash menu on blur (delayed so click on menu item fires first)
function onTextareaBlur() {
  setTimeout(() => {
    showSlashMenu.value = false
  }, 150)
}

// Watch inputText to detect slash (fires after v-model updates)
watch(inputText, () => {
  detectSlash()
})

// Auto-dismiss upload error toast after 4 seconds
watch(uploadError, (val) => {
  if (val) {
    const timer = setTimeout(() => { uploadError.value = '' }, 4000)
    // Store timer on the ref so it can be cleared if needed
    uploadError._timer = timer
  }
})

function applySlash(skill) {
  const name = skill.name || skill
  const text = inputText.value
  const cursor = inputRef.value?.selectionStart ?? text.length
  const beforeCursor = text.slice(0, cursor)
  const afterCursor = text.slice(cursor)
  // Replace "/filter" with "/name " (keeping the slash)
  const replaced = beforeCursor.replace(/(\/[^\s]*)$/, '/' + name)
  inputText.value = replaced + ' ' + afterCursor
  showSlashMenu.value = false
  slashFilter.value = ''
  slashIndex.value = 0
  // Refocus and move cursor after the inserted name + space
  nextTick(() => {
    const el = inputRef.value
    if (el) {
      const pos = replaced.length + 1
      el.focus()
      el.setSelectionRange(pos, pos)
    }
  })
}

// Model selector
const showModelMenu = ref(false)
const modelDropdownRef = ref(null)

const availableModels = computed(() => {
  const items = []
  for (const p of providerStore.providers) {
    // Only include models from enabled providers
    if (p.enabled !== false && p.models?.length) {
      for (const m of p.models) {
        items.push({ providerId: p.id, providerName: p.name, model: m })
      }
    }
  }
  return items
})

// Deduplicated model list (by model name, keep first occurrence's provider)
const uniqueModels = computed(() => {
  const seen = new Set()
  const result = []
  for (const item of availableModels.value) {
    const key = item.model.toLowerCase()
    if (!seen.has(key)) {
      seen.add(key)
      result.push(item)
    }
  }
  result.sort((a, b) => a.model.toLowerCase().localeCompare(b.model.toLowerCase()))
  return result
})

function isModelSelected(m) {
  return m.model.toLowerCase() === (configStore.model || '').toLowerCase() && m.providerId === providerStore.activeId
}

// Only show model name if it's actually available (provider enabled)
const displayModel = computed(() => {
  const current = configStore.model
  if (!current) return ''
  const lower = current.toLowerCase()
  return availableModels.value.some(m => m.model.toLowerCase() === lower) ? current : ''
})

async function selectModel(item) {
  showModelMenu.value = false
  // setActive on backend: switches provider and sets model
  const ok = await providerStore.setActive(item.providerId, item.model)
  console.log('[ChatPanel] selectModel:', item.model, 'providerId:', item.providerId, 'ok:', ok, 'activeId:', providerStore.activeId)
  // Always refresh config from backend
  await configStore.fetchConfig()
  console.log('[ChatPanel] after fetchConfig, model:', configStore.model)
}

// Project selector
const showProjMenu = ref(false)
const projDropdownRef = ref(null)
const currentProject = ref(null)
const showProjBrowser = ref(false)
const showProjCreate = ref(false)
const projBrowseData = ref({ current: '', parent: null, dirs: [] })
const projSelectedPath = ref('')
const projSearchQuery = ref('')
const projCreateParent = ref('')
const projCreateName = ref('')

// Sync local currentProject with projectStore (e.g. when SessionList switches project)
watch(() => projectStore.currentProject, (val) => {
  currentProject.value = val || null
}, { immediate: true })

const projectLabel = computed(() => {
  if (!currentProject.value) return '选择项目'
  const parts = currentProject.value.replace(/\\/g, '/').split('/')
  return parts[parts.length - 1] || currentProject.value
})

function toggleProjMenu() {
  showProjMenu.value = !showProjMenu.value
}

/** Quick-switch to a recent project by path (from dropdown) */
function shortPath(p) {
  if (!p) return ''
  const parts = p.replace(/\\/g, '/').split('/')
  return parts.length > 2 ? '...' + parts.slice(-2).join('/') : p
}

async function fetchProjDirs(path = '') {
  try {
    const url = path ? `/api/browse?path=${encodeURIComponent(path)}` : '/api/browse'
    const res = await fetch(url)
    const data = await res.json()
    projBrowseData.value = data
    projSelectedPath.value = data.current === 'drives' ? '' : data.current
    projSearchQuery.value = ''
  } catch (e) {
    console.error('[ChatPanel] browse failed:', e)
  }
}

async function openProjBrowser() {
  showProjMenu.value = false
  showProjBrowser.value = true
  fetchProjDirs()
}

async function openProjCreate() {
  showProjMenu.value = false
  showProjCreate.value = true
  projCreateParent.value = projBrowseData.value.current || ''
  projCreateName.value = ''
}

async function confirmProjSelect() {
  if (!projSelectedPath.value) return
  const path = projSelectedPath.value
  const prevProject = currentProject.value
  currentProject.value = path
  showProjBrowser.value = false
  try {
    const res = await fetch('/api/project', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path })
    })
    const data = await res.json()
    // Sync projectStore.activeId so session gets associated correctly
    if (data.project_id) {
      projectStore.activeId = data.project_id
      await projectStore.fetchProjects()
    }
    // When project changes, load latest session or create new one
    if (prevProject !== path) {
      const pid = data.project_id || projectStore.activeId
      // Try to load the most recent session for this project
      const existing = await sessionStore.fetchSessions('active', pid)
      if (existing && existing.length > 0) {
        // Load the most recent session (first in sorted list)
        const latest = existing[0]
        const sessionData = await sessionStore.loadSession(latest.id)
        if (sessionData) {
          sessionStore.currentId = latest.id
          chatStore.restoreFromSession(sessionData.history || [])
          if (sessionData.memory) agentStore.updateMemory(sessionData.memory)
          // Sync backend agent session
          await apiFetch(`/api/sessions/${latest.id}/load`, { method: 'POST' })
        }
      } else {
        // No existing sessions — create a fresh one
        await sessionStore.createSession(pid)
        chatStore.clear()
        agentStore.resetMemory()
      }
      agentStore.fetchContext()
      statsStore.reset()
      checkpointStore.clear()
    }
  } catch (e) {
    console.error('[ChatPanel] set project failed:', e)
  }
  agentStore.fetchContext()
}

async function confirmProjCreate() {
  const fullPath = projCreateParent.value.replace(/[/\\]+$/, '') + '\\' + projCreateName.value
  const prevProject = currentProject.value
  try {
    const res = await fetch('/api/project', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: fullPath, create: true })
    })
    const data = await res.json()
    currentProject.value = data.project || fullPath
    if (data.project_id) {
      projectStore.activeId = data.project_id
      await projectStore.fetchProjects()
    }
    showProjCreate.value = false
    // Auto-create new session for the new project
    if (prevProject !== currentProject.value) {
      await sessionStore.createSession(data.project_id || projectStore.activeId)
      chatStore.clear()
      agentStore.resetMemory()
      agentStore.fetchContext()
      statsStore.reset()
      checkpointStore.clear()
      sessionStore.currentId = null
    }
  } catch (e) {
    console.error('[ChatPanel] create failed:', e)
  }
  agentStore.fetchContext()
}

async function clearProject() {
  showProjMenu.value = false
  const prevProject = currentProject.value
  currentProject.value = null
  await fetch('/api/project', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: null })
  })
  projectStore.activeId = null
  // When switching from project to no-project, load latest orphan session or create new
  if (prevProject) {
    const allSessions = await sessionStore.fetchSessions('active')
    const orphanSessions = (allSessions || []).filter(s => !s.project_id)
    if (orphanSessions.length > 0) {
      const latest = orphanSessions[0]
      const sessionData = await sessionStore.loadSession(latest.id)
      if (sessionData) {
        sessionStore.currentId = latest.id
        chatStore.restoreFromSession(sessionData.history || [])
        if (sessionData.memory) agentStore.updateMemory(sessionData.memory)
        // Sync backend agent session
        await apiFetch(`/api/sessions/${latest.id}/load`, { method: 'POST' })
      }
    } else {
      await sessionStore.createSession(null)
      chatStore.clear()
      agentStore.resetMemory()
    }
    agentStore.fetchContext()
    statsStore.reset()
    checkpointStore.clear()
  }
  agentStore.fetchContext()
}

const projFilteredDirs = computed(() => {
  const q = projSearchQuery.value.trim().toLowerCase()
  if (!q) return projBrowseData.value.dirs || []
  return (projBrowseData.value.dirs || []).filter(d => d.name.toLowerCase().includes(q))
})

function onDocClick(e) {
  if (modelDropdownRef.value && !modelDropdownRef.value.contains(e.target)) {
    showModelMenu.value = false
  }
  if (projDropdownRef.value && !projDropdownRef.value.contains(e.target)) {
    showProjMenu.value = false
  }
}

onMounted(async () => {
  await providerStore.fetchProviders()
  // Load current project
  try {
    const res = await fetch('/api/project')
    const data = await res.json()
    if (data.project) {
      currentProject.value = data.project
      projectStore.currentProject = data.project
    }
  } catch {}
  document.addEventListener('click', onDocClick)
  messagesRef.value?.addEventListener('scroll', onMessagesScroll, { passive: true })
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  messagesRef.value?.removeEventListener('scroll', onMessagesScroll)
})

function scrollToBottom() {
  nextTick(() => scrollAnchor.value?.scrollIntoView({ behavior: 'smooth', block: 'end' }))
}

function onMessagesScroll() {
  const el = messagesRef.value
  if (!el) return
  showScrollBtn.value = el.scrollHeight - el.scrollTop - el.clientHeight > 100
}

watch(
  () => chatStore.messages.length,
  () => nextTick(() => scrollAnchor.value?.scrollIntoView({ behavior: 'smooth' }))
)
watch(
  () => chatStore.messages.map(m => m.status),
  () => nextTick(() => scrollAnchor.value?.scrollIntoView({ behavior: 'smooth' })),
  { deep: true }
)
watch(
  () => chatStore.messages
    .filter(m => m.streaming || m.role === 'thinking')
    .map(m => m.content?.length || 0),
  () => nextTick(() => scrollAnchor.value?.scrollIntoView({ behavior: 'smooth' }))
)

async function send() {
  const text = inputText.value.trim()
  if (!text || agentStore.status === 'running') return

  let taskText = text

  // Upload attached files to document system (RAG pipeline)
  if (attachedFiles.value.length) {
    const uploaded = []
    for (const att of attachedFiles.value) {
      try {
        const formData = new FormData()
        formData.append('file', att.file)
        const res = await apiFetch('/api/documents/upload', {
          method: 'POST',
          body: formData,
        })
        const data = await res.json()
        if (data.document) {
          uploaded.push(data.document.filename || att.name)
        }
      } catch (e) {
        console.warn('[ChatPanel] Failed to upload file:', att.name, e)
      }
    }
    if (uploaded.length) {
      const fileList = uploaded.map(f => `- ${f}`).join('\n')
      taskText = `用户上传了以下文档（已入库，请使用 DocSearch 工具检索相关内容）：\n${fileList}\n\n用户任务：${text}`
    }
  }

  chatStore.addMessage('user', text)
  chatStore.messages.push({
    id: Date.now(),
    role: 'thinking',
    content: '',
    immediate: true,
    timestamp: Date.now()
  })
  inputText.value = ''
  clearFiles()
  emit('submit-task', taskText)
}

function onKeydown(e) {
  // Ctrl+/ toggles shortcut panel
  if (e.ctrlKey && e.key === '/') {
    e.preventDefault()
    showShortcuts.value = !showShortcuts.value
    return
  }
  // Esc closes shortcuts
  if (e.key === 'Escape' && showShortcuts.value) {
    showShortcuts.value = false
    return
  }
  // Slash menu navigation
  if (showSlashMenu.value && filteredSlashSkills.value.length > 0) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      slashIndex.value = Math.min(slashIndex.value + 1, filteredSlashSkills.value.length - 1)
      return
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault()
      slashIndex.value = Math.max(slashIndex.value - 1, 0)
      return
    }
    if (e.key === 'Enter' || e.key === 'Tab') {
      e.preventDefault()
      applySlash(filteredSlashSkills.value[slashIndex.value])
      return
    }
    if (e.key === 'Escape') {
      e.preventDefault()
      showSlashMenu.value = false
      return
    }
  }

  // Esc stops agent when running
  if (e.key === 'Escape' && agentStore.status === 'running') {
    e.preventDefault()
    stopAgent()
    return
  }

  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

function toggleThinking(msg) {
  msg._expanded = !msg._expanded
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    copiedId.value = text.length  // simple marker
    setTimeout(() => { copiedId.value = null }, 2000)
  } catch {
    // Fallback
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
    copiedId.value = text.length
    setTimeout(() => { copiedId.value = null }, 2000)
  }
}

function editMessage(msg) {
  inputText.value = msg.content
  nextTick(() => {
    inputRef.value?.focus()
    inputRef.value?.setSelectionRange(msg.content.length, msg.content.length)
  })
}

function onFileDrop(e) {
  const files = e.dataTransfer?.files
  if (!files || !files.length) return
  // Prefer file path from data transfer (works on most desktop apps)
  const path = files[0].path || files[0].name
  if (inputText.value) {
    inputText.value += '\n' + path
  } else {
    inputText.value = path
  }
  inputRef.value?.focus()
}

async function stopAgent() {
  try {
    await fetch('/api/stop', { method: 'POST' })
  } catch (e) {
    console.error('Stop failed:', e)
  }
}

function hasFoldMarkers(content) {
  return content.includes('<<<原始报错>>>')
}
function errorSummary(content) {
  const idx = content.indexOf('<<<原始报错>>>')
  return idx > 0 ? content.slice(0, idx).trim() : content
}
function errorRaw(content) {
  const start = content.indexOf('<<<原始报错>>>')
  const end = content.indexOf('<<<原始报错结束>>>')
  if (start < 0) return content
  const actualStart = start + '<<<原始报错>>>'.length
  if (end > actualStart) return content.slice(actualStart, end).trim()
  return content.slice(actualStart).trim()
}

function getDuration(msg, idx) {
  if (!msg.timestamp) return null
  for (let i = idx - 1; i >= 0; i--) {
    const prev = chatStore.messages[i]
    if (prev.role === 'user' && prev.timestamp) {
      const ms = msg.timestamp - prev.timestamp
      if (ms < 0) return null
      if (ms < 1000) return `${ms}ms`
      if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
      return `${Math.floor(ms / 60000)}m ${Math.round((ms % 60000) / 1000)}s`
    }
  }
  return null
}

function toolIcon(name) {
  const icons = {
    Glob: '🔍', Read: '📄', Grep: '🔎',
    ListDir: '📂', MkDir: '📁',
    WebSearch: '🌐', WebFetch: '📥',
    Bash: '⌨', Write: '✏', Edit: '✂',
    TodoWrite: '📋', GitDiff: '📊', Agent: '🤖',
  }
  return icons[name] || '⚙'
}

function activityText(msg) {
  const name = msg.name || ''
  const args = msg.args || {}
  switch (name) {
    case 'Read': return `读取 ${args.file_path || ''}`
    case 'Write': return `写入 ${args.file_path || ''}`
    case 'Edit': return `编辑 ${args.file_path || ''}`
    case 'Bash': return `执行 ${(args.command || '').slice(0, 40)}`
    case 'Glob': return `搜索文件 ${args.pattern || ''}`
    case 'ListDir': return `浏览 ${args.path || '.'}`
    case 'MkDir': return `创建目录 ${args.dir_path || ''}`
    case 'Grep': return `搜索内容 "${(args.pattern || '').slice(0, 30)}"`
    case 'WebSearch': return `搜索 ${(args.query || '').slice(0, 30)}`
    case 'WebFetch': return `抓取 ${args.url || ''}`
    case 'GitDiff': return '查看 Git 变更'
    case 'TodoWrite': return '更新计划'
    case 'Agent': return `子任务: ${(args.description || '').slice(0, 30)}`
    default: return name
  }
}
</script>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: radial-gradient(ellipse at 50% 30%, #ece7dc 0%, #ddd8c8 70%, #d5cfbe 100%);
}

/* ===========================================
   EMPTY HERO — centered card with everything
   =========================================== */
.empty-hero {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding-top: 80px;
  padding-bottom: 40px;
}

.hero-card {
  width: 620px;
  max-width: 90%;
  background: var(--paper-warm);
  border: 1.5px solid var(--ink-wash);
  border-radius: 6px;
  padding: 24px 36px;
  box-shadow: 0 2px 16px rgba(0, 0, 0, 0.06);
}

.hero-logo {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  margin-bottom: 24px;
}

.empty-seal {
  width: 52px;
  height: 52px;
  background: var(--seal-red);
  color: var(--paper-white);
  font-size: 26px;
  font-family: var(--font-serif);
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 3px;
  transform: rotate(-3deg);
  box-shadow: 2px 2px 8px rgba(196, 70, 58, 0.25);
}

.empty-title {
  font-size: 17px;
  font-weight: 600;
  color: var(--ink-medium);
  font-family: var(--font-serif);
  letter-spacing: 2px;
}

.hero-inner {
  position: relative;
  width: 100%;
  background: rgba(240, 235, 224, 0.6);
  border: none;
  border-bottom: 1.5px solid var(--ink-wash);
  border-radius: 0;
  padding: 16px 16px 12px;
  transition: border-color 0.2s, box-shadow 0.2s;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.hero-inner:focus-within {
  border-bottom-width: 2.5px;
  box-shadow: 0 2px 8px rgba(43, 43, 43, 0.06);
}

/* ---- Slash command menu ---- */
.slash-menu {
  position: absolute;
  left: 16px;
  right: 16px;
  top: 100%;
  margin-top: 2px;
  background: var(--paper-white);
  border: 1px solid var(--ink-wash);
  border-radius: 4px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.08);
  max-height: 180px;
  overflow-y: auto;
  z-index: 100;
}

.slash-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 12px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.1s;
}

.slash-item:hover,
.slash-item.active {
  background: var(--paper-aged);
}

.slash-icon {
  color: var(--ink-light);
  font-weight: 600;
  font-family: var(--font-mono);
  margin-top: 1px;
  flex-shrink: 0;
}

.slash-text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.slash-name {
  color: var(--ink-dark);
  font-family: var(--font-mono);
}

.slash-desc {
  color: var(--ink-light);
  font-size: 10px;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.hero-input {
  width: 100%;
  background: transparent;
  border: none;
  padding: 0;
  color: var(--ink-black);
  font-size: 14px;
  font-family: var(--font-sans);
  resize: none;
  min-height: 48px;
  max-height: 120px;
  outline: none;
  line-height: 1.7;
}

.hero-input::placeholder {
  color: var(--ink-wash);
}

.hero-input:disabled {
  opacity: 0.5;
}

.hero-bottom {
  display: flex;
  align-items: center;
}

.hero-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  justify-content: flex-start;
}

.hero-spacer { flex: 1; }

.hero-btn-group {
  display: flex;
  align-items: center;
  gap: 8px;
}

.hero-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* Uniform dropdowns */
.hero-dropdown {
  position: relative;
  display: inline-flex;
}

.hero-dropdown-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: transparent;
  color: var(--ink-medium);
  cursor: pointer;
  white-space: nowrap;
  max-width: 200px;
  font-size: 12px;
  transition: all 0.15s;
}

.hero-dropdown-btn:hover {
  border-color: var(--ink-wash);
  color: var(--ink-dark);
}

.hero-dropdown-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hero-dropdown-arrow {
  font-size: 8px;
  flex-shrink: 0;
  color: var(--ink-light);
  transition: transform 0.15s;
}

.hero-dropdown-arrow.open {
  transform: rotate(180deg);
}

/* Dropdown menu */
.dd-menu {
  position: absolute;
  top: 100%;
  margin-top: 4px;
  left: 0;
  min-width: 220px;
  max-height: 260px;
  overflow-y: auto;
  background: var(--paper-warm);
  border: 1px solid var(--ink-wash);
  border-radius: 2px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
  z-index: 120;
}

.dd-item {
  padding: 8px 14px;
  font-size: 13px;
  color: var(--ink-dark);
  cursor: pointer;
  transition: background 0.1s;
}

.dd-item:hover { background: var(--paper-aged); }

/* Section title in dropdown (e.g. "最近项目") */
.dd-section-title {
  padding: 4px 14px;
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--ink-light);
  font-weight: 600;
  cursor: default;
  user-select: none;
}

/* Recent project item: icon + name + path */
.dd-recent-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
}

.dd-recent-icon {
  font-size: 12px;
  flex-shrink: 0;
  opacity: 0.6;
}

.dd-recent-name {
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  min-width: 0;
}

.dd-recent-path {
  font-size: 10px;
  color: var(--ink-light);
  opacity: 0.6;
  white-space: nowrap;
  flex-shrink: 0;
  font-family: var(--font-mono);
}

.dd-item.selected {
  color: var(--mountain-blue);
  font-weight: 600;
  background: rgba(90, 122, 138, 0.06);
}

.dd-divider { border-top: 1px solid var(--ink-faint); }

.dd-empty {
  padding: 12px;
  text-align: center;
  font-size: 12px;
  color: var(--ink-light);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.dd-empty-link {
  color: var(--mountain-blue);
  cursor: pointer;
  font-size: 11px;
  text-decoration: underline;
}
.dd-empty-link:hover { color: var(--ink-dark); }

.dd-add-model {
  color: var(--mountain-blue);
  font-weight: 500;
  text-align: center;
}
.dd-add-model:hover {
  background: rgba(90, 122, 138, 0.1);
}

.dd-foot {
  padding: 6px 14px;
  font-size: 11px;
  color: var(--ink-light);
  border-top: 1px solid var(--ink-faint);
  font-family: var(--font-mono);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Modal shared */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(26, 26, 26, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
}

.modal-box {
  background: var(--paper-warm);
  border: 1px solid var(--ink-wash);
  border-radius: 4px;
  width: 520px;
  max-height: 480px;
  display: flex;
  flex-direction: column;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.18);
}

.modal-large { width: 680px; max-height: 620px; }
.modal-small { width: 400px; max-height: none; }

.modal-enter-active { transition: opacity 0.2s ease; }
.modal-enter-active .modal-box { transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.2s ease; }
.modal-leave-active { transition: opacity 0.15s ease; }
.modal-leave-active .modal-box { transition: transform 0.15s ease, opacity 0.15s ease; }
.modal-enter-from { opacity: 0; }
.modal-enter-from .modal-box { transform: scale(0.95) translateY(10px); opacity: 0; }
.modal-leave-to { opacity: 0; }
.modal-leave-to .modal-box { transform: scale(0.97); opacity: 0; }

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--ink-faint);
}

.modal-title { font-size: 14px; font-weight: 600; color: var(--ink-dark); font-family: var(--font-serif); }

.modal-close {
  background: none; border: none;
  font-size: 20px; color: var(--ink-light);
  cursor: pointer; padding: 0 4px;
  transition: color 0.15s;
}
.modal-close:hover { color: var(--ink-dark); }

.path-bar {
  display: flex; align-items: center; gap: 8px;
  padding: 10px 18px; border-bottom: 1px solid var(--ink-faint);
}

.nav-btn {
  width: 28px; height: 28px;
  border: 1px solid var(--ink-faint); border-radius: 2px;
  background: var(--paper-white); font-size: 14px;
  cursor: pointer; display: flex; align-items: center; justify-content: center;
  color: var(--ink-medium); transition: all 0.15s;
}
.nav-btn:hover:not(:disabled) { border-color: var(--ink-wash); background: var(--paper-aged); }
.nav-btn:disabled { opacity: 0.3; cursor: not-allowed; }

.path-text {
  font-size: 12px; font-family: var(--font-mono);
  color: var(--ink-medium); white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; flex: 1;
}

.search-bar {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 18px; border-bottom: 1px solid var(--ink-faint);
}

.search-icon { font-size: 16px; color: var(--ink-light); }
.search-input {
  flex: 1; border: none; background: transparent;
  font-size: 13px; color: var(--ink-black);
  outline: none; font-family: var(--font-sans);
}
.search-input::placeholder { color: var(--ink-wash); }
.search-clear { cursor: pointer; font-size: 16px; color: var(--ink-light); }
.search-count { font-size: 11px; color: var(--ink-light); font-family: var(--font-mono); white-space: nowrap; }

.dir-list {
  flex: 1; overflow-y: auto; padding: 6px 0;
  min-height: 0; max-height: 350px;
}

.dir-item {
  display: flex; align-items: center; gap: 8px;
  padding: 7px 18px; cursor: pointer;
  transition: background 0.1s;
}
.dir-item:hover { background: var(--paper-aged); }
.dir-item.selected { background: rgba(90, 122, 138, 0.08); color: var(--mountain-blue); }
.dir-mark { color: var(--ink-light); font-size: 14px; }
.dir-name { font-size: 13px; color: var(--ink-dark); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dir-empty { padding: 30px; text-align: center; color: var(--ink-light); font-size: 13px; }

.modal-footer {
  display: flex; align-items: center; justify-content: flex-end; gap: 8px;
  padding: 12px 18px; border-top: 1px solid var(--ink-faint);
}

.btn-secondary {
  padding: 5px 16px; border: 1px solid var(--ink-faint); border-radius: 2px;
  background: transparent; color: var(--ink-medium);
  font-size: 12px; cursor: pointer; transition: all 0.15s;
}
.btn-secondary:hover { border-color: var(--ink-wash); color: var(--ink-dark); }

.btn-primary {
  padding: 5px 16px; border: none; border-radius: 2px;
  background: var(--seal-red); color: #fff;
  font-size: 12px; cursor: pointer; transition: all 0.15s;
}
.btn-primary:hover:not(:disabled) { background: #a83a30; }
.btn-primary:disabled { opacity: 0.4; cursor: not-allowed; }

.create-body {
  display: flex; flex-direction: column; gap: 6px;
  padding: 18px;
}

.create-body label {
  font-size: 12px; color: var(--ink-medium);
  font-weight: 500; margin-top: 4px;
}

.text-input {
  padding: 6px 10px; border: 1px solid var(--ink-faint); border-radius: 2px;
  background: var(--paper-white); font-size: 13px; color: var(--ink-black);
  outline: none; font-family: var(--font-sans);
}
.text-input:focus { border-color: var(--ink-wash); }

/* ---- Messages ---- */
.messages-area {
  flex: 1;
  overflow-y: auto;
  padding: 24px 16px;
  position: relative;
  scroll-behavior: smooth;
}

.messages-inner {
  max-width: 880px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

/* ---- Message rows ---- */
.message { display: flex; align-items: flex-start; }
.user-message { justify-content: flex-end; }
.agent-message { justify-content: flex-start; }

.user-bubble {
  max-width: 70%;
  padding: 10px 16px;
  border-radius: 18px 18px 4px 18px;
  background: #3a3a3a;
  color: #fff;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  cursor: pointer;
  transition: opacity 0.15s;
}
.user-bubble:hover { opacity: 0.85; }

.user-bubble .bubble-text {
  color: #fff;
  font-size: 14px;
  line-height: 1.6;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: var(--font-sans);
}

.agent-bubble {
  max-width: 70%;
  min-width: 60px;
  padding: 14px 18px 8px;
  border-radius: 6px 18px 18px 18px;
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  position: relative;
  box-shadow: 0 1px 3px rgba(0,0,0,0.03);
  transition: box-shadow 0.2s;
}
.agent-bubble:hover {
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}

.agent-bubble .bubble-text {
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 14px;
  line-height: 1.7;
  margin: 0;
  color: var(--ink-black);
  font-family: var(--font-sans);
}

.bubble-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 6px;
  padding-top: 4px;
  min-height: 20px;
}

.reply-duration {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
}

.copy-btn {
  background: none; border: none;
  color: var(--ink-wash); font-size: 15px;
  cursor: pointer; padding: 2px 4px; border-radius: 2px;
  transition: all 0.15s; line-height: 1;
}
.copy-btn:hover { color: var(--mountain-blue); background: var(--mountain-blue-light); }

/* ---- Compact tool call (running state) ---- */
.tool-call {
  width: 100%;
  border-radius: 6px;
  overflow: hidden;
  background: rgba(90, 122, 138, 0.03);
  border: 1px solid rgba(90, 122, 138, 0.08);
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  font-size: 12px;
  line-height: 1.4;
  min-height: 28px;
}

.tool-call-running {
  cursor: default;
}

.tool-call .tool-icon {
  font-size: 13px;
  flex-shrink: 0;
  opacity: 0.7;
}

.tool-call .tool-name {
  font-weight: 600;
  color: var(--ink-medium, #666);
  font-size: 12px;
  flex-shrink: 0;
}

.tool-call .tool-status-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 8px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-family: var(--font-sans, sans-serif);
}

.tool-call .tool-status-badge.running {
  background: rgba(184, 134, 11, 0.1);
  color: #b8860b;
}

.tool-call .spinner {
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


/* ---- Streaming bubble ---- */
.streaming-bubble { border-color: var(--mountain-blue); border-left: 2px solid var(--mountain-blue); }

/* ---- Commentary line ---- */
.commentary-line {
  display: flex;
  align-items: center;
  padding: 2px 0;
  opacity: 0.55;
}
.commentary-text {
  font-size: 11px;
  color: var(--ink-light, #999);
  font-style: italic;
  font-family: var(--font-sans);
}

.streaming-cursor {
  display: inline-block; width: 2px; height: 1em;
  background: var(--mountain-blue); margin-left: 2px; vertical-align: text-bottom;
  animation: cursor-blink 1s ease-in-out infinite;
  border-radius: 1px;
}

@keyframes cursor-blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.2; } }

/* ---- Error bubble ---- */
.error-bubble {
  padding: 10px 16px; border-radius: 4px;
  border: 1px solid var(--seal-red); background: var(--seal-red-light); max-width: 80%;
}

.error-summary {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
  margin-bottom: 8px;
}
.error-details {
  margin-top: 6px;
  border-top: 1px solid rgba(180,60,60,0.2);
  padding-top: 6px;
}
.error-toggle {
  cursor: pointer;
  color: var(--seal-red);
  font-size: 12px;
  font-weight: 500;
  user-select: none;
}
.error-toggle:hover {
  text-decoration: underline;
}
.error-raw {
  margin-top: 6px;
  padding: 8px 10px;
  background: rgba(0,0,0,0.04);
  border-radius: 3px;
  font-size: 11px;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 200px;
  overflow-y: auto;
  color: var(--ink-light);
}

.error-bubble .bubble-text {
  white-space: pre-wrap; word-break: break-word;
  font-size: 13px; line-height: 1.6; margin: 0;
  color: var(--seal-red); font-family: var(--font-sans);
}

/* ---- Input area (normal state) ---- */
.input-area { padding: 12px 16px 20px; }
.input-inner { max-width: 880px; margin: 0 auto; }

.input-card {
  position: relative;
  background: rgba(240, 235, 224, 0.6);
  border: none;
  border-bottom: 1.5px solid var(--ink-wash);
  border-radius: 0;
  padding: 14px 16px 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.input-card:focus-within {
  border-bottom-width: 2.5px;
  box-shadow: 0 2px 8px rgba(43, 43, 43, 0.06);
}

.chat-input {
  width: 100%; background: transparent; border: none; padding: 0;
  color: var(--ink-black); font-size: 14px; font-family: var(--font-sans);
  resize: none; min-height: 40px; max-height: 120px;
  outline: none; line-height: 1.6;
}

.chat-input::placeholder { color: var(--ink-wash); }
.chat-input:disabled { opacity: 0.5; }

.input-bottom { display: flex; align-items: center; justify-content: space-between; }

.input-spacer { flex: 1; }

/* ---- Shared: model selector & send button ---- */
.model-selector { position: relative; }

.model-tag {
  font-size: 13px; color: var(--ink-medium); font-family: var(--font-sans);
  padding: 0; background: transparent; border-radius: 0;
}

.model-tag-btn {
  border: none; background: transparent; cursor: pointer; display: flex; align-items: center; gap: 4px;
  transition: all 0.15s; padding: 4px 8px; border-radius: 4px;
}

.model-tag-btn:hover { color: var(--ink-dark); background: rgba(0,0,0,0.04); }

.model-tag-text { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.model-tag-arrow { font-size: 10px; transition: transform 0.2s; margin-left: 2px; }
.model-tag-arrow.open { transform: rotate(180deg); }

.model-menu {
  position: absolute; bottom: 100%; left: 0; margin-bottom: 6px;
  min-width: 180px; max-height: 260px; overflow-y: auto;
  background: var(--paper-white); border: 1px solid var(--ink-wash);
  border-radius: 4px; box-shadow: 0 4px 16px rgba(0, 0, 0, 0.1); z-index: 100;
}

.model-menu-item {
  padding: 6px 12px; font-size: 12px;
  color: var(--ink-medium); cursor: pointer; transition: background 0.1s;
  display: flex; align-items: center; gap: 8px;
}
.model-menu-name { font-family: var(--font-mono); flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.model-menu-provider { font-size: 10px; color: var(--ink-light); opacity: 0.5; flex-shrink: 0; }
.model-menu-check { color: var(--jade-green); font-weight: 700; flex-shrink: 0; }

.model-menu-item:hover { background: var(--paper-warm); }
.model-menu-item.selected { color: var(--mountain-blue); font-weight: 600; background: rgba(90, 122, 138, 0.06); }
.model-menu-empty {
  padding: 16px 12px;
  font-size: 12px;
  color: var(--ink-light);
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.model-menu-link {
  color: var(--mountain-blue);
  cursor: pointer;
  font-size: 11px;
  text-decoration: underline;
}
.model-menu-link:hover { color: var(--ink-dark); }

.send-btn {
  width: 32px; height: 32px; border: none; border-radius: 50%;
  background: var(--seal-red); color: var(--paper-white);
  font-size: 16px; font-weight: 700; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  transition: background 0.2s, transform 0.15s;
  padding: 0; line-height: 1; flex-shrink: 0;
  margin-left: auto;
}

.send-btn:disabled { opacity: 0.35; cursor: not-allowed; }

.stop-btn {
  width: 32px; height: 32px;
  border: none;
  border-radius: 6px;
  background: var(--accent-red, #c0392b);
  color: #fff;
  font-size: 14px;
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0;
  transition: background 0.15s;
}
.stop-btn:hover { background: var(--accent-red-dark, #a93226); }

.scroll-bottom-btn {
  position: absolute;
  bottom: 12px; right: 16px;
  width: 32px; height: 32px;
  border-radius: 50%;
  border: 1px solid var(--ink-faint);
  background: var(--paper-white);
  color: var(--ink-medium);
  font-size: 16px;
  cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 1px 4px rgba(0,0,0,0.08);
  transition: background 0.15s, color 0.15s;
  z-index: 5;
}
.scroll-bottom-btn:hover { background: var(--paper-aged); color: var(--ink-dark); }

/* ----- Shortcuts panel ----- */
.shortcuts-overlay {
  position: fixed; inset: 0;
  background: rgba(0,0,0,0.3);
  display: flex; align-items: center; justify-content: center;
  z-index: 100;
}

.shortcuts-modal {
  background: var(--paper-warm);
  border: 1px solid var(--ink-faint);
  border-radius: 8px;
  padding: 20px 24px;
  min-width: 320px;
  max-width: 400px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.12);
}

.shortcuts-modal h3 {
  margin: 0 0 14px;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink-dark);
}

.shortcuts-grid {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.shortcut-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: var(--ink-medium);
}

.shortcut-row kbd {
  display: inline-block;
  padding: 2px 7px;
  font-size: 11px;
  font-family: var(--font-mono, monospace);
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 3px;
  color: var(--ink-dark);
  white-space: nowrap;
}
.send-btn:not(:disabled):hover { background: #a83a30; transform: scale(1.05); box-shadow: 0 0 12px rgba(184, 53, 42, 0.3), 0 0 24px rgba(184, 53, 42, 0.1); }

.send-btn.stop-mode {
  background: var(--accent-red, #c0392b);
  border-radius: 6px;
}
.send-btn.stop-mode:hover {
  background: var(--accent-red-dark, #a93226);
}

.readonly-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(184, 134, 11, 0.12);
  color: var(--accent-orange, #b8860b);
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}
.hero-badge {
  font-size: 11px;
  padding: 2px 8px;
}

.input-actions { display: flex; align-items: center; gap: 8px; flex: 1; }

/* ---- Upload button ---- */
.upload-btn {
  width: 32px; height: 32px; border: none; border-radius: 50%;
  background: rgba(90, 122, 138, 0.12); color: var(--ink-light);
  font-size: 18px; font-weight: 400; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  transition: background 0.2s, transform 0.15s;
  padding: 0; line-height: 1; flex-shrink: 0;
}
.upload-btn:hover {
  background: rgba(90, 122, 138, 0.22);
  transform: scale(1.05);
}

/* ---- File attachment chips ---- */
.file-chips {
  display: flex; flex-wrap: wrap; gap: 6px;
  padding: 4px 0;
}
.file-chip {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 8px 3px 10px;
  background: rgba(90, 122, 138, 0.08);
  border: 1px solid rgba(90, 122, 138, 0.15);
  border-radius: 6px;
  font-size: 12px; color: var(--ink-light);
  max-width: 200px;
}
.file-chip-name {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  flex: 1; min-width: 0;
}
.file-chip-size {
  font-size: 11px; opacity: 0.6; flex-shrink: 0;
}
.file-chip-remove {
  background: none; border: none; cursor: pointer;
  color: var(--ink-light); opacity: 0.5; font-size: 14px;
  padding: 0 2px; line-height: 1; flex-shrink: 0;
  transition: opacity 0.15s;
}
.file-chip-remove:hover { opacity: 1; }

/* ---- Upload error toast ---- */
.upload-toast {
  position: fixed; bottom: 100px; left: 50%; transform: translateX(-50%);
  padding: 10px 20px; border-radius: 8px;
  background: var(--ink-dark); color: var(--paper-white);
  font-size: 13px; white-space: pre-line;
  box-shadow: 0 4px 16px rgba(0,0,0,0.2);
  cursor: pointer; z-index: 1000;
  max-width: 400px; text-align: center;
}
.toast-enter-active, .toast-leave-active { transition: all 0.3s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateX(-50%) translateY(10px); }
</style>
