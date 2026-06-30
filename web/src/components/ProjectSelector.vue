<template>
  <div class="project-selector" ref="rootRef">
    <!-- Trigger button -->
    <button class="proj-btn" @click="toggleMenu" :title="currentProject || '选择项目'">
      <span class="proj-icon">📁</span>
      <span v-if="currentProject" class="proj-path">{{ currentProject ? folderName(currentProject) : '' }}</span>
      <span v-else class="proj-placeholder">选择项目</span>
      <span class="proj-arrow">▾</span>
    </button>

    <!-- Dropdown menu -->
    <div v-if="showMenu" class="dropdown-menu">
      <div class="dropdown-item" @click="openBrowser">选择现有项目</div>
      <div class="dropdown-item" @click="openCreate">新建项目</div>
      <div class="dropdown-item dropdown-divider" @click="clearProject">
        不使用项目
      </div>
      <div v-if="currentProject" class="dropdown-current">
        当前: {{ shortPath(currentProject) }}
      </div>
    </div>

    <!-- Folder browser modal -->
    <Transition name="modal">
      <div v-if="showBrowser" class="modal-overlay" @click.self="showBrowser = false">
        <div class="modal-box modal-large">
          <div class="modal-header">
            <span class="modal-title">选择项目文件夹</span>
            <button class="modal-close" @click="showBrowser = false">&times;</button>
          </div>

          <!-- Path bar -->
          <div class="path-bar">
            <button class="nav-btn" :disabled="!browseData.parent" @click="navigateTo(browseData.parent)">
              &#8592;
            </button>
            <span class="path-text">{{ browseData.current === 'drives' ? '此电脑' : browseData.current }}</span>
          </div>

          <!-- Search bar -->
          <div class="search-bar">
            <span class="search-icon">⌕</span>
            <input
              v-model="searchQuery"
              class="search-input"
              placeholder="搜索文件夹..."
              @input="onSearchInput"
            />
            <span v-if="searchQuery" class="search-clear" @click="searchQuery = ''">&times;</span>
            <span v-if="searchQuery" class="search-count">{{ filteredDirs.length }} 个结果</span>
          </div>

          <!-- Directory list -->
          <div class="dir-list">
            <TransitionGroup name="list" tag="div">
              <div
                v-for="dir in filteredDirs"
                :key="dir.path"
                class="dir-item"
                :class="{ selected: dir.path === selectedPath }"
                @click="selectedPath = dir.path"
                @dblclick="navigateTo(dir.path)"
              >
                <span class="dir-mark">·</span>
                <span class="dir-name" v-html="highlightMatch(dir.name)"></span>
              </div>
            </TransitionGroup>
            <div v-if="filteredDirs.length === 0 && browseData.dirs.length > 0 && searchQuery" class="dir-empty">
              没有匹配的文件夹
            </div>
            <div v-else-if="browseData.dirs.length === 0" class="dir-empty">(空文件夹)</div>
          </div>

          <!-- Actions -->
          <div class="modal-footer">
            <button class="btn-secondary" @click="showBrowser = false">取消</button>
            <button class="btn-primary" :disabled="!selectedPath" @click="confirmSelect">选择此文件夹</button>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Create project modal -->
    <div v-if="showCreate" class="modal-overlay" @click.self="showCreate = false">
      <div class="modal-box modal-small">
        <div class="modal-header">
          <span class="modal-title">新建项目</span>
          <button class="modal-close" @click="showCreate = false">&times;</button>
        </div>
        <div class="create-body">
          <label>父目录</label>
          <input v-model="createParent" class="text-input" placeholder="例如: D:\Projects" />
          <label>项目名称</label>
          <input v-model="createName" class="text-input" placeholder="my-project" />
        </div>
        <div class="modal-footer">
          <button class="btn-secondary" @click="showCreate = false">取消</button>
          <button class="btn-primary" :disabled="!createParent || !createName" @click="confirmCreate">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, watch } from 'vue'
import { useProjectStore } from '../stores/project'

const emit = defineEmits(['select'])

const projectStore = useProjectStore()

const rootRef = ref(null)
const showMenu = ref(false)
const showBrowser = ref(false)
const showCreate = ref(false)
const currentProject = ref(null)
const selectedPath = ref('')
const searchQuery = ref('')

const browseData = reactive({
  current: '',
  parent: null,
  dirs: [],
})

const createParent = ref('')
const createName = ref('')

// --- Search filtering ---
const filteredDirs = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return browseData.dirs
  return browseData.dirs.filter(d => d.name.toLowerCase().includes(q))
})

function highlightMatch(name) {
  const q = searchQuery.value.trim()
  if (!q) return escapeHtml(name)
  const idx = name.toLowerCase().indexOf(q.toLowerCase())
  if (idx < 0) return escapeHtml(name)
  const before = escapeHtml(name.slice(0, idx))
  const match = escapeHtml(name.slice(idx, idx + q.length))
  const after = escapeHtml(name.slice(idx + q.length))
  return `${before}<mark class="search-hl">${match}</mark>${after}`
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function onSearchInput() {
  // When searching, select the first match if any
  if (searchQuery.value.trim() && filteredDirs.value.length > 0) {
    selectedPath.value = filteredDirs.value[0].path
  }
}

function toggleMenu() {
  showMenu.value = !showMenu.value
}

function shortPath(p) {
  if (!p) return ''
  const parts = p.replace(/\\/g, '/').split('/')
  return parts.length > 2 ? '...' + parts.slice(-2).join('/') : p
}

function folderName(p) {
  if (!p) return ''
  const parts = p.replace(/\\/g, '/').split('/')
  return parts[parts.length - 1] || p
}

async function fetchDirs(path = '') {
  try {
    const url = path ? `/api/browse?path=${encodeURIComponent(path)}` : '/api/browse'
    const res = await fetch(url)
    const data = await res.json()
    browseData.current = data.current
    browseData.parent = data.parent
    browseData.dirs = data.dirs
    selectedPath.value = data.current === 'drives' ? '' : data.current
    // Clear search when navigating
    searchQuery.value = ''
  } catch (e) {
    console.error('[ProjectSelector] browse failed:', e)
  }
}

function navigateTo(path) {
  if (path) fetchDirs(path)
}

function openBrowser() {
  showMenu.value = false
  showBrowser.value = true
  fetchDirs()
}

function openCreate() {
  showMenu.value = false
  showCreate.value = true
  createParent.value = browseData.current || ''
  createName.value = ''
}

async function confirmSelect() {
  if (!selectedPath.value) return
  const path = selectedPath.value
  currentProject.value = path
  showBrowser.value = false

  // If path matches an existing project, reuse it
  const existing = projectStore.projects.find(p => p.path === path)
  if (existing) {
    await projectStore.openProject(existing.id)
  } else {
    try {
      const res = await fetch('/api/project', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path })
      })
      const data = await res.json()
      if (data.project_id) {
        await projectStore.fetchProjects()
      }
    } catch (e) {
      console.error('[ProjectSelector] set project failed:', e)
    }
  }
  emit('select', path)
}

async function confirmCreate() {
  const fullPath = createParent.value.replace(/[/\\]+$/, '') + '\\' + createName.value
  try {
    const res = await fetch('/api/project', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: fullPath, create: true })
    })
    const data = await res.json()
    currentProject.value = data.project || fullPath
    showCreate.value = false
    // Refresh project list so sidebar shows the new project
    await projectStore.fetchProjects()
    emit('select', currentProject.value)
  } catch (e) {
    console.error('[ProjectSelector] create failed:', e)
  }
}

async function clearProject() {
  showMenu.value = false
  currentProject.value = null
  await fetch('/api/project', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: null })
  })
  await projectStore.fetchProjects()
  emit('select', null)
}

function onDocClick(e) {
  if (rootRef.value && !rootRef.value.contains(e.target)) {
    showMenu.value = false
  }
}

// Sync currentProject from store when project changes externally (e.g. sidebar session click)
watch(() => projectStore.activeId, (newId) => {
  if (newId) {
    const proj = projectStore.projects.find(p => p.id === newId)
    if (proj) currentProject.value = proj.path
  } else if (newId === null) {
    currentProject.value = null
  }
}, { immediate: true })

watch(() => projectStore.currentProject, (proj) => {
  if (proj) currentProject.value = proj.path || proj
  else currentProject.value = null
}, { immediate: true })

// Sync currentProject from store on mount (handles component recreation)
const syncFromStore = () => {
  const pid = projectStore.activeId
  if (pid) {
    const proj = projectStore.projects.find(p => p.id === pid)
    if (proj) currentProject.value = proj.path
  } else if (projectStore.currentProject) {
    currentProject.value = projectStore.currentProject.path || projectStore.currentProject
  } else {
    currentProject.value = null
  }
}

onMounted(() => {
  document.addEventListener('click', onDocClick)
  syncFromStore()
  fetch('/api/project').then(r => r.json()).then(data => {
    if (data.project && !currentProject.value) currentProject.value = data.project
  }).catch(() => {})
})

onUnmounted(() => {
  document.removeEventListener('click', onDocClick)
})
</script>

<style scoped>
.project-selector {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.proj-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 10px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-medium);
  cursor: pointer;
  white-space: nowrap;
  max-width: 220px;
  transition: all 0.15s;
  font-size: 13px;
}

.proj-btn:hover {
  background: rgba(0, 0, 0, 0.04);
  color: var(--ink-dark);
}

.proj-icon {
  font-size: 14px;
  flex-shrink: 0;
  line-height: 1;
}

.proj-path {
  font-size: 13px;
  font-family: var(--font-sans);
  color: var(--ink-medium);
  overflow: hidden;
  text-overflow: ellipsis;
}

.proj-placeholder {
  font-size: 13px;
  color: var(--ink-light);
}

.proj-arrow {
  font-size: 10px;
  flex-shrink: 0;
  color: var(--ink-light);
  transition: transform 0.2s;
  margin-left: 2px;
}

/* ---- Dropdown ---- */
.dropdown-menu {
  position: absolute;
  bottom: 34px;
  left: 0;
  background: var(--paper-warm);
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  box-shadow: 0 4px 16px rgba(43, 43, 43, 0.1);
  min-width: 170px;
  z-index: 100;
  overflow: hidden;
}

.dropdown-item {
  padding: 9px 14px;
  font-size: 13px;
  color: var(--ink-dark);
  cursor: pointer;
  transition: background 0.1s;
}

.dropdown-item:hover {
  background: var(--paper-aged);
}

.dropdown-divider {
  border-top: 1px solid var(--ink-faint);
}

.dropdown-current {
  padding: 6px 14px;
  font-size: 11px;
  color: var(--ink-light);
  border-top: 1px solid var(--ink-faint);
  font-family: var(--font-mono);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* ---- Modal ---- */
.modal-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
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

.modal-large {
  width: 680px;
  max-height: 620px;
}

.modal-small {
  width: 400px;
  max-height: none;
}

/* Modal transitions */
.modal-enter-active {
  transition: opacity 0.2s ease;
}
.modal-enter-active .modal-box {
  transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.2s ease;
}
.modal-leave-active {
  transition: opacity 0.15s ease;
}
.modal-leave-active .modal-box {
  transition: transform 0.15s ease, opacity 0.15s ease;
}
.modal-enter-from {
  opacity: 0;
}
.modal-enter-from .modal-box {
  transform: scale(0.95) translateY(10px);
  opacity: 0;
}
.modal-leave-to {
  opacity: 0;
}
.modal-leave-to .modal-box {
  transform: scale(0.97);
  opacity: 0;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--ink-faint);
}

.modal-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink-dark);
  font-family: var(--font-serif);
}

.modal-close {
  background: none;
  border: none;
  font-size: 20px;
  color: var(--ink-light);
  cursor: pointer;
  padding: 0 4px;
  transition: color 0.15s;
}

.modal-close:hover {
  color: var(--ink-dark);
}

/* ---- Path bar ---- */
.path-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 18px;
  border-bottom: 1px solid var(--ink-faint);
}

.nav-btn {
  width: 28px;
  height: 28px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: var(--paper-white);
  font-size: 14px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-medium);
  transition: all 0.15s;
}

.nav-btn:hover:not(:disabled) {
  border-color: var(--ink-wash);
  background: var(--paper-aged);
}

.nav-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.path-text {
  font-size: 12px;
  font-family: var(--font-mono);
  color: var(--ink-medium);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

/* ---- Search bar ---- */
.search-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border-bottom: 1px solid var(--ink-faint);
}

.search-icon {
  font-size: 16px;
  color: var(--ink-light);
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  border: none;
  outline: none;
  background: transparent;
  font-size: 13px;
  color: var(--ink-dark);
  font-family: var(--font-sans);
  padding: 4px 0;
}

.search-input::placeholder {
  color: var(--ink-light);
}

.search-clear {
  font-size: 16px;
  color: var(--ink-light);
  cursor: pointer;
  padding: 0 4px;
  flex-shrink: 0;
  transition: color 0.15s;
}

.search-clear:hover {
  color: var(--ink-dark);
}

.search-count {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
  flex-shrink: 0;
  white-space: nowrap;
}

.search-hl {
  background: rgba(86, 156, 214, 0.2);
  color: var(--mountain-blue);
  border-radius: 1px;
  padding: 0 1px;
}

/* ---- Directory list ---- */
.dir-list {
  flex: 1;
  overflow-y: auto;
  padding: 6px 0;
  max-height: 420px;
}

.dir-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 18px;
  font-size: 13px;
  color: var(--ink-dark);
  cursor: pointer;
  transition: background 0.12s, border-color 0.12s;
  border-left: 3px solid transparent;
}

.dir-item:hover {
  background: var(--paper-aged);
}

.dir-item.selected {
  background: var(--mountain-blue-light);
  color: var(--mountain-blue);
  border-left-color: var(--mountain-blue);
}

.dir-mark {
  font-size: 16px;
  color: var(--mountain-blue);
  font-weight: 700;
}

.dir-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dir-empty {
  padding: 20px;
  text-align: center;
  color: var(--ink-light);
  font-size: 13px;
}

/* ---- List item transitions ---- */
.list-enter-active {
  transition: all 0.2s ease;
}
.list-leave-active {
  transition: all 0.15s ease;
}
.list-enter-from {
  opacity: 0;
  transform: translateX(-8px);
}
.list-leave-to {
  opacity: 0;
  transform: translateX(8px);
}
.list-move {
  transition: transform 0.2s ease;
}

/* ---- Create form ---- */
.create-body {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.create-body label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-medium);
  font-family: var(--font-serif);
}

.text-input {
  padding: 8px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  font-size: 13px;
  outline: none;
  color: var(--ink-dark);
  background: var(--paper-white);
  font-family: var(--font-mono);
}

.text-input:focus {
  border-color: var(--mountain-blue);
}

/* ---- Footer ---- */
.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 18px;
  border-top: 1px solid var(--ink-faint);
}

.btn-secondary {
  padding: 6px 16px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: var(--paper-white);
  font-size: 13px;
  color: var(--ink-medium);
  cursor: pointer;
  transition: border-color 0.2s;
}

.btn-secondary:hover {
  border-color: var(--ink-wash);
}

.btn-primary {
  padding: 6px 16px;
  border: none;
  border-radius: 2px;
  background: var(--seal-red);
  color: var(--paper-white);
  font-size: 13px;
  font-family: var(--font-serif);
  cursor: pointer;
  transition: background 0.2s;
}

.btn-primary:hover {
  background: #a83a30;
}

.btn-primary:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
