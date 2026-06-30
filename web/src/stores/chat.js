import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useChatStore = defineStore('chat', () => {
  const messages = ref([])
  const thinking = ref(false)
  const streaming = ref(false)
  let _msgId = 0

  function addMessage(role, content) {
    // Remove streaming placeholders when a real response arrives
    messages.value = messages.value.filter(m => !m.streaming)
    // For error messages, also remove thinking placeholders
    if (role === 'error') {
      messages.value = messages.value.filter(m => m.role !== 'thinking')
    }
    thinking.value = false
    streaming.value = false
    messages.value.push({ id: ++_msgId, role, content, timestamp: Date.now() })
  }

  /**
   * Append reasoning text (from thinking_delta) into the current thinking message.
   * Replaces the immediate-thinking placeholder if it exists.
   */
  function appendThinkingDelta(content) {
    thinking.value = true
    // Find most recent thinking (from current turn, not old ones from previous turns)
    let idx = -1
    for (let i = messages.value.length - 1; i >= 0; i--) {
      if (messages.value[i].immediate || messages.value[i].role === 'thinking') {
        idx = i
        break
      }
    }
    const msg = {
      id: idx >= 0 ? messages.value[idx].id : ++_msgId,
      role: 'thinking',
      content: (idx >= 0 && messages.value[idx].content
        ? messages.value[idx].content + content
        : content),
      timestamp: Date.now(),
    }
    if (idx >= 0) {
      messages.value[idx] = msg
    } else {
      messages.value.push(msg)
    }
  }

  /**
   * Append content text (from text_delta) into a streaming agent message.
   * Creates one on first call.
   */
  function appendTextDelta(content) {
    streaming.value = true
    // Keep thinking bubble visible — don't filter it out

    const idx = messages.value.findIndex(m => m.streaming)
    if (idx >= 0) {
      messages.value[idx].content += content
    } else {
      messages.value.push({
        id: ++_msgId,
        role: 'agent',
        content,
        streaming: true,
        timestamp: Date.now(),
      })
    }
  }

  /**
   * Called when 'done' event arrives — remove streaming placeholder.
   * The real agent message is sent via the 'final' event from the runner.
   */
  function finalizeStream() {
    // Remove streaming placeholders
    messages.value = messages.value.filter(m => !m.streaming)
    // Remove empty thinking placeholders (never filled by backend)
    messages.value = messages.value.filter(m => !(m.role === 'thinking' && !m.content))
    // Remove commentary lines (transient status messages)
    messages.value = messages.value.filter(m => m.role !== 'commentary')
    // Mark remaining thinking as 'thinking_done' so new turns don't append to them
    for (const m of messages.value) {
      if (m.role === 'thinking') {
        m.role = 'thinking_done'
      }
    }
    thinking.value = false
    streaming.value = false
  }

  function addThinking(content) {
    thinking.value = true
    // Replace the immediate-thinking placeholder if it exists
    let idx = -1
    for (let i = messages.value.length - 1; i >= 0; i--) {
      if (messages.value[i].immediate) {
        idx = i
        break
      }
    }
    const msg = {
      id: idx >= 0 ? messages.value[idx].id : ++_msgId,
      role: 'thinking',
      content,
      timestamp: Date.now()
    }
    if (idx >= 0) {
      messages.value[idx] = msg
    } else {
      messages.value.push(msg)
    }
  }

  function addToolCall(event) {
    thinking.value = false
    streaming.value = false
    // Clean up streaming placeholders before showing tool card, but keep thinking
    messages.value = messages.value.filter(m => !m.streaming)
    // Clear immediate flag on thinking messages so they show the collapsible card
    for (const m of messages.value) {
      if (m.role === 'thinking') {
        m.immediate = false
      }
    }
    messages.value.push({
      id: ++_msgId,
      role: 'tool',
      name: event.name,
      args: event.args,
      result: null,
      status: 'running',
      step: event.step,
      timestamp: Date.now()
    })
  }

  function updateToolResult(event) {
    // Find the last running tool call with matching name
    for (let i = messages.value.length - 1; i >= 0; i--) {
      const msg = messages.value[i]
      if (msg.role === 'tool' && msg.name === event.name && msg.status === 'running') {
        msg.result = event.result
        msg.status = 'done'
        msg.duration = event.duration_ms
        break
      }
    }
  }

  function appendToolOutput(name, content) {
    for (let i = messages.value.length - 1; i >= 0; i--) {
      const msg = messages.value[i]
      if (msg.role === 'tool' && msg.name === name && msg.status === 'running') {
        if (!msg.streamOutput) msg.streamOutput = ''
        msg.streamOutput += content
        break
      }
    }
  }

  function clear() {
    messages.value = []
    thinking.value = false
    streaming.value = false
    _msgId = 0
  }

  /**
   * Restore chat messages from a saved session's history array.
   * Maps backend roles (user/assistant/tool) to UI roles (user/agent/tool).
   */
  // Tools that should NOT appear as cards in the chat stream
  const HIDDEN_TOOLS = new Set(['TodoWrite'])

  function addCommentary(content) {
    // Don't add duplicate consecutive commentaries
    const last = messages.value[messages.value.length - 1]
    if (last && last.role === 'commentary' && last.content === content) return
    messages.value.push({
      id: ++_msgId,
      role: 'commentary',
      content,
      timestamp: Date.now(),
    })
  }

  function restoreFromSession(history) {
    clear()
    if (!Array.isArray(history)) return
    for (const entry of history) {
      const ts = entry.created_at ? new Date(entry.created_at).getTime() : Date.now()
      if (entry.role === 'user') {
        messages.value.push({ id: ++_msgId, role: 'user', content: entry.content, timestamp: ts })
      } else if (entry.role === 'assistant') {
        messages.value.push({ id: ++_msgId, role: 'agent', content: entry.content, timestamp: ts })
      } else if (entry.role === 'tool') {
        if (HIDDEN_TOOLS.has(entry.name || 'unknown')) continue
        messages.value.push({
          id: ++_msgId,
          role: 'tool',
          name: entry.name || 'unknown',
          args: entry.args || {},
          result: entry.content || null,
          status: 'done',
          timestamp: ts,
        })
      }
    }
  }

  return {
    messages,
    thinking,
    streaming,
    addMessage,
    appendThinkingDelta,
    appendTextDelta,
    finalizeStream,
    addThinking,
    addToolCall,
    updateToolResult,
    appendToolOutput,
    addCommentary,
    clear,
    restoreFromSession,
  }
})
