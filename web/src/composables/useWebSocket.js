import { ref, onUnmounted } from 'vue'
import { useChatStore } from '../stores/chat'
import { useAgentStore } from '../stores/agent'
import { useStatsStore } from '../stores/stats'
import { useSessionStore } from '../stores/session'
import { useCheckpointStore } from '../stores/checkpoint'

export function useWebSocket() {
  const ws = ref(null)
  const connected = ref(false)
  const reconnectTimer = ref(null)
  const reconnectDelay = ref(1000) // start at 1s, doubles up to 30s
  const MAX_RECONNECT_DELAY = 30000

  const chatStore = useChatStore()
  const agentStore = useAgentStore()
  const statsStore = useStatsStore()
  const sessionStore = useSessionStore()
  const checkpointStore = useCheckpointStore()

  function connect() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws`
    console.log('[WS] Connecting to', wsUrl)

    ws.value = new WebSocket(wsUrl)

    ws.value.onopen = () => {
      console.log('[WS] ✅ Connected')
      connected.value = true
      reconnectDelay.value = 1000 // reset backoff
      if (reconnectTimer.value) {
        clearTimeout(reconnectTimer.value)
        reconnectTimer.value = null
      }
      // Refresh agent context and checkpoints on every connection
      agentStore.fetchContext()
      checkpointStore.fetchCheckpoints()
    }

    ws.value.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data)
        console.log('[WS] 📨 Event received:', event.type, event)
        handleEvent(event)
      } catch (err) {
        console.error('[WS] Parse error:', err, 'raw:', e.data)
      }
    }

    ws.value.onclose = (e) => {
      console.log('[WS] ❌ Closed, code:', e.code, 'reason:', e.reason)
      connected.value = false
      // Exponential backoff: 1s → 2s → 4s → … → 30s max
      const delay = reconnectDelay.value
      reconnectDelay.value = Math.min(delay * 2, MAX_RECONNECT_DELAY)
      reconnectTimer.value = setTimeout(() => connect(), delay)
    }

    ws.value.onerror = (err) => {
      console.error('[WS] Error:', err)
    }
  }

  // Tools that should NOT appear as cards in the chat stream.
  // Their output is shown elsewhere (e.g. PlanPanel for TodoWrite).
  const HIDDEN_TOOLS = new Set(['TodoWrite'])

  function handleEvent(event) {
    console.log('[WS] Handling event type:', event.type)
    switch (event.type) {
      case 'thinking_delta':
        chatStore.appendThinkingDelta(event.content)
        break
      case 'text_delta':
        chatStore.appendTextDelta(event.content)
        break
      case 'thinking':
        console.log('[WS] → addThinking, content length:', event.content?.length)
        chatStore.addThinking(event.content)
        break
      case 'tool_start':
        if (HIDDEN_TOOLS.has(event.name)) {
          console.log('[WS] HIDDEN tool_start:', event.name, event.args)
          break
        }
        console.log('[WS] → addToolCall:', event.name, event.args)
        chatStore.addToolCall(event)
        agentStore.setCurrentAction(event.name)
        break
      case 'tool_result':
        if (HIDDEN_TOOLS.has(event.name)) {
          console.log('[WS] HIDDEN tool_result:', event.name)
          break
        }
        console.log('[WS] → updateToolResult:', event.name, 'result length:', event.result?.length)
        chatStore.updateToolResult(event)
        break
      case 'final':
        console.log('[WS] → addMessage(agent), content length:', event.content?.length)
        chatStore.addMessage('agent', event.content)
        break
      case 'memory':
        console.log('[WS] → updateMemory')
        agentStore.updateMemory(event)
        break
      case 'stats':
        console.log('[WS] → updateStats')
        statsStore.update(event)
        break
      case 'checkpoint':
        console.log('[WS] → updateCheckpoints, count:', event.checkpoints?.length)
        checkpointStore.set(event.checkpoints)
        break
      case 'skills_loaded':
        console.log('[WS] → setActiveSkills, count:', event.skills?.length)
        agentStore.setActiveSkills(event.skills)
        break
      case 'done':
        console.log('[WS] → finalizeStream + setIdle, status:', event.status)
        chatStore.finalizeStream()
        agentStore.setCurrentAction('')
        agentStore.setIdle()
        sessionStore.fetchSessions('active')
        break
      case 'error':
        console.log('[WS] → setError:', event.message)
        agentStore.setError(event.message)
        chatStore.addMessage('error', event.message)
        break
      case 'tool_output_delta':
        chatStore.appendToolOutput(event.name, event.content)
        break
      case 'commentary':
        chatStore.addCommentary(event.content)
        break
      default:
        console.warn('[WS] Unknown event type:', event.type)
    }
  }

  function disconnect() {
    if (reconnectTimer.value) {
      clearTimeout(reconnectTimer.value)
    }
    if (ws.value) {
      ws.value.close()
    }
  }

  onUnmounted(() => disconnect())

  return { ws, connected, connect, disconnect }
}
