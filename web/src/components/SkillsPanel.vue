<template>
  <div class="skills-panel">
    <div class="skills-header">
      <span class="skills-title">技能</span>
      <button class="add-btn" @click="startNew" title="新建技能">+</button>
    </div>

    <!-- Active skills for current task -->
    <div v-if="agentStore.activeSkills.length" class="active-skills">
      <div class="active-label">当前任务激活</div>
      <div
        v-for="s in agentStore.activeSkills"
        :key="'active-' + s.name"
        class="active-skill-badge"
        :title="s.description"
      >
        <span class="active-dot"></span>
        <span class="active-name">{{ s.name }}</span>
      </div>
    </div>

    <!-- Search -->
    <input
      v-model="searchQuery"
      class="search-input"
      placeholder="搜索技能..."
    />

    <!-- List -->
    <div v-if="!activeSkill && !editingNew" class="skill-list">
      <div v-if="loading" class="hint">加载中...</div>
      <div v-else-if="filteredSkills.length === 0 && skills.length > 0" class="hint">无匹配技能</div>
      <div v-else-if="skills.length === 0" class="hint">暂无技能，点击 + 创建</div>
      <div
        v-for="s in filteredSkills"
        :key="s.name"
        class="skill-item"
        @click="openSkill(s.name)"
      >
        <div class="skill-name">{{ s.name }}</div>
        <div class="skill-desc">{{ s.description || '(无描述)' }}</div>
      </div>
    </div>

    <!-- Skill test section -->
    <div v-if="!activeSkill && !editingNew" class="skill-test-section">
      <div class="skill-test-toggle" @click="testOpen = !testOpen">
        <span class="toggle-arrow">{{ testOpen ? '▾' : '▸' }}</span>
        <span>测试匹配</span>
      </div>
      <div v-show="testOpen" class="skill-test-body">
        <input
          v-model="testQuery"
          class="test-input"
          placeholder="输入文本测试技能匹配..."
          @keydown.enter="testMatch"
        />
        <button v-if="testQuery.trim()" class="test-btn" @click="testMatch" :disabled="testLoading">
          {{ testLoading ? '匹配中...' : '测试' }}
        </button>
        <div v-if="testResults.length" class="test-results">
          <div v-for="r in testResults" :key="r.name" class="test-result-item">
            <span class="test-result-dot"></span>
            <span class="test-result-name">{{ r.name }}</span>
            <span class="test-result-desc">{{ r.description }}</span>
          </div>
        </div>
        <div v-else-if="testDone && !testLoading" class="test-no-match">
          无匹配技能
        </div>
      </div>
    </div>

    <!-- Editor -->
    <div v-if="activeSkill || editingNew" class="skill-editor">
      <div class="editor-row">
        <input
          v-model="editName"
          class="field name-field"
          placeholder="skill-name"
          :disabled="!editingNew"
        />
      </div>
      <div class="editor-row">
        <input
          v-model="editDescription"
          class="field desc-field"
          placeholder="简短描述..."
        />
      </div>
      <textarea
        v-model="editContent"
        class="content-area"
        placeholder="# Skill 名称

## 何时使用
...

## 步骤
1. ...
"
      />
      <div class="editor-actions">
        <button v-if="activeSkill && !editingNew" class="btn btn-danger" @click="deleteSkill">删除</button>
        <button class="btn btn-ghost" @click="closeEditor">取消</button>
        <button
          class="btn btn-primary"
          :disabled="!editName || !editContent"
          @click="saveSkill"
        >{{ editingNew ? '创建' : '保存' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useAgentStore } from '../stores/agent'

const agentStore = useAgentStore()
const skills = ref([])
const loading = ref(false)
const activeSkill = ref(null)
const editingNew = ref(false)
const searchQuery = ref('')

const filteredSkills = computed(() => {
  if (!searchQuery.value) return skills.value
  const q = searchQuery.value.toLowerCase()
  return skills.value.filter(s =>
    s.name.toLowerCase().includes(q) ||
    (s.description || '').toLowerCase().includes(q)
  )
})

const editName = ref('')
const editDescription = ref('')
const editContent = ref('')

// Skill test
const testOpen = ref(false)
const testQuery = ref('')
const testResults = ref([])
const testDone = ref(false)
const testLoading = ref(false)

async function testMatch() {
  if (!testQuery.value.trim() || testLoading.value) return
  testLoading.value = true
  testDone.value = false
  testResults.value = []
  try {
    const res = await fetch('/api/skills/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: testQuery.value.trim() }),
    })
    const data = await res.json()
    testResults.value = data.matched || []
    testDone.value = true
  } catch {
    testDone.value = true
  } finally {
    testLoading.value = false
  }
}

async function fetchSkills() {
  loading.value = true
  try {
    const res = await fetch('/api/skills')
    const data = await res.json()
    skills.value = data.skills || []
  } catch (e) {
    console.error('Failed to fetch skills:', e)
  } finally {
    loading.value = false
  }
}

async function openSkill(name) {
  editingNew.value = false
  activeSkill.value = name
  try {
    const res = await fetch(`/api/skills/${encodeURIComponent(name)}`)
    if (!res.ok) throw new Error('Not found')
    const data = await res.json()
    editName.value = data.name
    editDescription.value = data.description || ''
    editContent.value = data.content
  } catch (e) {
    console.error('Failed to load skill:', e)
    activeSkill.value = null
  }
}

const NEW_SKILL_TEMPLATE = `---\nname: \ndescription: \"\"\n---\n# \n\n## 何时使用\n\n\n## 步骤\n1. \n2. \n3. \n\n## 注意事项\n\n`

function startNew() {
  editingNew.value = true
  activeSkill.value = null
  editName.value = ''
  editDescription.value = ''
  editContent.value = NEW_SKILL_TEMPLATE
}

function closeEditor() {
  activeSkill.value = null
  editingNew.value = false
}

async function saveSkill() {
  const body = {
    name: editName.value.trim(),
    description: editDescription.value.trim(),
    content: editContent.value,
  }
  try {
    let res
    if (editingNew.value) {
      res = await fetch('/api/skills', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
    } else {
      res = await fetch(`/api/skills/${encodeURIComponent(activeSkill.value)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
    }
    if (!res.ok) {
      const err = await res.json()
      alert(err.detail || '保存失败')
      return
    }
    await fetchSkills()
    if (editingNew.value) {
      editingNew.value = false
      activeSkill.value = editName.value.trim()
    }
  } catch (e) {
    console.error('Failed to save skill:', e)
    alert('保存失败: ' + e.message)
  }
}

async function deleteSkill() {
  if (!activeSkill.value) return
  if (!confirm(`确定删除 "${activeSkill.value}" 吗？`)) return
  try {
    await fetch(`/api/skills/${encodeURIComponent(activeSkill.value)}`, { method: 'DELETE' })
    closeEditor()
    await fetchSkills()
  } catch (e) {
    console.error('Failed to delete skill:', e)
    alert('删除失败: ' + e.message)
  }
}

fetchSkills()
</script>

<style scoped>
.skills-panel {
  font-size: 12px;
}

.skills-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.skills-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-dark);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.add-btn {
  width: 20px;
  height: 20px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: transparent;
  color: var(--ink-medium);
  font-size: 14px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
  padding: 0;
}
.add-btn:hover { background: var(--paper-aged); color: var(--ink-dark); }

/* Active skills for current task */
.active-skills {
  margin-bottom: 8px;
  padding: 6px 8px;
  background: rgba(74, 158, 110, 0.06);
  border: 1px solid rgba(74, 158, 110, 0.2);
  border-radius: 3px;
}

.active-label {
  font-size: 9px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--jade-green, #4a9e6e);
  font-weight: 600;
  margin-bottom: 4px;
}

.active-skill-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  margin: 2px 4px 2px 0;
  background: var(--paper-white);
  border: 1px solid rgba(74, 158, 110, 0.3);
  border-radius: 10px;
  font-size: 10px;
  cursor: default;
}

.active-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--jade-green, #4a9e6e);
  flex-shrink: 0;
  animation: pulse-dot 2s ease-in-out infinite;
}

@keyframes pulse-dot {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.active-name {
  font-family: var(--font-mono);
  color: var(--ink-dark);
  font-weight: 500;
}

.search-input {
  width: 100%;
  background: var(--paper-white);
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  padding: 3px 6px;
  font-size: 10px;
  color: var(--ink-dark);
  outline: none;
  margin-bottom: 4px;
  font-family: var(--font-sans);
}
.search-input:focus { border-color: var(--ink-wash); }
.search-input::placeholder { color: var(--ink-light); }

.hint {
  color: var(--ink-light);
  font-style: italic;
  padding: 4px 0;
  font-size: 11px;
}

/* Skill list */
.skill-list {
  max-height: 200px;
  overflow-y: auto;
}

.skill-item {
  padding: 5px 0;
  cursor: pointer;
  border-bottom: 1px solid var(--ink-faint);
}
.skill-item:hover { color: var(--ink-dark); }
.skill-item:hover .skill-name { color: var(--mountain-blue); }

.skill-name {
  font-size: 11px;
  font-weight: 600;
  font-family: var(--font-mono);
  color: var(--ink-medium);
}
.skill-desc {
  font-size: 10px;
  color: var(--ink-light);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Editor */
.skill-editor {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.editor-row {
  display: flex;
  gap: 4px;
}

.field {
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  padding: 3px 6px;
  font-size: 11px;
  color: var(--ink-dark);
  background: var(--paper-white);
  outline: none;
  font-family: var(--font-mono);
}
.field:disabled {
  background: var(--paper-aged);
  color: var(--ink-light);
  cursor: not-allowed;
}
.name-field { flex: 1; }
.desc-field { flex: 1; }

.content-area {
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  padding: 6px;
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--ink-dark);
  background: var(--paper-white);
  resize: vertical;
  min-height: 120px;
  line-height: 1.5;
  outline: none;
}

.editor-actions {
  display: flex;
  gap: 6px;
  justify-content: flex-end;
}

.btn {
  padding: 2px 10px;
  border-radius: 2px;
  font-size: 11px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.15s;
}

.btn-primary {
  background: var(--ink-dark);
  color: var(--paper-white);
  border-color: var(--ink-dark);
}
.btn-primary:hover { background: var(--ink-black); }
.btn-primary:disabled { opacity: 0.35; cursor: not-allowed; }

.btn-ghost {
  background: transparent;
  color: var(--ink-medium);
  border-color: var(--ink-faint);
}
.btn-ghost:hover { background: var(--paper-aged); }

.btn-danger {
  background: transparent;
  color: var(--seal-red);
  border-color: rgba(196,70,58,0.3);
  margin-right: auto;
}
.btn-danger:hover { background: rgba(196,70,58,0.1); }

/* Skill test section */
.skill-test-section {
  margin-top: 8px;
  border-top: 1px solid var(--ink-faint);
  padding-top: 6px;
}

.skill-test-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
  font-size: 11px;
  color: var(--ink-light);
  padding: 3px 0;
}

.skill-test-toggle:hover {
  color: var(--ink-medium);
}

.toggle-arrow {
  font-size: 10px;
  width: 10px;
  flex-shrink: 0;
}

.skill-test-body {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 6px 0 2px;
  align-items: flex-start;
}

.test-input {
  flex: 1;
  min-width: 120px;
  padding: 4px 8px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  font-size: 11px;
  color: var(--ink-dark);
  background: var(--paper-white);
  outline: none;
  font-family: var(--font-sans);
}

.test-input:focus {
  border-color: var(--ink-wash);
}

.test-btn {
  padding: 4px 10px;
  border: 1px solid var(--mountain-blue);
  border-radius: 2px;
  background: transparent;
  color: var(--mountain-blue);
  font-size: 10px;
  cursor: pointer;
  flex-shrink: 0;
}

.test-btn:hover {
  background: rgba(90, 122, 138, 0.08);
}

.test-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.test-results {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.test-result-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 6px;
  background: rgba(74, 158, 110, 0.06);
  border-radius: 2px;
  font-size: 11px;
}

.test-result-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--jade-green, #4a9e6e);
  flex-shrink: 0;
}

.test-result-name {
  font-family: var(--font-mono);
  font-weight: 600;
  color: var(--ink-dark);
}

.test-result-desc {
  color: var(--ink-light);
  font-size: 10px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.test-no-match {
  width: 100%;
  font-size: 11px;
  color: var(--ink-light);
  font-style: italic;
  padding: 4px 0;
}
</style>
