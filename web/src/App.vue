<template>
  <div class="app-root">
    <!-- Header -->
    <header class="app-header">
      <div class="header-left">
        <button class="toggle-btn" @click="leftOpen = !leftOpen" :title="leftOpen ? '收起侧边栏' : '展开侧边栏'">
          <span class="toggle-box" :class="{ open: leftOpen }"></span>
        </button>
        <div class="seal-logo">码</div>
        <span class="title">墨韵 Coding Agent</span>
      </div>
      <div class="header-right">
        <button class="header-btn settings-btn" @click="showSettings = true" title="设置">⚙</button>
        <button class="toggle-btn" @click="rightOpen = !rightOpen" :title="rightOpen ? '收起面板' : '展开面板'">
          <span class="toggle-box" :class="{ open: rightOpen }"></span>
        </button>
      </div>
    </header>

    <!-- Status bar: shows current agent action -->
    <div v-if="agentStore.status === 'running'" class="status-bar">
      <span class="status-spinner"></span>
      <span class="status-label">Agent 正在执行</span>
      <span v-if="agentStore.currentAction" class="status-action">: {{ toolLabelMap[agentStore.currentAction] || agentStore.currentAction }}</span>
      <span class="status-sep"></span>
      <span class="status-meta">Step {{ statsStore.steps }}</span>
      <span class="status-meta">{{ statsStore.totalTokens() | 0 }} tokens</span>
    </div>

    <!-- Three-column body -->
    <div class="app-body">
      <!-- Left Sidebar -->
      <aside class="left-sidebar" :class="{ collapsed: !leftOpen }">
        <div class="sidebar-inner">
          <button class="new-chat-btn" @click="startNew" title="新对话">
            <span class="btn-icon">+</span>
            <span v-if="leftOpen" class="btn-text">新对话</span>
          </button>

          <div class="sidebar-section" v-if="leftOpen">
            <ProjectList />
          </div>

          <!-- Collapsed icon strip -->
          <div v-if="!leftOpen" class="collapsed-icons">
            <button class="icon-btn" @click="startNew" title="新对话">＋</button>
          </div>
        </div>
      </aside>

      <!-- Center Chat -->
      <main class="chat-main">
        <ChatPanel @submit-task="handleTask" @open-settings="openSettings" @project-changed="startProjectSession" />
      </main>

      <!-- Right Sidebar -->
      <aside class="right-sidebar" :class="{ collapsed: !rightOpen }">
        <div class="sidebar-inner">
          <ContextPanel />
          <hr class="ink-divider" />
          <PlanPanel />
          <hr class="ink-divider" />
          <FilesPanel />
          <hr class="ink-divider" />

          <SkillsPanel />
        </div>
      </aside>
    </div>

    <SettingsPanel v-model="showSettings" :default-tab="settingsTab" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useConfigStore } from './stores/config'
import { useAgentStore } from './stores/agent'
import { useChatStore } from './stores/chat'
import { useStatsStore } from './stores/stats'
import { useProjectStore } from './stores/project'
import { useSessionStore } from './stores/session'
import { useCheckpointStore } from './stores/checkpoint'
import { useProviderStore } from './stores/provider'
import { useWebSocket } from './composables/useWebSocket'
import { waitForBackend, apiFetch } from './utils/request'
import ChatPanel from './components/ChatPanel.vue'
import SettingsPanel from './components/SettingsPanel.vue'
import SkillsPanel from './components/SkillsPanel.vue'
import ProjectList from './components/ProjectList.vue'
import ContextPanel from './components/ContextPanel.vue'
import PlanPanel from './components/PlanPanel.vue'
import FilesPanel from './components/FilesPanel.vue'

const configStore = useConfigStore()
const agentStore = useAgentStore()
const chatStore = useChatStore()
const statsStore = useStatsStore()
const sessionStore = useSessionStore()
const checkpointStore = useCheckpointStore()
const providerStore = useProviderStore()
const { connected: wsConnected, connect: wsConnect } = useWebSocket()

const toolLabelMap = {
  Glob: '搜索文件', Read: '读取文件', Grep: '搜索内容',
  Write: '写入文件', Edit: '编辑文件', Bash: '执行命令',
  WebFetch: '抓取网页', WebSearch: '网络搜索',
  TodoWrite: '更新计划', Agent: '子任务', GitDiff: '查看变更'
}
const showSettings = ref(false)
const settingsTab = ref('appearance')
const leftOpen = ref(true)
const rightOpen = ref(true)

function openSettings(tab) {
  settingsTab.value = tab || 'appearance'
  showSettings.value = true
}

const projectStore = useProjectStore()

onMounted(async () => {
  // WebSocket has its own reconnect logic — connect immediately
  wsConnect()

  // Fire-and-forget: backend retry + parallel data loads
  // The UI renders immediately; data populates as it arrives
  waitForBackend('/api/config', { retries: 10, delay: 300 }).then(() => {
    Promise.allSettled([
      configStore.fetchConfig(),
      agentStore.fetchContext(),
      projectStore.fetchProjects(),
      sessionStore.fetchSessions('active'),
      providerStore.fetchProviders(),
    ])
  }).catch(() => {})
})

async function startNew() {
  // Always create an orphan session (not tied to any project)
  const newId = await sessionStore.createSession(null)
  // Clear project selector to match orphan session
  if (projectStore.activeId) {
    await apiFetch('/api/project', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: null })
    })
    projectStore.activeId = null
    projectStore.currentProject = null
  }
  // Clear chat but keep the new session active in sidebar
  chatStore.clear()
  agentStore.resetMemory()
  agentStore.fetchContext()
  statsStore.reset()
  checkpointStore.clear()
  if (newId) {
    sessionStore.currentId = newId
  }
}

async function startProjectSession() {
  // Project session: create under current active project
  if (!projectStore.activeId) return
  await sessionStore.createSession(projectStore.activeId)
  chatStore.clear()
  agentStore.resetMemory()
  agentStore.fetchContext()
  statsStore.reset()
  checkpointStore.clear()
  sessionStore.currentId = null
}

async function handleTask(task) {
  console.log('[App] handleTask:', task)
  agentStore.setRunning()
  try {
    const res = await apiFetch('/api/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task, projectId: projectStore.activeId, sessionId: sessionStore.currentId })
    })
    const data = await res.json()
    console.log('[App] /api/execute response:', data)
    if (data.status === 'error') {
      const idx = chatStore.messages.findIndex(m => m.immediate)
      if (idx >= 0) chatStore.messages.splice(idx, 1)
      agentStore.setError(data.message)
    }
  } catch (e) {
    console.error('[App] Task submission failed:', e)
    const idx = chatStore.messages.findIndex(m => m.immediate)
    if (idx >= 0) chatStore.messages.splice(idx, 1)
    agentStore.setError('Failed to submit task: ' + e.message)
  }
}
</script>

<style scoped>
.app-root {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-white);
}

/* ---- Header ---- */
/* ---- Status Bar ---- */
.status-bar {
  height: 28px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 16px;
  background: linear-gradient(135deg, #3a3a3a 0%, #4a4a4a 100%);
  color: #fff;
  font-size: 12px;
  font-family: var(--font-sans);
  border-bottom: 1px solid rgba(255,255,255,0.06);
}
.status-spinner {
  width: 12px;
  height: 12px;
  border: 2px solid rgba(255,255,255,0.3);
  border-top-color: #fff;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }
.status-label {
  font-weight: 600;
}
.status-action {
  opacity: 0.85;
}
.status-sep {
  width: 1px;
  height: 14px;
  background: rgba(255,255,255,0.2);
  margin: 0 8px;
}
.status-meta {
  font-size: 11px;
  opacity: 0.6;
  font-family: var(--font-mono);
}

.app-header {
  height: 48px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 12px;
  background: #222222;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.header-left,
.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.toggle-btn {
  background: none;
  border: none;
  color: var(--ink-wash);
  font-size: 14px;
  cursor: pointer;
  padding: 4px 6px;
  border-radius: 3px;
  transition: all 0.2s;
  line-height: 1;
}

.toggle-btn:hover {
  color: var(--paper-warm);
  background: rgba(255, 255, 255, 0.1);
}

.toggle-box {
  display: inline-block;
  width: 10px;
  height: 10px;
  border: 1.5px solid currentColor;
  border-radius: 2px;
  transition: all 0.2s;
  vertical-align: middle;
}
.toggle-box.open {
  background: currentColor;
}

.seal-logo {
  width: 28px;
  height: 28px;
  background: var(--seal-red);
  color: var(--paper-white);
  font-size: 13px;
  font-family: var(--font-serif);
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 2px;
  transform: rotate(-2deg);
  box-shadow: 1px 1px 3px rgba(0, 0, 0, 0.3);
  line-height: 1;
}

.title {
  font-size: 15px;
  font-weight: 600;
  color: var(--paper-warm);
  font-family: var(--font-serif);
  letter-spacing: 2px;
}

.header-btn {
  background: none;
  border: none;
  color: var(--ink-wash);
  font-size: 18px;
  cursor: pointer;
  padding: 4px;
  border-radius: 3px;
  transition: color 0.2s, background 0.2s;
  line-height: 1;
}

.header-btn.settings-btn {
  font-size: 24px;
  padding: 2px 6px;
}

.header-btn:hover {
  color: var(--paper-warm);
  background: rgba(255, 255, 255, 0.08);
}

/* ---- Three-column body ---- */
.app-body {
  flex: 1;
  display: flex;
  overflow: hidden;
}

/* ---- Left Sidebar ---- */
.left-sidebar {
  width: 240px;
  flex-shrink: 0;
  background: #252525;
  border-right: 1px solid rgba(255, 255, 255, 0.04);
  display: flex;
  flex-direction: column;
  transition: width 0.25s ease;
  overflow: hidden;
}

.left-sidebar.collapsed {
  width: 48px;
}

.left-sidebar .sidebar-inner {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 10px;
  gap: 8px;
  overflow-y: auto;
  overflow-x: hidden;
}

.new-chat-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 12px;
  border: 1px dashed rgba(255, 255, 255, 0.15);
  border-radius: 3px;
  background: transparent;
  color: var(--paper-warm);
  font-size: 13px;
  font-family: var(--font-serif);
  cursor: pointer;
  transition: all 0.2s;
  flex-shrink: 0;
}

.new-chat-btn:hover {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.35);
}

.btn-icon {
  font-size: 16px;
  font-weight: 700;
  line-height: 1;
}

.sidebar-divider {
  height: 1px;
  background: rgba(255,255,255,0.06);
  margin: 8px 0;
}
.left-sidebar .sidebar-section {
  flex: 1;
  overflow-y: auto;
  min-height: 0;
}

/* Override panel styles for dark sidebar */
.left-sidebar :deep(.panel-title) {
  color: var(--ink-wash);
  border-bottom-color: rgba(255, 255, 255, 0.1);
}

.left-sidebar :deep(.session-item:hover) {
  background: rgba(255, 255, 255, 0.06);
}

.left-sidebar :deep(.session-item.active) {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--seal-red);
}

.left-sidebar :deep(.session-task) {
  color: var(--paper-aged);
}

.left-sidebar :deep(.session-time) {
  color: var(--ink-light);
}

.left-sidebar :deep(.section-toggle) {
  color: var(--ink-light);
}

/* Collapsed icon strip */
.collapsed-icons {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding-top: 4px;
}

.icon-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.08);
  color: var(--paper-warm);
  font-size: 16px;
  cursor: pointer;
  transition: background 0.2s;
}

.icon-btn:hover {
  background: rgba(255, 255, 255, 0.15);
}

/* ---- Center Chat ---- */
.chat-main {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

/* ---- Right Sidebar ---- */
.right-sidebar {
  width: 210px;
  flex-shrink: 0;
  background: var(--paper-aged);
  border-left: 1px solid var(--ink-faint);
  transition: width 0.25s ease, padding 0.25s ease;
  overflow: hidden;
}

.right-sidebar.collapsed {
  width: 0;
  border-left: none;
}

.right-sidebar .sidebar-inner {
  width: 210px;
  padding: 10px;
  height: 100%;
  overflow-y: auto;
}
</style>
