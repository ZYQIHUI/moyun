import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { apiFetch } from '../utils/request'

export const useSessionStore = defineStore('session', () => {
  const sessions = ref([])      // active sessions
  const archived = ref([])      // archived sessions
  const trash = ref([])         // trashed sessions
  const currentId = ref(null)   // currently loaded session id
  const loading = ref(false)

  const hasTrash = computed(() => trash.value.length > 0)

  async function fetchSessions(filter = 'active', projectId = null) {
    loading.value = true
    try {
      let url = `/api/sessions?filter=${filter}`
      if (projectId) url += `&project_id=${projectId}`
      const res = await apiFetch(url)
      const data = await res.json()
      if (filter === 'active') sessions.value = data
      else if (filter === 'archived') archived.value = data
      else if (filter === 'trash') trash.value = data
      return data
    } catch (e) {
      console.error(`[session] fetchSessions(${filter}) failed:`, e)
      return []
    } finally {
      loading.value = false
    }
  }

  /** Fetch active sessions for a specific project */
  async function fetchSessionsByProject(projectId) {
    return fetchSessions('active', projectId)
  }

  async function fetchAll() {
    await Promise.all([
      fetchSessions('active'),
      fetchSessions('archived'),
      fetchSessions('trash'),
    ])
  }

  async function createSession(projectId = null) {
    try {
      const body = projectId ? JSON.stringify({ project_id: projectId }) : undefined
      const res = await apiFetch('/api/sessions', {
        method: 'POST',
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body,
      })
      if (res.ok) {
        const data = await res.json()
        await fetchSessions('active')
        return data.id
      }
    } catch (e) {
      console.error('[session] createSession failed:', e)
    }
    return null
  }

  async function loadSession(id) {
    try {
      const res = await apiFetch(`/api/sessions/${id}`)
      if (!res.ok) return null
      const data = await res.json()
      currentId.value = id
      return data
    } catch (e) {
      console.error('[session] loadSession failed:', e)
      return null
    }
  }

  async function changeStatus(id, status) {
    try {
      await apiFetch(`/api/sessions/${id}/status`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      })
      // Refresh all lists
      await fetchAll()
    } catch (e) {
      console.error('[session] changeStatus failed:', e)
    }
  }

  async function archiveSession(id) {
    await changeStatus(id, 'archived')
    if (currentId.value === id) currentId.value = null
  }

  async function trashSession(id) {
    await changeStatus(id, 'trash')
    if (currentId.value === id) currentId.value = null
  }

  async function restoreSession(id) {
    await changeStatus(id, 'active')
  }

  async function permanentDelete(id) {
    try {
      await apiFetch(`/api/sessions/${id}`, { method: 'DELETE' })
      await fetchSessions('trash')
    } catch (e) {
      console.error('[session] permanentDelete failed:', e)
    }
  }

  async function emptyTrash() {
    const ids = trash.value.map(s => s.id)
    for (const id of ids) {
      try {
        await apiFetch(`/api/sessions/${id}`, { method: 'DELETE' })
      } catch (e) {
        console.error(`[session] emptyTrash: failed to delete ${id}`, e)
      }
    }
    trash.value = []
  }

  async function renameSession(id, newTitle) {
    try {
      await apiFetch(`/api/sessions/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task: newTitle }),
      })
      await fetchAll()
    } catch (e) {
      console.error('[session] renameSession failed:', e)
    }
  }

  async function togglePin(id, pinned) {
    try {
      await apiFetch(`/api/sessions/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pinned }),
      })
      await fetchAll()
    } catch (e) {
      console.error('[session] togglePin failed:', e)
    }
  }

  async function setGroup(id, group) {
    try {
      await apiFetch(`/api/sessions/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ group }),
      })
      await fetchAll()
    } catch (e) {
      console.error('[session] setGroup failed:', e)
    }
  }

  async function exportSession(id) {
    try {
      const res = await apiFetch(`/api/sessions/${id}/export`)
      const data = await res.json()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `session-${data.id}.json`
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      console.error('[session] exportSession failed:', e)
    }
  }

  return {
    sessions,
    archived,
    trash,
    currentId,
    loading,
    hasTrash,
    fetchSessions,
    fetchSessionsByProject,
    fetchAll,
    createSession,
    loadSession,
    archiveSession,
    trashSession,
    restoreSession,
    permanentDelete,
    emptyTrash,
    renameSession,
    togglePin,
    setGroup,
    exportSession,
  }
})
