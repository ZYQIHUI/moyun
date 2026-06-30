<template>
  <Transition name="settings">
    <div v-if="visible" class="settings-overlay" @click.self="closePanel">
      <div class="settings-panel">
        <!-- Left sidebar -->
        <nav class="settings-sidebar">
          <div class="sidebar-header">设置</div>
          <div
            v-for="tab in tabs"
            :key="tab.id"
            class="sidebar-item"
            :class="{ active: activeTab === tab.id }"
            @click="activeTab = tab.id"
          >
            <span class="sidebar-icon">{{ tab.icon }}</span>
            <span class="sidebar-label">{{ tab.label }}</span>
          </div>
        </nav>

        <!-- Right content -->
        <div class="settings-content">

          <!-- === 外观 === -->
          <div v-if="activeTab === 'appearance'" class="tab-section">
            <div class="section-title">外观</div>

            <!-- Font size -->
            <div class="setting-row">
              <div class="setting-info">
                <span class="setting-label">字体大小</span>
                <span class="setting-hint">{{ localFontSize }}px</span>
              </div>
              <div class="setting-control">
                <div class="font-slider-wrap">
                  <button class="slider-btn" @click="adjustFont(-1)" :disabled="localFontSize <= 12">−</button>
                  <input
                    type="range"
                    class="font-slider"
                    min="12"
                    max="20"
                    step="1"
                    v-model.number="localFontSize"
                  />
                  <button class="slider-btn" @click="adjustFont(1)" :disabled="localFontSize >= 20">+</button>
                </div>
                <span class="setting-preview" :style="{ fontSize: localFontSize + 'px' }">Aa</span>
              </div>
            </div>

            <!-- Theme -->
            <div class="setting-row">
              <div class="setting-info">
                <span class="setting-label">主题</span>
                <span class="setting-hint">{{ themeLabel(localTheme) }}</span>
              </div>
              <div class="setting-control">
                <div class="theme-options">
                  <button
                    v-for="opt in themeOptions"
                    :key="opt.value"
                    class="theme-opt"
                    :class="{ active: localTheme === opt.value }"
                    @click="localTheme = opt.value"
                  >
                    <span class="theme-opt-icon">{{ opt.icon }}</span>
                    <span class="theme-opt-label">{{ opt.label }}</span>
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- === Provider === -->
          <div v-if="activeTab === 'provider'" class="tab-section">
            <div class="section-title">Provider 管理</div>

            <!-- Provider list -->
            <div class="provider-list">
              <div v-if="providerStore.loading" class="loading-hint">加载中...</div>
              <div v-else-if="providerStore.providers.length === 0" class="empty-hint">
                暂无 Provider，请在下方添加
              </div>

              <div
                v-for="p in providerStore.providers"
                :key="p.id"
                class="provider-card"
              >
                <!-- Header row: dot + name + toggle + actions -->
                <div class="provider-header">
                  <div class="provider-identity">
                    <span class="provider-dot" :class="{ 'is-active': p.id === providerStore.activeId }"></span>
                    <span class="provider-name">{{ p.name }}</span>
                    <span v-if="p.id === providerStore.activeId" class="active-badge">当前</span>
                  </div>
                  <div class="provider-right">
                    <!-- Toggle switch -->
                    <label class="toggle-switch" :title="p.enabled !== false ? '已启用（在下拉列表中显示）' : '已禁用'">
                      <input
                        type="checkbox"
                        :checked="p.enabled !== false"
                        @change="providerStore.toggleProvider(p.id)"
                      />
                      <span class="toggle-slider"></span>
                    </label>
                    <!-- Action buttons -->
                    <div class="provider-actions">
                      <button
                        class="act-btn act-edit"
                        @click.stop="editingId === p.id ? cancelEdit() : openEdit(p)"
                      >{{ editingId === p.id ? '取消' : '编辑' }}</button>
                      <button class="act-btn act-test" @click.stop="onTest(p)" :disabled="testLoading && testResult?.providerId === p.id">测试</button>
                      <button class="act-btn act-delete" @click.stop="onDelete(p)">删除</button>
                    </div>
                  </div>
                </div>

                <!-- Detail row: url + key + models count -->
                <div class="provider-detail" @click="providerStore.setActive(p.id); configStore.fetchConfig()">
                  <span class="provider-url">{{ p.base_url }}</span>
                  <span class="provider-key">{{ p.api_key_masked }}</span>
                  <span v-if="p.models?.length" class="provider-models">{{ p.models.length }} 个模型</span>
                </div>

                <!-- Test result inline -->
                <div v-if="testResult && testResult.providerId === p.id" class="test-result-inline" :class="testResult.status">
                  {{ testResult.status === 'ok' ? `连接成功 (${testResult.elapsed_s}s)` : testResult.detail }}
                </div>

                <!-- Inline edit form -->
                <Transition name="edit-expand">
                  <div v-if="editingId === p.id" class="edit-form">
                    <div class="edit-row">
                      <label>名称</label>
                      <el-input v-model="editForm.name" placeholder="Provider 名称" size="small" />
                    </div>
                    <div class="edit-row">
                      <label>Base URL</label>
                      <el-input v-model="editForm.base_url" placeholder="https://..." size="small" />
                    </div>
                    <div class="edit-row">
                      <label>API Key</label>
                      <el-input v-model="editForm.api_key" placeholder="留空则不修改" size="small" type="password" show-password />
                    </div>
                    <div class="edit-row">
                      <label>模型列表</label>
                      <el-input v-model="editForm.models_text" placeholder="逗号分隔，如 model-a, model-b" size="small" />
                    </div>
                    <div class="edit-footer">
                      <button class="edit-save" @click="onSaveEdit(p.id)" :disabled="editLoading">保存</button>
                      <button class="edit-cancel" @click="cancelEdit">取消</button>
                    </div>
                  </div>
                </Transition>
              </div>
            </div>

            <!-- Add provider form -->
            <div class="add-section">
              <div class="add-title">添加 Provider</div>
              <div class="add-form">
                <el-input v-model="form.name" placeholder="名称 (如 SiliconFlow)" size="small" />
                <el-input v-model="form.base_url" placeholder="Base URL (如 https://api.siliconflow.cn/v1)" size="small" />
                <el-input
                  v-model="form.api_key"
                  placeholder="API Key"
                  size="small"
                  type="password"
                  show-password
                />
                <el-input
                  v-model="form.models_text"
                  placeholder="模型列表 (逗号分隔, 如 Nex-N2-Pro, GLM-5.1)"
                  size="small"
                />
                <div v-if="testResult && testResult.providerId === 'new'" class="test-result-inline" :class="testResult.status">
                  {{ testResult.status === 'ok' ? `连接成功 (${testResult.elapsed_s}s)` : testResult.detail }}
                </div>
              </div>
            </div>
          </div>

          <!-- === 文档管理 === -->
          <div v-if="activeTab === 'documents'" class="tab-section tab-full">
            <DocPanel embedded />
          </div>

          <!-- === 回收站 === -->
          <div v-if="activeTab === 'trash'" class="tab-section">
            <div class="section-title">回收站</div>
            <div class="section-subtitle">已删除的项目和会话</div>

            <!-- Trashed projects -->
            <div class="subsection">
              <div class="subsection-title">项目</div>
              <div v-if="trashProjects.length === 0" class="empty-row">暂无已删除项目</div>
              <div v-for="p in trashProjects" :key="p.id" class="trash-row">
                <div class="trash-info">
                  <span class="trash-name">📁 {{ p.name }}</span>
                  <span class="trash-path">{{ p.path }}</span>
                </div>
                <div class="trash-actions">
                  <button class="trash-btn restore" @click="restoreProj(p.id)">恢复</button>
                  <button class="trash-btn delete" @click="permDeleteProj(p.id)">永久删除</button>
                </div>
              </div>
            </div>

            <!-- Trashed sessions -->
            <div class="subsection">
              <div class="subsection-title">会话</div>
              <div v-if="trashSessions.length === 0" class="empty-row">暂无已删除会话</div>
              <div v-for="s in trashSessions" :key="s.id" class="trash-row">
                <div class="trash-info">
                  <span class="trash-name">💬 {{ s.task || '无标题' }}</span>
                  <span class="trash-path">{{ formatTime(s.modified) }}</span>
                </div>
                <div class="trash-actions">
                  <button class="trash-btn restore" @click="restoreSession(s.id)">恢复</button>
                  <button class="trash-btn delete" @click="permDeleteSession(s.id)">永久删除</button>
                </div>
              </div>
            </div>
          </div>

          <!-- === 回复偏好 === -->
          <div v-if="activeTab === 'preference'" class="tab-section tab-full">
            <div class="section-title">回复偏好</div>
            <div class="section-subtitle">设置后，Agent 每次回复都会遵循此偏好</div>
            <div class="preference-textarea-wrap">
              <textarea
                v-model="localPreference"
                class="preference-textarea"
                placeholder="例如：始终使用中文回复，代码注释也用中文；回答要简洁，不要过多解释……"
                rows="6"
              ></textarea>
            </div>
          </div>

          <div v-if="activeTab === 'evaluation'" class="tab-section tab-full">
            <EvalPanel embedded />
          </div>
        </div>

        <!-- Bottom bar -->
        <div class="settings-footer">
          <!-- Appearance footer -->
          <template v-if="activeTab === 'appearance'">
            <button class="footer-btn cancel-btn" @click="cancelAppearance">取消</button>
            <button
              class="footer-btn apply-btn"
              :disabled="!hasChanges || applying"
              @click="apply"
            >应用</button>
          </template>

          <!-- Provider footer -->
          <template v-if="activeTab === 'provider'">
            <button class="footer-btn test-conn-btn" @click="onTestNew" :disabled="!canTest">测试连接</button>
            <button
              class="footer-btn submit-btn"
              :disabled="!isFormValid || addLoading"
              @click="onAdd"
            >提交</button>
          </template>

          <!-- Preference footer -->
          <template v-if="activeTab === 'preference'">
            <button class="footer-btn cancel-btn" @click="cancelPreference">取消</button>
            <button
              class="footer-btn apply-btn"
              :disabled="!hasPrefChanges || prefSaving"
              @click="savePreference"
            >保存</button>
          </template>
        </div>

        <button class="settings-close" @click="closePanel">&times;</button>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { ref, watch, computed, onMounted } from 'vue'
import { useConfigStore } from '../stores/config'
import { useProviderStore } from '../stores/provider'
import { useProjectStore } from '../stores/project'
import { useSessionStore } from '../stores/session'
import DocPanel from './DocPanel.vue'
import EvalPanel from './EvalPanel.vue'
import { apiFetch } from '../utils/request'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  defaultTab: { type: String, default: 'appearance' },
})
const emit = defineEmits(['update:modelValue'])

const configStore = useConfigStore()
const providerStore = useProviderStore()
const projectStoreTrash = useProjectStore()
const sessionStore = useSessionStore()

const visible = ref(props.modelValue)
watch(() => props.modelValue, v => { visible.value = v })
watch(visible, v => emit('update:modelValue', v))
watch(() => props.defaultTab, v => { if (v) activeTab.value = v })

// Local state for deferred apply
const localFontSize = ref(14)
const localTheme = ref('system')
const snapFontSize = ref(14)
const snapTheme = ref('system')
const applying = ref(false)

// Local state for reply preference
const localPreference = ref('')
const snapPreference = ref('')
const prefSaving = ref(false)
const hasPrefChanges = computed(() => localPreference.value !== snapPreference.value)

async function savePreference() {
  if (!hasPrefChanges.value) return
  prefSaving.value = true
  try {
    await configStore.updateConfig({ reply_preference: localPreference.value })
    snapPreference.value = localPreference.value
    visible.value = false
  } catch (e) {
    console.error('Save preference failed:', e)
  } finally {
    prefSaving.value = false
  }
}

function closePanel() {
  visible.value = false
}

function cancelAppearance() {
  localFontSize.value = snapFontSize.value
  localTheme.value = snapTheme.value
  closePanel()
}

function cancelPreference() {
  localPreference.value = snapPreference.value
  visible.value = false
}

const hasChanges = computed(() => {
  return localFontSize.value !== snapFontSize.value || localTheme.value !== snapTheme.value
})

watch(visible, async (v) => {
  if (v) {
    snapFontSize.value = configStore.fontSize
    snapTheme.value = configStore.theme
    localFontSize.value = configStore.fontSize
    localTheme.value = configStore.theme
    snapPreference.value = configStore.replyPreference || ''
    localPreference.value = configStore.replyPreference || ''
    await providerStore.fetchProviders()
  }
})

const tabs = [
  { id: 'appearance', label: '外观', icon: '🎨' },
  { id: 'provider', label: 'Provider', icon: '🔌' },
  { id: 'preference', label: '回复偏好', icon: '💬' },
  { id: 'trash', label: '回收站', icon: '🗑️' },
  { id: 'documents', label: '文档管理', icon: '📄' },
  { id: 'evaluation', label: '实验评测', icon: '📊' },
]
const activeTab = ref('appearance')

// Trash/Archive management
const trashProjects = ref([])
const trashSessions = ref([])

async function loadTrash() {
  try {
    const res = await apiFetch('/api/sessions?filter=trash')
    if (res.ok) trashSessions.value = await res.json()
  } catch (e) { console.warn(e) }
  trashProjects.value = await projectStoreTrash.fetchTrash()
}

async function restoreProj(id) {
  await projectStoreTrash.restoreProject(id)
  await loadTrash()
  projectStoreTrash.fetchProjects()
}

async function permDeleteProj(id) {
  if (!confirm('确定永久删除此项目？此操作不可撤销。')) return
  await projectStoreTrash.deletePermanently(id)
  await loadTrash()
}

async function restoreSession(id) {
  await sessionStore.restoreSession(id)
  await loadTrash()
}

async function permDeleteSession(id) {
  if (!confirm('确定永久删除此会话？此操作不可撤销。')) return
  await apiFetch('/api/sessions/' + id, { method: 'DELETE' })
  await loadTrash()
}

function formatTime(ts) {
  if (!ts) return ''
  return new Date(ts * 1000).toLocaleString('zh-CN')
}

// Watch activeTab to auto-load trash when tab is opened
watch(activeTab, (val) => {
  if (val === 'trash') loadTrash()
})

const themeOptions = [
  { value: 'light', label: '浅色', icon: '☀️' },
  { value: 'dark', label: '深色', icon: '🌙' },
  { value: 'system', label: '跟随系统', icon: '🖥️' },
]

function themeLabel(v) {
  const m = { light: '浅色', dark: '深色', system: '跟随系统' }
  return m[v] || v
}

function adjustFont(delta) {
  localFontSize.value = Math.max(12, Math.min(20, localFontSize.value + delta))
}

async function apply() {
  if (!hasChanges.value) return
  applying.value = true
  try {
    // Apply zoom for font size
    const app = document.getElementById('app')
    if (app) app.style.zoom = (localFontSize.value / 14).toFixed(4)

    // Apply theme (delegated to configStore for consistency with fetchConfig)
    configStore.theme = localTheme.value
    configStore.applyTheme()

    // Persist
    configStore.fontSize = localFontSize.value
    configStore.theme = localTheme.value
    await configStore.updateConfig({
      font_size: localFontSize.value,
      theme: localTheme.value,
    })
    snapFontSize.value = localFontSize.value
    snapTheme.value = localTheme.value
    visible.value = false
  } catch (e) {
    console.error('Apply failed:', e)
  } finally {
    applying.value = false
  }
}


// ---- Provider form ----
const form = ref({ name: '', base_url: '', api_key: '', models_text: '' })
const addLoading = ref(false)
const testLoading = ref(false)
const testResult = ref(null) // { status, detail, elapsed_s, providerId }

// ---- Edit form ----
const editingId = ref(null)
const editForm = ref({ name: '', base_url: '', api_key: '', models_text: '' })
const editLoading = ref(false)

function openEdit(p) {
  editingId.value = p.id
  editForm.value = {
    name: p.name || '',
    base_url: p.base_url || '',
    api_key: '',
    models_text: (p.models || []).join(', '),
  }
}

function cancelEdit() {
  editingId.value = null
}

async function onSaveEdit(id) {
  if (editLoading.value) return
  const f = editForm.value
  editLoading.value = true
  const updates = {}
  if (f.name.trim()) updates.name = f.name.trim()
  if (f.base_url.trim()) updates.base_url = f.base_url.trim()
  if (f.api_key.trim()) updates.api_key = f.api_key.trim()
  if (f.models_text.trim()) {
    updates.models = f.models_text.split(',').map(s => s.trim()).filter(Boolean)
  }
  const ok = await providerStore.updateProvider(id, updates)
  editLoading.value = false
  if (ok) {
    cancelEdit()
    await configStore.fetchConfig()
  }
}

const isFormValid = computed(() => {
  return form.value.name.trim() && form.value.base_url.trim() && form.value.api_key.trim()
})

const canTest = computed(() => {
  return form.value.base_url.trim() && form.value.api_key.trim()
})

function resetForm() {
  form.value = { name: '', base_url: '', api_key: '', models_text: '' }
  testResult.value = null
}

async function onAdd() {
  const f = form.value
  if (!f.name.trim() || !f.base_url.trim() || !f.api_key.trim()) return
  addLoading.value = true
  const models = f.models_text.split(',').map(s => s.trim()).filter(Boolean)
  const newId = await providerStore.addProvider({
    name: f.name.trim(),
    base_url: f.base_url.trim(),
    api_key: f.api_key.trim(),
    models,
  })
  addLoading.value = false
  if (newId) {
    resetForm()
    // Auto-activate the newly added provider
    if (typeof newId === 'string') {
      await providerStore.setActive(newId)
    }
    await configStore.fetchConfig()
  }
}

async function onDelete(p) {
  if (!confirm(`确认删除 "${p.name}"?`)) return
  if (editingId.value === p.id) cancelEdit()
  await providerStore.deleteProvider(p.id)
  await configStore.fetchConfig()
}

async function onTest(p) {
  testResult.value = null
  testLoading.value = true
  const result = await providerStore.testProvider({ provider_id: p.id })
  testResult.value = { ...result, providerId: p.id }
  testLoading.value = false
}

async function onTestNew() {
  if (!canTest.value) return
  testResult.value = null
  testLoading.value = true
  const model = form.value.models_text.split(',')[0]?.trim() || ''
  const result = await providerStore.testProvider({
    base_url: form.value.base_url.trim(),
    api_key: form.value.api_key.trim(),
    model,
  })
  testResult.value = { ...result, providerId: 'new' }
  testLoading.value = false
}

onMounted(() => {
  const app = document.getElementById('app')
  if (app) app.style.zoom = (configStore.fontSize / 14).toFixed(4)
})
</script>

<style scoped>
/* Overlay */
.settings-overlay {
  position: fixed;
  inset: 0;
  background: rgba(26, 26, 26, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 300;
}

.settings-panel {
  display: flex;
  flex-wrap: wrap;
  width: 780px;
  height: 520px;
  max-width: 95vw;
  max-height: 85vh;
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 6px;
  box-shadow: 0 8px 40px rgba(43, 43, 43, 0.12);
  overflow: hidden;
  position: relative;
  align-content: flex-start;
}

.settings-close {
  position: absolute;
  top: 10px;
  right: 14px;
  background: none;
  border: none;
  font-size: 22px;
  color: var(--ink-light);
  cursor: pointer;
  z-index: 1;
  line-height: 1;
  padding: 4px;
  transition: color 0.15s;
}
.settings-close:hover { color: var(--ink-dark); }

/* ---- Sidebar ---- */
.settings-sidebar {
  width: 170px;
  flex-shrink: 0;
  border-right: 1px solid var(--ink-faint);
  background: var(--paper-white);
  display: flex;
  flex-direction: column;
}

.sidebar-header {
  padding: 18px 20px;
  font-size: 15px;
  font-weight: 700;
  color: var(--ink-black);
  font-family: var(--font-serif);
  letter-spacing: 1px;
  border-bottom: 1px solid var(--ink-faint);
}

.sidebar-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  font-size: 13px;
  color: var(--ink-medium);
  cursor: pointer;
  transition: background 0.12s, color 0.12s;
  border-left: 3px solid transparent;
}
.sidebar-item:hover { background: var(--paper-warm); color: var(--ink-dark); }
.sidebar-item.active {
  background: var(--paper-warm);
  color: var(--ink-black);
  font-weight: 600;
  border-left-color: var(--seal-red);
  box-shadow: inset 0 0 0 1px rgba(184,53,42,0.08);
}
.sidebar-icon { font-size: 16px; }

/* ---- Content ---- */
.settings-content {
  flex: 1;
  padding: 28px 32px;
  overflow-y: auto;
  min-height: 0;
}

.tab-section { max-width: 440px; }

.tab-full {
  max-width: none;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.tab-full > :deep(*) {
  flex: 1;
  min-height: 0;
}

.section-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--ink-black);
  font-family: var(--font-serif);
  letter-spacing: 1px;
  margin-bottom: 24px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--ink-faint);
}

.section-subtitle {
  font-size: 12px;
  color: var(--ink-light);
  margin-top: -18px;
  margin-bottom: 20px;
  font-family: var(--font-sans);
}

/* ---- Reply preference textarea ---- */
.preference-textarea-wrap {
  margin-top: 4px;
}

.preference-textarea {
  width: 100%;
  min-height: 120px;
  padding: 10px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 6px;
  background: var(--bg-primary, #fff);
  color: var(--ink-dark);
  font-size: 13px;
  font-family: var(--font-sans);
  line-height: 1.6;
  resize: vertical;
  outline: none;
  transition: border-color 0.2s;
  box-sizing: border-box;
}

.preference-textarea:focus {
  border-color: var(--ink-medium);
}

.preference-textarea::placeholder {
  color: var(--ink-light);
  opacity: 0.7;
}

/* ---- Trash subsections ---- */
.subsection {
  margin-bottom: 24px;
}

.subsection-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-medium);
  margin-bottom: 10px;
  padding-bottom: 6px;
  border-bottom: 1px dashed var(--ink-faint);
  font-family: var(--font-sans);
}

.empty-row {
  font-size: 12px;
  color: var(--ink-light);
  padding: 12px 0;
  font-style: italic;
}

.trash-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  border-radius: 4px;
  transition: background 0.12s;
}
.trash-row:hover {
  background: rgba(0, 0, 0, 0.03);
}

.trash-info {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  flex: 1;
}

.trash-name {
  font-size: 13px;
  color: var(--ink-dark);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex-shrink: 1;
  min-width: 0;
}

.trash-path {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
  white-space: nowrap;
  flex-shrink: 0;
}

.trash-actions {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
  margin-left: 12px;
}

.trash-btn {
  padding: 3px 12px;
  border-radius: 3px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid var(--ink-faint);
  background: transparent;
  font-family: var(--font-sans);
}
.trash-btn.restore {
  color: var(--mountain-blue);
  border-color: rgba(90, 122, 138, 0.25);
}
.trash-btn.restore:hover {
  background: rgba(90, 122, 138, 0.08);
  border-color: var(--mountain-blue);
}
.trash-btn.delete {
  color: var(--seal-red);
  border-color: rgba(196, 70, 58, 0.2);
}
.trash-btn.delete:hover {
  background: rgba(196, 70, 58, 0.08);
  border-color: var(--seal-red);
}

/* ---- Setting row ---- */
.setting-row { margin-bottom: 28px; }
.setting-info { display: flex; align-items: baseline; gap: 8px; margin-bottom: 10px; }
.setting-label { font-size: 13px; font-weight: 600; color: var(--ink-dark); }
.setting-hint { font-size: 11px; color: var(--ink-light); font-family: var(--font-mono); }
.setting-control { display: flex; align-items: center; gap: 14px; }

/* Font slider */
.font-slider-wrap { display: flex; align-items: center; gap: 8px; }
.slider-btn {
  width: 28px; height: 28px;
  border: 1px solid var(--ink-faint); border-radius: 2px;
  background: var(--paper-white); cursor: pointer;
  font-size: 16px; color: var(--ink-medium);
  display: flex; align-items: center; justify-content: center;
  transition: all 0.15s;
}
.slider-btn:hover:not(:disabled) { border-color: var(--ink-wash); color: var(--ink-dark); }
.slider-btn:disabled { opacity: 0.3; cursor: not-allowed; }
.font-slider { width: 120px; accent-color: var(--mountain-blue); cursor: pointer; }
.setting-preview { font-family: var(--font-serif); color: var(--ink-medium); font-weight: 700; flex-shrink: 0; }

/* Theme options */
.theme-options { display: flex; gap: 6px; }
.theme-opt {
  display: flex; flex-direction: column; align-items: center;
  gap: 4px; padding: 10px 16px;
  border: 1px solid var(--ink-faint); border-radius: 4px;
  background: var(--paper-white); cursor: pointer;
  transition: all 0.15s; min-width: 80px;
}
.theme-opt:hover { border-color: var(--ink-wash); background: var(--paper-warm); }
.theme-opt.active { border-color: var(--mountain-blue); background: rgba(90, 122, 138, 0.06); }
.theme-opt-icon { font-size: 20px; }
.theme-opt-label { font-size: 11px; color: var(--ink-medium); }
.theme-opt.active .theme-opt-label { color: var(--mountain-blue); font-weight: 600; }

/* ---- Footer ---- */
.settings-footer {
  width: 100%;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
  padding: 10px 20px;
  border-top: 1px solid var(--ink-faint);
  background: var(--paper-white);
}

.footer-btn {
  padding: 5px 20px;
  border-radius: 2px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
  height: 30px;
  line-height: 20px;
}

.cancel-btn {
  border: 1px solid var(--ink-faint);
  background: transparent;
  color: var(--ink-medium);
}
.cancel-btn:hover { border-color: var(--ink-wash); color: var(--ink-dark); }

.apply-btn {
  border: none;
  background: var(--seal-red);
  color: #fff;
}
.apply-btn:hover:not(:disabled) { background: #a83a30; }
.apply-btn:disabled { opacity: 0.35; cursor: not-allowed; }

.test-conn-btn {
  border: 1px solid var(--ink-faint);
  background: transparent;
  color: var(--ink-medium);
}
.test-conn-btn:hover:not(:disabled) { border-color: var(--ink-wash); color: var(--ink-dark); }
.test-conn-btn:disabled { opacity: 0.35; cursor: not-allowed; }

.submit-btn {
  border: none;
  background: var(--seal-red);
  color: #fff;
}
.submit-btn:hover:not(:disabled) { background: #a83a30; }
.submit-btn:disabled { opacity: 0.35; cursor: not-allowed; }

/* ---- Provider section ---- */
.provider-list { display: flex; flex-direction: column; gap: 10px; margin-bottom: 20px; }
.loading-hint, .empty-hint { text-align: center; color: var(--ink-light); font-size: 13px; padding: 20px 0; }

.provider-card {
  border: 1px solid var(--ink-faint);
  border-radius: 5px;
  background: var(--paper-white);
  overflow: hidden;
  transition: border-color 0.15s;
}
.provider-card:hover { border-color: var(--ink-wash); }

.provider-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px 6px;
  gap: 8px;
}

.provider-identity {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}

.provider-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--ink-wash); flex-shrink: 0;
  transition: all 0.15s;
}
.provider-dot.is-active {
  background: var(--jade-green);
  box-shadow: 0 0 5px rgba(91, 138, 114, 0.4);
}

.provider-name {
  font-weight: 600; font-size: 14px; color: var(--ink-black);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.active-badge {
  font-size: 10px; padding: 1px 6px; border-radius: 8px;
  background: rgba(90, 122, 138, 0.1); color: var(--mountain-blue);
  font-weight: 600; flex-shrink: 0;
}

.provider-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

/* ---- Toggle switch ---- */
.toggle-switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
  width: 36px;
  height: 20px;
  flex-shrink: 0;
}
.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
  position: absolute;
}
.toggle-slider {
  position: absolute;
  inset: 0;
  background: var(--ink-wash);
  border-radius: 10px;
  transition: background 0.2s;
}
.toggle-slider::before {
  content: '';
  position: absolute;
  width: 16px; height: 16px;
  left: 2px; top: 2px;
  background: #fff;
  border-radius: 50%;
  transition: transform 0.2s;
  box-shadow: 0 1px 3px rgba(0,0,0,0.15);
}
.toggle-switch input:checked + .toggle-slider {
  background: var(--jade-green);
}
.toggle-switch input:checked + .toggle-slider::before {
  transform: translateX(16px);
}

.provider-actions {
  display: flex; align-items: center; gap: 4px; flex-shrink: 0;
}

.act-btn {
  padding: 2px 8px; border: 1px solid var(--ink-faint); border-radius: 3px;
  background: transparent; font-size: 11px; cursor: pointer;
  color: var(--ink-light); transition: all 0.15s; white-space: nowrap;
}
.act-btn:hover:not(:disabled) { border-color: var(--ink-wash); color: var(--ink-dark); }
.act-btn:disabled { opacity: 0.35; cursor: not-allowed; }

.act-edit:hover { border-color: var(--accent-orange, #b8860b); color: var(--accent-orange, #b8860b); }

.act-delete:hover { border-color: var(--seal-red); color: var(--seal-red); }

.provider-detail {
  display: flex; align-items: center; gap: 12px;
  padding: 0 14px 8px 30px;
  cursor: pointer;
}

.provider-url {
  font-size: 12px; color: var(--ink-light); font-family: var(--font-mono);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  flex: 1; min-width: 0;
}

.provider-key {
  font-size: 11px; color: var(--ink-wash); font-family: var(--font-mono);
  flex-shrink: 0;
}

.provider-models {
  font-size: 11px; color: var(--ink-light);
  flex-shrink: 0;
}

.test-result-inline {
  margin: 0 14px 8px 30px;
  font-size: 12px; padding: 5px 10px; border-radius: 3px;
}
.test-result-inline.ok { color: var(--jade-green); background: rgba(91, 138, 114, 0.08); }
.test-result-inline.error { color: var(--seal-red); background: rgba(196, 70, 58, 0.08); }

/* ---- Edit form ---- */
.edit-form {
  padding: 10px 14px 12px 30px;
  border-top: 1px solid var(--ink-faint);
  background: rgba(90, 122, 138, 0.02);
  display: flex; flex-direction: column; gap: 8px;
}

.edit-row {
  display: flex; align-items: center; gap: 10px;
}
.edit-row label {
  width: 60px; flex-shrink: 0;
  font-size: 12px; color: var(--ink-medium); font-weight: 500;
  text-align: right;
}

.edit-footer {
  display: flex; gap: 6px; justify-content: flex-end;
  padding-top: 4px;
}

.edit-save {
  padding: 3px 14px; border: none; border-radius: 3px;
  background: var(--mountain-blue); color: #fff;
  font-size: 12px; cursor: pointer; transition: background 0.15s;
}
.edit-save:hover { background: #4a6a7a; }

.edit-cancel {
  padding: 3px 14px; border: 1px solid var(--ink-faint); border-radius: 3px;
  background: transparent; color: var(--ink-medium);
  font-size: 12px; cursor: pointer; transition: all 0.15s;
}
.edit-cancel:hover { border-color: var(--ink-wash); color: var(--ink-dark); }

/* Edit expand transition */
.edit-expand-enter-active { transition: all 0.2s ease; }
.edit-expand-leave-active { transition: all 0.15s ease; }
.edit-expand-enter-from,
.edit-expand-leave-to { opacity: 0; max-height: 0; padding-top: 0; padding-bottom: 0; overflow: hidden; }
.edit-expand-enter-to,
.edit-expand-leave-from { opacity: 1; max-height: 300px; }

.add-section { border-top: 1px solid var(--ink-faint); padding-top: 16px; }
.add-title { font-size: 13px; font-weight: 600; color: var(--ink-medium); margin-bottom: 10px; font-family: var(--font-serif); }
.add-form { display: flex; flex-direction: column; gap: 8px; }

/* ---- Transitions ---- */
.settings-enter-active { transition: opacity 0.2s ease; }
.settings-enter-active .settings-panel { transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.2s ease; }
.settings-leave-active { transition: opacity 0.15s ease; }
.settings-leave-active .settings-panel { transition: transform 0.15s ease, opacity 0.15s ease; }
.settings-enter-from { opacity: 0; }
.settings-enter-from .settings-panel { transform: scale(0.96) translateY(10px); opacity: 0; }
.settings-leave-to { opacity: 0; }
.settings-leave-to .settings-panel { transform: scale(0.97); opacity: 0; }
</style>
