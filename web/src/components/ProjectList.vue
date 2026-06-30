<template>
  <div class="project-list">
    <!-- Orphan sessions (not tied to any project) -->
    <div v-if="sortedOrphanSessions.length > 0" class="section-header">
      <span class="panel-title">会话</span>
    </div>
    <div v-for="s in sortedOrphanSessions" :key="s.id" class="session-item"
      :class="{ active: sessionStore.currentId === s.id }"
      @click="loadSession(s)"
      @contextmenu.prevent="openSessionMenu(s, $event)"
      @mouseenter="sessionHoverId = s.id"
      @mouseleave="sessionHoverId = null"
    >
      <span v-if="s.pinned" class="pin-icon" title="置顶">📌</span>
      <span class="session-task">{{ s.task || '(无标题)' }}</span>
      <span class="session-time">{{ formatTime(s.modified) }}</span>
      <div v-if="sessionHoverId === s.id && !sessionMenuId" class="session-actions">
        <button class="session-act-btn" @click.stop="archiveSession(s.id)" title="归档">📦</button>
        <button class="session-act-btn danger" @click.stop="trashSession(s.id)" title="删除">🗑</button>
      </div>
    </div>

    <div class="section-header">
      <span class="panel-title">项目</span>
    </div>

    <div v-if="store.projects.length === 0" class="empty-hint">
      <span v-if="!showCreate">暂无项目，在聊天框中选择项目添加</span>
    </div>

    <div
      v-for="proj in store.projects"
      :key="proj.id"
      class="project-group"
    >
      <!-- Project row (click to open, arrow to expand/collapse) -->
      <div
        class="project-item"
        :class="{ active: store.activeId === proj.id, expanded: expandedIds.has(proj.id) }"
        @click="openProject(proj)"
        @contextmenu.prevent="contextId = proj.id"
      >
        <span class="expand-arrow" :class="{ open: expandedIds.has(proj.id) }" @click.stop="toggleExpand(proj.id)">▸</span>
        <div class="project-icon">📁</div>
        <div class="project-info">
          <div class="project-name">{{ proj.name }}</div>
          <div class="project-path">{{ shortPath(proj.path) }}</div>
        </div>
        <button class="project-new-session-btn" @click.stop="newSessionForProject(proj)" title="在此项目下新建会话">✏️</button>
        <button
          v-if="contextId === proj.id || hoverId === proj.id"
          class="project-menu-btn"
          @click.stop="contextId = (contextId === proj.id ? null : proj.id)"
          title="更多"
        >⋯</button>
        <!-- Project context menu -->
        <div v-if="contextId === proj.id" class="context-menu" @click.stop>
          <div class="context-item" @click="openProject(proj); contextId = null">打开项目</div>
          <div class="context-item danger" @click="doTrash(proj); contextId = null">删除</div>
        </div>
      </div>

      <!-- Nested sessions -->
      <div v-if="expandedIds.has(proj.id)" class="session-list">
        <div v-if="sortedProjectSessions[proj.id]?.length === 0" class="session-empty">
          暂无会话
        </div>
        <div
          v-for="s in sortedProjectSessions[proj.id]"
          :key="s.id"
          class="session-item"
          :class="{ active: sessionStore.currentId === s.id }"
          @click="loadSession(s)"
          @contextmenu.prevent="openSessionMenu(s, $event)"
          @mouseenter="sessionHoverId = s.id"
          @mouseleave="sessionHoverId = null"
        >
          <span v-if="s.pinned" class="pin-icon" title="置顶">📌</span>
          <span class="session-task">{{ s.task || '(无标题)' }}</span>
          <span class="session-time">{{ formatTime(s.modified) }}</span>
          <div v-if="sessionHoverId === s.id && !sessionMenuId" class="session-actions">
            <button class="session-act-btn" @click.stop="archiveSession(s.id)" title="归档">📦</button>
            <button class="session-act-btn danger" @click.stop="trashSession(s.id)" title="删除">🗑</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Session context menu (shared for orphan + nested sessions) -->
    <div v-if="sessionMenuId" class="session-context-menu" :style="sessionMenuPos" @click.stop>
      <div class="context-item" @click="startRename">✏️ 重命名</div>
      <div class="context-item" @click="doTogglePin">
        {{ currentSession?.pinned ? '📌 取消置顶' : '📌 置顶' }}
      </div>
      <div class="context-item has-sub" @mouseenter="showGroupSub = true" @mouseleave="showGroupSub = false">
        📁 分组 <span class="sub-arrow">▸</span>
        <div v-if="showGroupSub" class="context-submenu">
          <div v-if="existingGroups.length === 0" class="context-item sub-empty">暂无分组</div>
          <div v-for="g in existingGroups" :key="g" class="context-item"
            :class="{ selected: currentSession?.group === g }"
            @click="doSetGroup(g)">
            {{ g }}
          </div>
          <div class="context-divider"></div>
          <div class="context-item" @click="startNewGroup">+ 新建分组</div>
          <div v-if="currentSession?.group" class="context-item danger" @click="doSetGroup('')">
            清除分组
          </div>
        </div>
      </div>
      <div class="context-item" @click="doExport">📤 导出对话记录</div>
      <div class="context-divider"></div>
      <div class="context-item" @click="doArchive">📦 归档</div>
    </div>

    <!-- Rename inline dialog -->
    <div v-if="showRename" class="rename-overlay" @click.self="showRename = false">
      <div class="rename-box">
        <div class="rename-title">重命名会话</div>
        <input v-model="renameText" class="rename-input" placeholder="输入新标题"
          @keydown.enter="doRename" ref="renameInputRef" />
        <div class="rename-actions">
          <button class="rename-btn primary" @click="doRename" :disabled="!renameText.trim()">确定</button>
          <button class="rename-btn" @click="showRename = false">取消</button>
        </div>
      </div>
    </div>

    <!-- New group inline dialog -->
    <div v-if="showNewGroup" class="rename-overlay" @click.self="showNewGroup = false">
      <div class="rename-box">
        <div class="rename-title">新建分组</div>
        <input v-model="newGroupName" class="rename-input" placeholder="分组名称"
          @keydown.enter="doCreateGroup" ref="groupInputRef" />
        <div class="rename-actions">
          <button class="rename-btn primary" @click="doCreateGroup" :disabled="!newGroupName.trim()">确定</button>
          <button class="rename-btn" @click="showNewGroup = false">取消</button>
        </div>
      </div>
    </div>

    <!-- Create project dialog (inline) -->
    <div v-if="showCreate" class="create-card">
      <input
        v-model="newName"
        class="create-input"
        placeholder="项目名称"
        @keydown.enter="focusPath"
        ref="nameRef"
      />
      <div class="create-path-row">
        <input
          v-model="newPath"
          class="create-input"
          placeholder="项目路径 (如 D:\Projects\my-app)"
          @keydown.enter="doCreate"
          ref="pathRef"
        />
        <button class="browse-btn" @click="browseFolder" title="浏览文件夹">📂</button>
      </div>
      <div class="create-actions">
        <button class="create-btn primary" @click="doCreate" :disabled="!newName.trim() || !newPath.trim()">创建</button>
        <button class="create-btn" @click="showCreate = false">取消</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useProjectStore } from '../stores/project'
import { useSessionStore } from '../stores/session'
import { useChatStore } from '../stores/chat'
import { useAgentStore } from '../stores/agent'
import { useStatsStore } from '../stores/stats'
import { useCheckpointStore } from '../stores/checkpoint'
import { apiFetch } from '../utils/request'

const store = useProjectStore()
const sessionStore = useSessionStore()
const chatStore = useChatStore()
const agentStore = useAgentStore()
const statsStore = useStatsStore()
const checkpointStore = useCheckpointStore()

const showCreate = ref(false)
const newName = ref('')
const newPath = ref('')
const contextId = ref(null)
const hoverId = ref(null)
const sessionHoverId = ref(null)
const nameRef = ref(null)
const pathRef = ref(null)

// Session context menu state
const sessionMenuId = ref(null)
const sessionMenuPos = ref({})
const showGroupSub = ref(false)
const currentSession = ref(null)

// Rename dialog
const showRename = ref(false)
const renameText = ref('')
const renameInputRef = ref(null)

// New group dialog
const showNewGroup = ref(false)
const newGroupName = ref('')
const groupInputRef = ref(null)

// Expanded project IDs (set of project IDs)
const expandedIds = reactive(new Set())
// Sessions grouped by project ID: { [projectId]: [session, ...] }
const projectSessions = reactive({})
// Sessions not tied to any project
const orphanSessions = ref([])

// Filter: hide projects that only have a single empty (untitled) session
const visibleProjects = computed(() =>
  store.projects.filter(p => {
    const sessions = sortedProjectSessions.value[p.id] || []
    if (sessions.length === 0) return false
    // If only one session and it has no title (never used), hide the project
    if (sessions.length === 1 && !sessions[0].task) return false
    return true
  })
)

// Computed: sorted sessions (pinned first)
const sortedOrphanSessions = computed(() => sortSessions(orphanSessions.value.filter(s => s.task)))
const sortedProjectSessions = computed(() => {
  const result = {}
  for (const [pid, sessions] of Object.entries(projectSessions)) {
    result[pid] = sortSessions(sessions.filter(s => s.task))
  }
  return result
})

// Computed: all unique group names from all sessions
const existingGroups = computed(() => {
  const groups = new Set()
  for (const s of orphanSessions.value) {
    if (s.group) groups.add(s.group)
  }
  for (const sessions of Object.values(projectSessions)) {
    for (const s of sessions) {
      if (s.group) groups.add(s.group)
    }
  }
  return [...groups].sort()
})

function sortSessions(sessions) {
  if (!sessions) return []
  return [...sessions].sort((a, b) => {
    // pinned first
    if (a.pinned && !b.pinned) return -1
    if (!a.pinned && b.pinned) return 1
    // then by group (empty group last)
    const ga = a.group || '\uffff'
    const gb = b.group || '\uffff'
    if (ga !== gb) return ga < gb ? -1 : 1
    // then by modified desc
    return b.modified - a.modified
  })
}

onMounted(async () => {
  await store.fetchProjects()
  // Sync: auto-create project records for any project_ids found in sessions
  // but missing from projects.json (e.g. after data loss or manual deletion)
  try {
    const res = await apiFetch('/api/projects/sync', { method: 'POST' })
    if (res.ok) {
      const data = await res.json()
      if (data.synced > 0) {
        await store.fetchProjects()
      }
    }
  } catch (e) {
    console.warn('[ProjectList] sync failed:', e)
  }
  await fetchOrphanSessions()
  document.addEventListener('click', closeContext)
})

// Fetch sessions that have no project_id
let _refreshing = false
async function fetchOrphanSessions() {
  const all = await sessionStore.fetchSessions('active')
  const projectIds = new Set(store.projects.map(p => p.id))
  orphanSessions.value = (all || []).filter(s => !s.project_id || !projectIds.has(s.project_id))
}

// Auto-refresh expanded project sessions AND orphan sessions when active sessions change
watch(() => sessionStore.sessions.length, async () => {
  if (_refreshing) return
  _refreshing = true
  try {
    for (const pid of expandedIds) {
      await loadProjectSessions(pid)
    }
    await fetchOrphanSessions()
  } finally {
    _refreshing = false
  }
})

// Re-sync sidebar when project list changes (e.g. after sync endpoint creates new projects)
watch(() => store.projects.length, async () => {
  if (_refreshing) return
  _refreshing = true
  try {
    for (const pid of expandedIds) {
      await loadProjectSessions(pid)
    }
    await fetchOrphanSessions()
  } finally {
    _refreshing = false
  }
})

onUnmounted(() => {
  document.removeEventListener('click', closeContext)
})

async function newSessionForProject(proj) {
  if (store.activeId !== proj.id) {
    await store.openProject(proj.id)
  }
  const sid = await sessionStore.createSession(proj.id)
  if (sid) {
    chatStore.clear()
    agentStore.resetMemory()
    agentStore.fetchContext()
    statsStore.reset()
    checkpointStore.clear()
    sessionStore.currentId = sid
    expandedIds.add(proj.id)
    await loadProjectSessions(proj.id)
  }
}

function closeContext() {
  contextId.value = null
  sessionMenuId.value = null
  showGroupSub.value = false
}

function focusPath() {
  pathRef.value?.focus()
}

function shortPath(p) {
  if (!p) return ''
  const parts = p.replace(/\\/g, '/').split('/')
  if (parts.length <= 3) return p
  return parts[0] + '/.../' + parts.slice(-2).join('/')
}

function formatTime(ts) {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  const now = new Date()
  const diff = now - d
  if (diff < 60000) return '刚刚'
  if (diff < 3600000) return Math.floor(diff / 60000) + '分钟前'
  if (diff < 86400000) return Math.floor(diff / 3600000) + '小时前'
  return `${d.getMonth() + 1}/${d.getDate()}`
}

async function doCreate() {
  const name = newName.value.trim()
  const pathStr = newPath.value.trim()
  if (!name || !pathStr) return
  try {
    await store.createProject(name, pathStr, true)
    showCreate.value = false
    newName.value = ''
    newPath.value = ''
  } catch (e) {
    alert('创建失败: ' + e.message)
  }
}

function browseFolder() {
  const input = document.createElement('input')
  input.type = 'file'
  input.webkitdirectory = true
  input.directory = true
  input.onchange = (e) => {
    const files = e.target.files
    if (files.length > 0) {
      const fullPath = files[0].webkitRelativePath || files[0].name
      const folder = fullPath.split('/')[0]
      if (folder) {
        newPath.value = newPath.value ? newPath.value.replace(/[^\\]*$/, folder) : folder
      }
    }
  }
  input.click()
}

async function openProject(proj) {
  await store.openProject(proj.id)
  await loadProjectSessions(proj.id)
}

async function doTrash(proj) {
  await store.trashProject(proj.id)
  delete projectSessions[proj.id]
  expandedIds.delete(proj.id)
}

function toggleExpand(projId) {
  if (expandedIds.has(projId)) {
    expandedIds.delete(projId)
  } else {
    expandedIds.add(projId)
    loadProjectSessions(projId)
  }
}

async function loadProjectSessions(projId) {
  const sessions = await sessionStore.fetchSessionsByProject(projId)
  projectSessions[projId] = sessions || []
}

async function loadSession(s) {
  const data = await sessionStore.loadSession(s.id)
  if (!data) return
  chatStore.clear()
  chatStore.restoreFromSession(data.history || [])
  if (data.memory) {
    agentStore.restoreMemory(data.memory)
  }
  if (data.project_id) {
    // Session belongs to a project → switch to it
    const proj = store.projects.find(p => p.id === data.project_id)
    if (proj) {
      // Always open to ensure workspace is synced, even if already active
      await store.openProject(proj.id)
    }
  } else {
    // Orphan session → clear project selector
    if (store.activeId) {
      await apiFetch('/api/project', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: null })
      })
      store.activeId = null
      store.currentProject = null
    }
  }
  // Sync backend agent's session (history/memory) so it matches the UI
  await apiFetch(`/api/sessions/${s.id}/load`, { method: 'POST' })
  agentStore.fetchContext()
  statsStore.reset()
  checkpointStore.clear()
}

async function archiveSession(id) {
  await sessionStore.archiveSession(id)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

async function trashSession(id) {
  await sessionStore.trashSession(id)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

// ---- Session context menu ----

function openSessionMenu(session, event) {
  currentSession.value = session
  sessionMenuId.value = session.id
  showGroupSub.value = false
  // Position menu near click
  const x = Math.min(event.clientX, window.innerWidth - 180)
  const y = Math.min(event.clientY, window.innerHeight - 220)
  sessionMenuPos.value = { left: x + 'px', top: y + 'px', position: 'fixed' }
}

async function doArchive() {
  const id = sessionMenuId.value
  closeContext()
  await sessionStore.archiveSession(id)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

// ---- Rename ----

function startRename() {
  renameText.value = currentSession.value?.task || ''
  showRename.value = true
  sessionMenuId.value = null
  nextTick(() => renameInputRef.value?.focus())
}

async function doRename() {
  const title = renameText.value.trim()
  if (!title) return
  const id = currentSession.value?.id
  showRename.value = false
  await sessionStore.renameSession(id, title)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

// ---- Pin ----

async function doTogglePin() {
  const s = currentSession.value
  const id = s.id
  const newPinned = !s.pinned
  closeContext()
  await sessionStore.togglePin(id, newPinned)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

// ---- Group ----

function startNewGroup() {
  newGroupName.value = ''
  showNewGroup.value = true
  showGroupSub.value = false
  nextTick(() => groupInputRef.value?.focus())
}

async function doCreateGroup() {
  const name = newGroupName.value.trim()
  if (!name) return
  showNewGroup.value = false
  await sessionStore.setGroup(currentSession.value.id, name)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

async function doSetGroup(group) {
  const id = currentSession.value.id
  showGroupSub.value = false
  sessionMenuId.value = null
  await sessionStore.setGroup(id, group)
  for (const pid of expandedIds) {
    await loadProjectSessions(pid)
  }
  await fetchOrphanSessions()
}

// ---- Export ----

async function doExport() {
  const id = sessionMenuId.value
  closeContext()
  await sessionStore.exportSession(id)
}
</script>

<style scoped>
.project-list {
  padding: 0;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 0;
  margin-bottom: 4px;
}

.panel-title {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 1px;
  color: var(--ink-light);
  font-weight: 600;
}

.empty-hint {
  padding: 8px 0;
  font-size: 11px;
  color: var(--ink-light);
  opacity: 0.6;
}

.project-group {
  margin-bottom: 2px;
}

.project-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 8px;
  border-radius: 4px;
  cursor: pointer;
  transition: background 0.12s;
  position: relative;
}
.project-item:hover {
  background: rgba(255,255,255,0.05);
}
.project-item.active {
  background: rgba(255,255,255,0.08);
  border-left: 2px solid var(--seal-red);
  padding-left: 6px;
}

.expand-arrow {
  font-size: 10px;
  color: var(--ink-light);
  opacity: 0.4;
  transition: transform 0.15s;
  flex-shrink: 0;
  width: 12px;
  text-align: center;
}
.expand-arrow.open {
  transform: rotate(90deg);
}

.project-icon {
  font-size: 14px;
  flex-shrink: 0;
  opacity: 0.7;
}

.project-info {
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.project-name {
  font-size: 12px;
  font-weight: 500;
  color: var(--paper-aged);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.project-path {
  font-size: 10px;
  color: var(--ink-light);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  opacity: 0.6;
  margin-top: 1px;
}

.project-new-session-btn {
  background: none;
  border: none;
  color: var(--ink-light);
  font-size: 12px;
  cursor: pointer;
  padding: 2px 4px;
  border-radius: 3px;
  flex-shrink: 0;
  opacity: 0;
  transition: opacity 0.12s;
}
.project-item:hover .project-new-session-btn {
  opacity: 0.5;
}
.project-new-session-btn:hover {
  opacity: 1 !important;
  background: rgba(255,255,255,0.1);
}

.project-menu-btn {
  background: none;
  border: none;
  color: var(--ink-light);
  font-size: 14px;
  cursor: pointer;
  padding: 2px 4px;
  border-radius: 3px;
  opacity: 0;
  transition: opacity 0.12s;
}
.project-item:hover .project-menu-btn {
  opacity: 0.6;
}
.project-menu-btn:hover {
  opacity: 1 !important;
  background: rgba(255,255,255,0.1);
}

/* ---- Context menus ---- */
.context-menu {
  position: absolute;
  right: 4px;
  top: 100%;
  background: var(--ink-dark);
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 4px;
  padding: 4px 0;
  z-index: 10;
  min-width: 100px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.4);
}

.session-context-menu {
  position: fixed;
  background: var(--ink-dark);
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 4px;
  padding: 4px 0;
  z-index: 200;
  min-width: 150px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.4);
}

.context-item {
  padding: 6px 14px;
  font-size: 12px;
  color: var(--paper-aged);
  cursor: pointer;
  white-space: nowrap;
  display: flex;
  align-items: center;
  gap: 6px;
}
.context-item:hover {
  background: rgba(255,255,255,0.08);
}
.context-item.danger {
  color: var(--seal-red);
}
.context-item.selected {
  color: var(--jade-green);
  font-weight: 600;
}
.context-item.sub-empty {
  opacity: 0.4;
  cursor: default;
}
.context-item.sub-empty:hover {
  background: transparent;
}

.context-item.has-sub {
  position: relative;
}

.sub-arrow {
  font-size: 8px;
  margin-left: auto;
  opacity: 0.4;
}

.context-submenu {
  position: absolute;
  left: 100%;
  top: 0;
  background: var(--ink-dark);
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 4px;
  padding: 4px 0;
  min-width: 120px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.4);
  z-index: 201;
}

.context-divider {
  height: 1px;
  background: rgba(255,255,255,0.08);
  margin: 4px 0;
}

/* ---- Nested session list ---- */
.session-list {
  padding-left: 20px;
  margin-top: 2px;
}

.session-empty {
  padding: 4px 8px;
  font-size: 11px;
  color: var(--ink-light);
  opacity: 0.4;
}

.session-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 3px;
  cursor: pointer;
  transition: background 0.12s;
  position: relative;
  font-size: 11px;
}
.session-item:hover {
  background: rgba(255,255,255,0.04);
}
.session-item.active {
  background: rgba(184, 53, 42, 0.08);
}

.pin-icon {
  font-size: 10px;
  flex-shrink: 0;
  opacity: 0.7;
}

.session-task {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--paper-aged);
  opacity: 0.8;
}

.session-time {
  font-size: 10px;
  color: var(--ink-light);
  opacity: 0.4;
  flex-shrink: 0;
}

.session-actions {
  display: flex;
  gap: 2px;
  flex-shrink: 0;
}

.session-act-btn {
  background: none;
  border: none;
  cursor: pointer;
  font-size: 12px;
  padding: 1px 3px;
  border-radius: 3px;
  opacity: 0.5;
  transition: opacity 0.12s;
  line-height: 1;
}
.session-act-btn:hover {
  opacity: 1;
  background: rgba(255,255,255,0.1);
}
.session-act-btn.danger:hover {
  background: rgba(192, 57, 43, 0.2);
}

/* ---- Rename / Group dialog overlay ---- */
.rename-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 300;
}

.rename-box {
  background: var(--paper-warm);
  border: 1px solid var(--ink-wash);
  border-radius: 6px;
  padding: 16px 20px;
  width: 300px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.2);
}

.rename-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-serif);
  margin-bottom: 10px;
}

.rename-input {
  width: 100%;
  padding: 6px 10px;
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 3px;
  color: var(--ink-black);
  font-size: 13px;
  font-family: var(--font-sans);
  outline: none;
  box-sizing: border-box;
}
.rename-input:focus {
  border-color: var(--ink-wash);
}
.rename-input::placeholder {
  color: var(--ink-light);
}

.rename-actions {
  display: flex;
  gap: 6px;
  margin-top: 10px;
  justify-content: flex-end;
}

.rename-btn {
  padding: 4px 14px;
  border: 1px solid var(--ink-faint);
  border-radius: 3px;
  background: transparent;
  color: var(--ink-medium);
  font-size: 12px;
  cursor: pointer;
}
.rename-btn:hover {
  background: rgba(255,255,255,0.08);
}
.rename-btn.primary {
  background: var(--seal-red);
  border-color: var(--seal-red);
  color: #fff;
}
.rename-btn.primary:hover {
  background: #a83a30;
}
.rename-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

/* ---- Create card ---- */
.create-card {
  margin-top: 6px;
  padding: 8px;
  background: rgba(255,255,255,0.04);
  border-radius: 4px;
  border: 1px solid rgba(255,255,255,0.08);
}
.create-input {
  width: 100%;
  padding: 5px 8px;
  background: rgba(0,0,0,0.2);
  border: 1px solid rgba(255,255,255,0.1);
  border-radius: 3px;
  color: var(--paper-aged);
  font-size: 12px;
  font-family: var(--font-sans);
  margin-bottom: 4px;
  box-sizing: border-box;
}
.create-input::placeholder {
  color: var(--ink-light);
}
.create-input:focus {
  outline: none;
  border-color: var(--mountain-blue);
}
.create-path-row {
  display: flex;
  gap: 4px;
}
.create-path-row .create-input {
  flex: 1;
  margin-bottom: 0;
}
.browse-btn {
  width: 28px;
  height: 28px;
  border: 1px solid rgba(255,255,255,0.1);
  border-radius: 3px;
  background: rgba(0,0,0,0.2);
  color: var(--ink-wash);
  font-size: 13px;
  cursor: pointer;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.browse-btn:hover {
  background: rgba(255,255,255,0.08);
}
.create-actions {
  display: flex;
  gap: 4px;
  margin-top: 6px;
  justify-content: flex-end;
}
.create-btn {
  padding: 4px 10px;
  border: 1px solid rgba(255,255,255,0.12);
  border-radius: 3px;
  background: rgba(255,255,255,0.05);
  color: var(--ink-wash);
  font-size: 11px;
  cursor: pointer;
}
.create-btn:hover {
  background: rgba(255,255,255,0.1);
}
.create-btn.primary {
  background: var(--mountain-blue);
  border-color: var(--mountain-blue);
  color: #fff;
}
.create-btn.primary:hover {
  background: var(--mountain-blue);
  opacity: 0.9;
}
.create-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}
</style>
