import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useStatsStore = defineStore('stats', () => {
  const inputTokens = ref(0)
  const outputTokens = ref(0)
  const totalCost = ref(0)
  const steps = ref(0)
  const cacheHitRate = ref(0)
  const contextTokens = ref(0)

  function update(stats) {
    if (stats.input_tokens !== undefined) inputTokens.value = stats.input_tokens
    if (stats.output_tokens !== undefined) outputTokens.value = stats.output_tokens
    if (stats.total_cost !== undefined) totalCost.value = stats.total_cost
    if (stats.steps !== undefined) steps.value = stats.steps
    if (stats.cache_hit_rate !== undefined) cacheHitRate.value = stats.cache_hit_rate
    if (stats.context_tokens !== undefined) contextTokens.value = stats.context_tokens
  }

  function reset() {
    inputTokens.value = 0
    outputTokens.value = 0
    totalCost.value = 0
    steps.value = 0
    cacheHitRate.value = 0
    contextTokens.value = 0
  }

  const totalTokens = () => inputTokens.value + outputTokens.value

  return {
    inputTokens, outputTokens, totalCost, steps, cacheHitRate, contextTokens,
    update, reset, totalTokens,
  }
})
