import { defineStore } from 'pinia'
import { ref } from 'vue'
import { apiFetch } from '../utils/request'

export const useProjectStore = defineStore('project', () => {
  const projects = ref([])
  const activeId = ref(null)
  const currentProject = ref(null)

  async function fetchProjects() {
    try {
      const res = await apiFetch('/api/projects')
      if (res.ok) {
        const data = await res.json()
        projects.value = data.projects || []
        activeId.value = data.active_id
      }
    } catch (e) {
      console.warn('[project] fetchProjects failed:', e)
    }
  }

  async function createProject(name, path, createDir = false) {
    const res = await apiFetch('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, path, create: createDir })
    })
    if (!res.ok) {
      const err = await res.json()
      throw new Error(err.detail || 'Failed to create project')
    }
    await fetchProjects()
  }

  async function openProject(id) {
    const res = await apiFetch(`/api/projects/${id}/open`, { method: 'PUT' })
    if (res.ok) {
      activeId.value = id
      const data = await res.json()
      currentProject.value = data.project
      await fetchProjects()
    }
  }

  async function trashProject(id) {
    await apiFetch(`/api/projects/${id}/trash`, { method: 'PUT' })
    await fetchProjects()
  }

  async function restoreProject(id) {
    await apiFetch(`/api/projects/${id}/restore`, { method: 'PUT' })
    await fetchProjects()
  }

  async function deletePermanently(id) {
    await apiFetch(`/api/projects/${id}`, { method: 'DELETE' })
    await fetchProjects()
  }

  async function fetchTrash() {
    try {
      const res = await apiFetch('/api/projects/trash')
      if (res.ok) {
        const data = await res.json()
        return data.projects || []
      }
    } catch (e) {
      console.warn('[project] fetchTrash failed:', e)
    }
    return []
  }

  async function fetchCurrentProject() {
    try {
      const res = await apiFetch('/api/project')
      if (res.ok) {
        const data = await res.json()
        currentProject.value = data.project
      }
    } catch (e) {
      console.warn('[project] fetchCurrentProject failed:', e)
    }
  }

  return {
    projects, activeId, currentProject,
    fetchProjects, createProject, openProject,
    trashProject, restoreProject, deletePermanently,
    fetchTrash, fetchCurrentProject,
  }
})
