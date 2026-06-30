<template>
  <div class="session-panel">
    <div class="panel-title">历史会话</div>

    <div v-if="sessionStore.loading" class="session-loading">加载中...</div>

    <div v-else-if="sessionStore.sessions.length === 0" class="session-empty">
      暂无历史会话
    </div>

    <div v-else class="session-list">
      <div
        v-for="s in sessionStore.sessions"
        :key="s.id"
        class="session-item"
        :class="{ active: s.id === sessionStore.currentId }"
        @click="onRestore(s.id)"
      >
        <div class="session-info">
          <div class="session-task" :title="s.task || s.id">
            {{ s.task || shortId(s.id) }}
          </div>
          <div class="session-time">{{ formatTime(s.modified) }}</div>
        </div>
        <div class="session-actions" @click.stop>
          <button class="action-btn" title="归档" @click="onArchive(s.id)">
            <span class="action-icon">📁</span>
          </button>
          <button class="action-btn danger" title="删除" @click="onTrash(s.id)">
            <span class="action-icon">🗑</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Archived section (collapsible) -->
    <div v-if="sessionStore.archived.length > 0" class="section-divider">
      <button class="section-toggle" @click="showArchived = !showArchived">
        <span>{{ showArchived ? '▾' : '▸' }}</span>
        <span>归档 ({{ sessionStore.archived.length }})</span>
      </button>
    </div>
    <div v-if="showArchived && sessionStore.archived.length > 0" class="session-list">
      <div
        v-for="s in sessionStore.archived"
        :key="s.id"
        class="session-item archived"
        @click="onRestore(s.id)"
      >
        <div class="session-info">
          <div class="session-task" :title="s.task || s.id">
            {{ s.task || shortId(s.id) }}
          </div>
          <div class="session-time">{{ formatTime(s.modified) }}</div>
        </div>
        <div class="session-actions" @click.stop>
          <button class="action-btn" title="移到回收站" @click="onTrash(s.id)">
            <span class="action-icon">🗑</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Recycle bin section (collapsible) -->
    <div v-if="sessionStore.trash.length > 0" class="section-divider">
      <button class="section-toggle trash-toggle" @click="showTrash = !showTrash">
        <span>{{ showTrash ? '▾' : '▸' }}</span>
        <span>回收站 ({{ sessionStore.trash.length }})</span>
      </button>
    </div>
    <div v-if="showTrash && sessionStore.trash.length > 0" class="session-list trash-list">
      <div
        v-for="s in sessionStore.trash"
        :key="s.id"
        class="session-item trash"
      >
        <div class="session-info">
          <div class="session-task" :title="s.task || s.id">
            {{ s.task || shortId(s.id) }}
          </div>
          <div class="session-time">{{ formatTime(s.modified) }}</div>
        </div>
        <div class="session-actions" @click.stop>
          <button class="action-btn" title="恢复" @click="onRestoreFromTrash(s.id)">
            <span class="action-icon">↩</span>
          </button>
          <button class="action-btn danger" title="彻底删除" @click="onDelete(s.id)">
            <span class="action-icon">✕</span>
          </button>
        </div>
      </div>
      <button class="empty-trash-btn" @click="onEmptyTrash">清空回收站</button>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useSessionStore } from '../stores/session'
import { useChatStore } from '../stores/chat'
import { useAgentStore } from '../stores/agent'
import { useProjectStore } from '../stores/project'
import { apiFetch } from '../utils/request'

const sessionStore = useSessionStore()
const chatStore = useChatStore()
const agentStore = useAgentStore()
const projectStore = useProjectStore()

const showArchived = ref(false)
const showTrash = ref(false)

onMounted(async () => {
  await sessionStore.fetchAll()
})

async function onRestore(id) {
  const data = await sessionStore.loadSession(id)
  if (!data) return
  // Restore chat messages from history
  chatStore.restoreFromSession(data.history || [])
  // Restore agent memory
  if (data.memory) {
    agentStore.updateMemory(data.memory)
  }
  // Sync project selector to session's project
  if (data.project_id) {
    const proj = projectStore.projects.find(p => p.id === data.project_id)
    if (proj && projectStore.activeId !== proj.id) {
      await projectStore.openProject(proj.id)
    }
  }
  // Sync backend agent's session (history/memory) so it matches the UI
  await apiFetch(`/api/sessions/${id}/load`, { method: 'POST' })
}

async function onArchive(id) {
  await sessionStore.archiveSession(id)
}

async function onTrash(id) {
  await sessionStore.trashSession(id)
}

async function onRestoreFromTrash(id) {
  await sessionStore.restoreSession(id)
}

async function onDelete(id) {
  if (confirm('确定要彻底删除这条会话记录吗？此操作不可撤销。')) {
    await sessionStore.permanentDelete(id)
  }
}

async function onEmptyTrash() {
  if (confirm(`确定要清空回收站吗？共 ${sessionStore.trash.length} 条记录将被彻底删除。`)) {
    await sessionStore.emptyTrash()
  }
}

function shortId(id) {
  return id.length > 16 ? id.slice(0, 16) + '...' : id
}

function formatTime(ts) {
  const d = new Date(ts * 1000)
  const now = new Date()
  const isToday = d.toDateString() === now.toDateString()
  if (isToday) {
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  }
  return d.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })
}
</script>

<style scoped>
.session-panel {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.session-empty,
.session-loading {
  color: var(--ink-light);
  font-size: 12px;
  text-align: center;
  padding: 16px 0;
}

.session-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 3px;
  cursor: pointer;
  transition: background 0.15s;
  border: 1px solid transparent;
}

.session-item:hover {
  background: rgba(255, 255, 255, 0.06);
}

.session-item.active {
  background: rgba(255, 255, 255, 0.1);
  border-color: var(--mountain-blue);
}

.session-item.archived {
  opacity: 0.7;
}

.session-item.trash {
  opacity: 0.5;
  cursor: default;
}

.session-info {
  flex: 1;
  min-width: 0;
}

.session-task {
  font-size: 12px;
  color: var(--paper-aged);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  line-height: 1.4;
}

.session-time {
  font-size: 10px;
  color: var(--ink-light);
  margin-top: 2px;
}

/* ---- Action buttons (show on hover) ---- */
.session-actions {
  display: flex;
  gap: 2px;
  opacity: 0;
  transition: opacity 0.15s;
  flex-shrink: 0;
  margin-left: 4px;
}

.session-item:hover .session-actions {
  opacity: 1;
}

.action-btn {
  background: none;
  border: none;
  padding: 2px 4px;
  cursor: pointer;
  border-radius: 2px;
  font-size: 12px;
  line-height: 1;
  transition: background 0.15s;
}

.action-btn:hover {
  background: rgba(255, 255, 255, 0.12);
}

.action-btn.danger:hover {
  background: rgba(196, 70, 58, 0.25);
}

.action-icon {
  font-size: 12px;
}

/* ---- Section dividers (archived / trash) ---- */
.section-divider {
  margin-top: 8px;
  padding-top: 6px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.section-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  background: none;
  border: none;
  color: var(--ink-light);
  font-size: 11px;
  font-family: var(--font-serif);
  cursor: pointer;
  padding: 4px 6px;
  border-radius: 2px;
  width: 100%;
  text-align: left;
  transition: color 0.15s;
}

.section-toggle:hover {
  color: var(--paper-aged);
}

.trash-toggle:hover {
  color: var(--seal-red);
}

/* ---- Trash list ---- */
.empty-trash-btn {
  width: 100%;
  margin-top: 6px;
  padding: 5px 8px;
  border: 1px solid rgba(196, 70, 58, 0.3);
  border-radius: 2px;
  background: transparent;
  color: var(--seal-red);
  font-size: 11px;
  font-family: var(--font-serif);
  cursor: pointer;
  transition: all 0.15s;
}

.empty-trash-btn:hover {
  background: rgba(196, 70, 58, 0.15);
  border-color: var(--seal-red);
}
</style>
