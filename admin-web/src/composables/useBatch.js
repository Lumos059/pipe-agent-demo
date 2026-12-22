import { computed, ref } from 'vue'
import { api } from '../api/client'

/**
 * 当前"项目 + 批次"上下文（全站共享）。
 * 说明：批次是台账、录入、总览的共同维度，切换批次应全站生效，
 * 所以做成模块级单例而不是每个页面各存一份。
 */
const projects = ref([])
const batches = ref([])
const currentBatchId = ref(Number(localStorage.getItem('wcp.batchId')) || null)
const currentProjectId = ref(Number(localStorage.getItem('wcp.projectId')) || null)
const ready = ref(false)
const loading = ref(false)

async function bootstrap() {
  if (ready.value || loading.value) return
  loading.value = true
  try {
    const list = await api.projects()
    projects.value = list
    const withSeg = list.filter((p) => (p.segmentCount || 0) > 0)
    const project = withSeg[0] || list[0]
    if (!project) return
    currentProjectId.value = project.id
    const bs = await api.batches(project.id)
    batches.value = bs
    if (!currentBatchId.value || !bs.some((b) => b.id === currentBatchId.value)) {
      currentBatchId.value = bs[0] ? bs[0].id : null
    }
    persist()
    ready.value = true
  } finally {
    loading.value = false
  }
}

function persist() {
  if (currentBatchId.value) localStorage.setItem('wcp.batchId', currentBatchId.value)
  if (currentProjectId.value) localStorage.setItem('wcp.projectId', currentProjectId.value)
}

function selectBatch(id) {
  currentBatchId.value = Number(id)
  persist()
}

const currentBatch = computed(() => batches.value.find((b) => b.id === currentBatchId.value) || null)
const currentProject = computed(() => projects.value.find((p) => p.id === currentProjectId.value) || null)

export function useBatch() {
  return {
    projects, batches, currentBatchId, currentProjectId, currentBatch, currentProject,
    ready, loading, bootstrap, selectBatch
  }
}
