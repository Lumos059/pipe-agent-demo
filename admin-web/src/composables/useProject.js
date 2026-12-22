import { ref } from 'vue'

// 全局「当前项目」上下文（模块级单例，跨页面共享 + localStorage 持久化）。
// 进入某个项目工作台时 setCurrentProject()，其它页面（总览、侧边栏智能体等）据此保持一致。

const currentProjectId = ref(Number(localStorage.getItem('wcp.currentProjectId') || 0))
const currentProjectName = ref(localStorage.getItem('wcp.currentProjectName') || '')
const currentBatchId = ref(Number(localStorage.getItem('wcp.currentBatchId') || 0))
const currentProjectCategory = ref(localStorage.getItem('wcp.currentProjectCategory') || '')

function setCurrentProject({ id = 0, name = '', batchId = 0, category = '' } = {}) {
  currentProjectId.value = id
  currentProjectName.value = name
  currentBatchId.value = batchId
  currentProjectCategory.value = category
  localStorage.setItem('wcp.currentProjectId', String(id))
  localStorage.setItem('wcp.currentProjectName', name)
  localStorage.setItem('wcp.currentBatchId', String(batchId))
  localStorage.setItem('wcp.currentProjectCategory', category)
}

export function useProject() {
  return {
    currentProjectId,
    currentProjectName,
    currentBatchId,
    currentProjectCategory,
    setCurrentProject,
  }
}
