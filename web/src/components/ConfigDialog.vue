<template>
  <el-dialog
    :model-value="visible"
    title="模型配置"
    width="480px"
    @close="close"
  >
    <div class="config-form">
      <div class="form-item">
        <label class="form-label">模型名称</label>
        <el-input v-model="form.model" placeholder="nex-agi/Nex-N2-Pro" />
      </div>

      <div class="form-item">
        <label class="form-label">API 端点</label>
        <el-input v-model="form.base_url" placeholder="https://api.siliconflow.cn/v1" />
      </div>

      <div class="form-item">
        <label class="form-label">API Key</label>
        <el-input
          v-model="form.api_key"
          type="password"
          show-password
          placeholder="留空保持不变"
        />
        <div class="form-hint" v-if="configStore.apiKeySet">已配置 API Key</div>
      </div>

      <div class="form-row">
        <div class="form-item form-half">
          <label class="form-label">Temperature</label>
          <el-input-number v-model="form.temperature" :min="0" :max="2" :step="0.1" :precision="1" />
        </div>
        <div class="form-item form-half">
          <label class="form-label">Top-P</label>
          <el-input-number v-model="form.top_p" :min="0" :max="1" :step="0.1" :precision="1" />
        </div>
      </div>

      <!-- Preset models -->
      <div class="form-item">
        <label class="form-label">快速选择</label>
        <div class="preset-list">
          <button
            v-for="preset in presets"
            :key="preset.model"
            class="preset-btn"
            :class="{ active: form.model === preset.model }"
            @click="applyPreset(preset)"
          >
            <span class="preset-name">{{ preset.label }}</span>
            <span class="preset-model">{{ preset.model }}</span>
          </button>
        </div>
      </div>
    </div>

    <template #footer>
      <el-button @click="close">取消</el-button>
      <el-button type="primary" @click="save">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { reactive, watch } from 'vue'
import { useConfigStore } from '../stores/config'

const props = defineProps({ visible: Boolean })
const emit = defineEmits(['update:visible'])

const configStore = useConfigStore()

const form = reactive({
  model: '',
  base_url: '',
  api_key: '',
  temperature: 0.2,
  top_p: 0.9
})

const presets = [
  { label: 'Nex-N2-Pro', model: 'nex-agi/Nex-N2-Pro', baseUrl: 'https://api.siliconflow.cn/v1' },
  { label: 'DeepSeek-V3', model: 'deepseek-ai/DeepSeek-V3', baseUrl: 'https://api.siliconflow.cn/v1' },
  { label: 'DeepSeek-R1', model: 'deepseek-ai/DeepSeek-R1', baseUrl: 'https://api.siliconflow.cn/v1' },
  { label: 'Qwen2.5-72B', model: 'Qwen/Qwen2.5-72B-Instruct', baseUrl: 'https://api.siliconflow.cn/v1' },
]

watch(() => props.visible, (val) => {
  if (val) {
    form.model = configStore.model
    form.base_url = configStore.baseUrl
    form.temperature = configStore.temperature
    form.top_p = configStore.topP
    form.api_key = ''
  }
})

function applyPreset(preset) {
  form.model = preset.model
  form.base_url = preset.baseUrl
}

async function save() {
  const payload = {}
  if (form.model) payload.model = form.model
  if (form.base_url) payload.base_url = form.base_url
  if (form.api_key.trim()) payload.api_key = form.api_key.trim()
  payload.temperature = form.temperature
  payload.top_p = form.top_p

  await configStore.updateConfig(payload)
  close()
}

function close() {
  emit('update:visible', false)
}
</script>

<style scoped>
.config-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.form-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.form-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--ink-dark);
  font-family: var(--font-serif);
}

.form-hint {
  font-size: 12px;
  color: var(--jade-green);
}

.form-row {
  display: flex;
  gap: 16px;
}

.form-half {
  flex: 1;
}

.preset-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.preset-btn {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: var(--paper-white);
  cursor: pointer;
  transition: all 0.2s;
  text-align: left;
}

.preset-btn:hover {
  border-color: var(--ink-wash);
}

.preset-btn.active {
  border-color: var(--seal-red);
  background: var(--seal-red-light);
}

.preset-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--ink-dark);
}

.preset-model {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
}
</style>
