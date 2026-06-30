<template>
  <div class="panel-section">
    <div class="panel-title">当前计划</div>

    <!-- Progress bar -->
    <div v-if="todos.length > 0" class="plan-progress-row">
      <div class="plan-progress-bg">
        <div class="plan-progress-fill" :style="{ width: progressPercent + '%' }"></div>
      </div>
      <span class="plan-progress-label">完成 {{ completedCount }}/{{ todos.length }}</span>
    </div>

    <div v-if="todos.length === 0 && !addingNew" class="panel-empty">暂无计划</div>
    <div v-else class="todo-list">
      <div v-for="(todo, i) in todos" :key="i" class="todo-item" :class="`todo-${todo.status}`" >
        <span class="todo-mark">
          {{ todo.status === 'completed' ? '✓' : todo.status === 'in_progress' ? '›' : '·' }}
        </span>
        <div class="todo-body">
          <span class="todo-content" :class="{ 'todo-done-text': todo.status === 'completed' }">
            {{ todo.content }}
          </span>
          <span v-if="todo.activeForm" class="todo-active">
            {{ todo.activeForm }}
          </span>
        </div>

      </div>
    </div>


  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useAgentStore } from '../stores/agent'

const agentStore = useAgentStore()
const todos = computed({
  get: () => agentStore.memory.todos || [],
  set: (val) => agentStore.updateMemory({ todos: val })
})

const completedCount = computed(() => todos.value.filter(t => t.status === 'completed').length)
const progressPercent = computed(() => {
  if (todos.value.length === 0) return 0
  return Math.round((completedCount.value / todos.value.length) * 100)
})

</script>

<style scoped>
.panel-empty {
  color: var(--ink-light);
  font-size: 12px;
  padding: 8px 0;
}

/* Progress bar */
.plan-progress-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.plan-progress-bg {
  flex: 1;
  height: 3px;
  background: var(--ink-faint);
  border-radius: 2px;
  overflow: hidden;
}

.plan-progress-fill {
  height: 100%;
  border-radius: 2px;
  background: var(--jade-green, #4a9e6e);
  transition: width 0.3s ease;
  min-width: 0;
}

.plan-progress-label {
  font-size: 10px;
  font-family: var(--font-mono);
  color: var(--ink-light);
  white-space: nowrap;
}

/* Todo list */
.todo-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.todo-item {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  padding: 7px 8px;
  border-radius: 2px;
  background: var(--paper-white);
  font-size: 12px;
  border: 1px solid var(--ink-faint);
  transition: background 0.12s;
}
.todo-item:hover {
  background: var(--paper-aged);
}

.todo-in_progress {
  border-left: 3px solid var(--mountain-blue);
}

.todo-completed {
  opacity: 0.55;
}

.todo-mark {
  flex-shrink: 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--ink-medium);
  font-family: var(--font-serif);
  width: 14px;
  text-align: center;
}

.todo-in_progress .todo-mark {
  color: var(--mountain-blue);
}

.todo-completed .todo-mark {
  color: var(--jade-green);
}

.todo-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.todo-content {
  color: var(--ink-dark);
  word-break: break-word;
}

.todo-done-text {
  text-decoration: line-through;
  color: var(--ink-light);
}

.todo-active {
  font-size: 11px;
  color: var(--mountain-blue);
  font-style: italic;
}


</style>
