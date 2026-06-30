import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiFetch } from '../utils/request'

export const useConfigStore = defineStore('config', () => {
  const model = ref('')
  const baseUrl = ref('')
  const temperature = ref(0.2)
  const topP = ref(0.9)
  const apiKeySet = ref(false)
  const contextWindow = ref(200000)
  const fontSize = ref(14)
  const theme = ref('system')
  const replyPreference = ref('')

  async function fetchConfig() {
    try {
      const res = await apiFetch('/api/config')
      const data = await res.json()
      model.value = data.model
      baseUrl.value = data.base_url
      temperature.value = data.temperature
      topP.value = data.top_p
      apiKeySet.value = data.api_key_set
      if (data.context_window) contextWindow.value = data.context_window
      if (data.font_size) fontSize.value = data.font_size
      if (data.theme) theme.value = data.theme
      if (data.reply_preference !== undefined) replyPreference.value = data.reply_preference
      applyTheme()
    } catch (e) {
      console.error('Failed to fetch config:', e)
    }
  }

  function applyTheme() {
    const root = document.documentElement
    if (theme.value === 'light') {
      root.setAttribute('data-theme', 'light')
      root.removeAttribute('data-dark')
    } else if (theme.value === 'dark') {
      root.setAttribute('data-theme', 'dark')
      root.setAttribute('data-dark', '')
    } else {
      // system — follows prefers-color-scheme
      root.removeAttribute('data-theme')
      const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches
      if (prefersDark) {
        root.setAttribute('data-dark', '')
      } else {
        root.removeAttribute('data-dark')
      }
    }
  }

  async function updateConfig(payload) {
    try {
      const res = await apiFetch('/api/config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
      const data = await res.json()
      if (data.status === 'ok') {
        await fetchConfig()
      }
      return data
    } catch (e) {
      console.error('Failed to update config:', e)
      return null
    }
  }

  return {
    model, baseUrl, temperature, topP, apiKeySet, contextWindow,
    fontSize, theme, replyPreference,
    fetchConfig, updateConfig, applyTheme,
  }
})
