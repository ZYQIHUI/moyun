<template>
  <el-dialog
    v-model="visible"
    title="Provider 管理"
    width="580px"
    :close-on-click-modal="false"
    class="provider-dialog"
  >
    <!-- Provider list -->
    <div class="provider-list">
      <div v-if="providerStore.loading" class="loading-hint">加载中...</div>
      <div v-else-if="providerStore.providers.length === 0" class="empty-hint">
        暂无 Provider，请添加一个
      </div>

      <div
        v-for="p in providerStore.providers"
        :key="p.id"
        class="provider-item"
        :class="{ active: p.id === providerStore.activeId }"
      >
        <div class="provider-info" @click="onSelect(p)">
          <span class="provider-dot" :class="{ 'is-active': p.id === providerStore.activeId }"></span>
          <div class="provider-detail">
            <div class="provider-name">{{ p.name }}</div>
            <div class="provider-url">{{ p.base_url }}</div>
            <div class="provider-meta">
              <span class="provider-key">{{ p.api_key_masked }}</span>
              <span v-if="p.models?.length" class="provider-models">
                {{ p.models.length }} 个模型
              </span>
            </div>
          </div>
        </div>
        <div class="provider-actions">
          <button
            v-if="p.id !== providerStore.activeId"
            class="action-btn select-btn"
            @click.stop="onSelect(p)"
          >启用</button>
          <span v-else class="active-tag">当前</span>
          <button class="action-btn test-btn" @click.stop="onTest(p)">测试</button>
          <button class="action-btn edit-btn" @click.stop="openEdit(p)">编辑</button>
          <button class="action-btn delete-btn" @click.stop="onDelete(p)">删除</button>
        </div>

        <!-- Inline edit form -->
        <div v-if="editId === p.id" class="edit-section" @click.stop>
          <div class="edit-form">
            <el-input v-model="editForm.name" placeholder="名称" size="small" />
            <el-input v-model="editForm.base_url" placeholder="Base URL" size="small" />
            <el-input v-model="editForm.api_key" placeholder="API Key (留空不修改)" size="small" type="password" show-password />
            <el-input v-model="editForm.models_text" placeholder="模型列表 (逗号分隔)" size="small" />
            <div class="edit-actions">
              <el-button size="small" type="primary" @click="onSaveEdit(p.id)" :loading="editLoading">保存</el-button>
              <el-button size="small" @click="editId = null">取消</el-button>
            </div>
          </div>
        </div>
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
        <div class="add-actions">
          <el-button size="small" @click="onTestNew" :loading="testLoading">测试连接</el-button>
          <el-button size="small" type="primary" @click="onAdd" :loading="addLoading">添加</el-button>
        </div>
        <div v-if="testResult" class="test-result" :class="testResult.status">
          {{ testResult.status === 'ok' ? `连接成功 (${testResult.elapsed_s}s)` : testResult.detail }}
        </div>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useProviderStore } from '../stores/provider'
import { useConfigStore } from '../stores/config'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const providerStore = useProviderStore()
const configStore = useConfigStore()

const visible = ref(props.modelValue)
watch(() => props.modelValue, v => { visible.value = v })
watch(visible, v => emit('update:modelValue', v))

// Watch dialog open to fetch providers
watch(visible, async (v) => {
  if (v) {
    await providerStore.fetchProviders()
  }
})

// Add form state
const form = ref({
  name: '',
  base_url: '',
  api_key: '',
  models_text: '',
})
const addLoading = ref(false)
const testLoading = ref(false)
const testResult = ref(null)
const editId = ref(null)
const editForm = ref({ name: '', base_url: '', api_key: '', models_text: '' })
const editLoading = ref(false)

function openEdit(p) {
  editId.value = p.id
  editForm.value = {
    name: p.name,
    base_url: p.base_url,
    api_key: '',
    models_text: (p.models || []).join(', '),
  }
}

async function onSaveEdit(id) {
  const f = editForm.value
  editLoading.value = true
  const updates = {}
  if (f.name.trim()) updates.name = f.name.trim()
  if (f.base_url.trim()) updates.base_url = f.base_url.trim()
  if (f.api_key.trim()) updates.api_key = f.api_key.trim()
  if (f.models_text.trim()) updates.models = f.models_text.split(',').map(s => s.trim()).filter(Boolean)
  const ok = await providerStore.updateProvider(id, updates)
  editLoading.value = false
  if (ok) {
    editId.value = null
    await configStore.fetchConfig()
  }
}

function resetForm() {
  form.value = { name: '', base_url: '', api_key: '', models_text: '' }
  testResult.value = null
}

async function onAdd() {
  const f = form.value
  if (!f.name.trim() || !f.base_url.trim() || !f.api_key.trim()) return
  addLoading.value = true
  const models = f.models_text
    .split(',')
    .map(s => s.trim())
    .filter(Boolean)
  const ok = await providerStore.addProvider({
    name: f.name.trim(),
    base_url: f.base_url.trim(),
    api_key: f.api_key.trim(),
    models,
  })
  addLoading.value = false
  if (ok) {
    resetForm()
    await configStore.fetchConfig()
  }
}

async function onDelete(p) {
  if (!confirm(`确认删除 "${p.name}"?`)) return
  await providerStore.deleteProvider(p.id)
  await configStore.fetchConfig()
}

async function onSelect(p) {
  await providerStore.setActive(p.id)
  await configStore.fetchConfig()
}

async function onTest(p) {
  testResult.value = null
  testLoading.value = true
  testResult.value = await providerStore.testProvider({
    provider_id: p.id,
  })
  testLoading.value = false
}

async function onTestNew() {
  const f = form.value
  if (!f.base_url.trim() || !f.api_key.trim()) return
  testResult.value = null
  testLoading.value = true
  const model = f.models_text.split(',')[0]?.trim() || ''
  testResult.value = await providerStore.testProvider({
    base_url: f.base_url.trim(),
    api_key: f.api_key.trim(),
    model,
  })
  testLoading.value = false
}
</script>

<style scoped>
.provider-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 20px;
}

.loading-hint,
.empty-hint {
  text-align: center;
  color: var(--ink-light, #999);
  font-size: 13px;
  padding: 20px 0;
}

.provider-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border: 1px solid var(--ink-wash, #ddd);
  border-radius: 4px;
  background: var(--paper-white, #f5f0e8);
  transition: border-color 0.2s;
}

.provider-item.active {
  border-color: var(--mountain-blue, #5a7a8a);
  border-left: 3px solid var(--mountain-blue, #5a7a8a);
}

.provider-info {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  cursor: pointer;
  flex: 1;
  min-width: 0;
}

.provider-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ink-wash, #ccc);
  margin-top: 5px;
  flex-shrink: 0;
}

.provider-dot.is-active {
  background: var(--jade-green, #5b8a72);
  box-shadow: 0 0 4px var(--jade-green, #5b8a72);
}

.provider-detail {
  min-width: 0;
}

.provider-name {
  font-weight: 600;
  font-size: 14px;
  color: var(--ink-black, #1a1a1a);
}

.provider-url {
  font-size: 12px;
  color: var(--ink-light, #999);
  font-family: var(--font-mono, monospace);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.provider-meta {
  display: flex;
  gap: 12px;
  font-size: 11px;
  color: var(--ink-light, #999);
  margin-top: 2px;
}

.provider-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.action-btn {
  padding: 2px 10px;
  border: 1px solid var(--ink-wash, #ddd);
  border-radius: 2px;
  background: transparent;
  font-size: 12px;
  cursor: pointer;
  color: var(--ink-medium, #666);
  transition: all 0.2s;
}

.action-btn:hover {
  border-color: var(--ink-dark, #333);
  color: var(--ink-dark, #333);
}

.edit-btn:hover {
  border-color: var(--mountain-blue, #5a7a8a);
  color: var(--mountain-blue, #5a7a8a);
}

.edit-section {
  width: 100%;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed rgba(0,0,0,0.1);
}
.edit-form {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.edit-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
}

.delete-btn:hover {
  border-color: var(--seal-red, #c4463a);
  color: var(--seal-red, #c4463a);
}

.active-tag {
  font-size: 11px;
  color: var(--mountain-blue, #5a7a8a);
  font-weight: 600;
  padding: 2px 10px;
}

/* Add section */
.add-section {
  border-top: 1px solid var(--ink-wash, #ddd);
  padding-top: 16px;
}

.add-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-medium, #666);
  margin-bottom: 10px;
  font-family: var(--font-serif, serif);
}

.add-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.add-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

.test-result {
  font-size: 12px;
  padding: 6px 10px;
  border-radius: 2px;
}

.test-result.ok {
  color: var(--jade-green, #5b8a72);
  background: rgba(91, 138, 114, 0.08);
}

.test-result.error {
  color: var(--seal-red, #c4463a);
  background: rgba(196, 70, 58, 0.08);
}
</style>
