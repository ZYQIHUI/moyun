import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { apiFetch } from '../utils/request'

export const useProviderStore = defineStore('provider', () => {
  const providers = ref([])
  const activeId = ref(null)
  const loading = ref(false)

  const activeProvider = computed(() =>
    providers.value.find(p => p.id === activeId.value) || null
  )

  async function fetchProviders() {
    loading.value = true
    try {
      const res = await apiFetch('/api/providers')
      const data = await res.json()
      providers.value = data.providers || []
      activeId.value = data.active_id || null
    } catch (e) {
      console.error('[ProviderStore] fetch failed:', e)
    } finally {
      loading.value = false
    }
  }

  async function addProvider(provider) {
    try {
      const res = await apiFetch('/api/providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(provider),
      })
      if (res.ok) {
        const data = await res.json()
        await fetchProviders()
        return data.provider_id || true
      }
    } catch (e) {
      console.error('[ProviderStore] add failed:', e)
    }
    return false
  }

  async function deleteProvider(id) {
    try {
      const res = await apiFetch(`/api/providers/${id}`, { method: 'DELETE' })
      if (res.ok) {
        await fetchProviders()
        return true
      }
    } catch (e) {
      console.error('[ProviderStore] delete failed:', e)
    }
    return false
  }

  async function updateProvider(id, updates) {
    try {
      const res = await apiFetch('/api/providers/' + id, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      })
      if (res.ok) {
        await fetchProviders()
        return true
      }
    } catch (e) {
      console.error('[ProviderStore] update failed:', e)
    }
    return false
  }

  async function setActive(id, model) {
    try {
      const body = { id }
      if (model) body.model = model
      const res = await apiFetch('/api/providers/active', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (res.ok) {
        await fetchProviders()
        return true
      }
    } catch (e) {
      console.error('[ProviderStore] setActive failed:', e)
    }
    return false
  }

  async function testProvider(body) {
    try {
      const res = await apiFetch('/api/providers/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      return await res.json()
    } catch (e) {
      return { status: 'error', detail: e.message }
    }
  }

  async function toggleProvider(id) {
    try {
      const res = await apiFetch(`/api/providers/${id}/toggle`, { method: 'PUT' })
      if (res.ok) {
        await fetchProviders()
        return true
      }
    } catch (e) {
      console.error('[ProviderStore] toggle failed:', e)
    }
    return false
  }

  return {
    providers,
    activeId,
    loading,
    activeProvider,
    fetchProviders,
    addProvider,
    deleteProvider,
    updateProvider,
    setActive,
    testProvider,
    toggleProvider,
  }
})
