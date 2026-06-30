import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiFetch } from '../utils/request'

export const useAgentStore = defineStore('agent', () => {
  const status = ref('idle') // idle | running | error
  const memory = ref({ task: '', files: [], todos: [], notes: [] })
  const error = ref('')
  const currentAction = ref('')
  const activeSkills = ref([])
  const context = ref({
    workdir: '',
    scope_root: '',
    is_git_repo: false,
    branch: '',
    tools: [],
    tool_count: 0,
  })

  function setRunning() {
    status.value = 'running'
    error.value = ''
    activeSkills.value = []
  }

  function setIdle() {
    status.value = 'idle'
    currentAction.value = ''
  }

  function setCurrentAction(action) {
    currentAction.value = action
  }

  function setError(msg) {
    status.value = 'error'
    error.value = msg
  }

  function updateMemory(mem) {
    if (mem.task !== undefined) memory.value.task = mem.task
    if (mem.files) memory.value.files = mem.files
    if (mem.todos) memory.value.todos = mem.todos
    if (mem.notes) memory.value.notes = mem.notes
  }

  function resetMemory() {
    memory.value = { task: '', files: [], todos: [], notes: [] }
    activeSkills.value = []
  }

  function setActiveSkills(skills) {
    activeSkills.value = skills || []
  }

  async function fetchContext() {
    try {
      const res = await apiFetch('/api/context')
      if (res.ok) {
        context.value = await res.json()
      }
    } catch (e) {
      console.warn('[agent] fetchContext failed:', e)
    }
  }

  return {
    status, memory, error, currentAction, context, activeSkills,
    setRunning, setIdle, setError, setCurrentAction,
    updateMemory, resetMemory, setActiveSkills, fetchContext,
  }
})
