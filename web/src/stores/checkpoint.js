import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiFetch } from '../utils/request'

export const useCheckpointStore = defineStore('checkpoint', () => {
  const checkpoints = ref([])

  function set(list) {
    checkpoints.value = list || []
  }

  function clear() {
    checkpoints.value = []
  }

  async function fetchCheckpoints() {
    try {
      const res = await apiFetch('/api/checkpoints')
      const data = await res.json()
      checkpoints.value = data.checkpoints || []
    } catch {
      checkpoints.value = []
    }
  }

  async function rollback(id) {
    try {
      const res = await apiFetch('/api/checkpoints/rollback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      })
      const data = await res.json()
      if (data.status === 'ok') {
        await fetchCheckpoints()
      }
      return data
    } catch (e) {
      return { status: 'error', message: e.message }
    }
  }

  return { checkpoints, set, clear, fetchCheckpoints, rollback }
})
