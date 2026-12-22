<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'

const projects = ref([])
const projectId = ref('')
const drafts = ref([])
const loading = ref(false)
const error = ref('')
const keyword = ref('')

async function loadDrafts() {
  if (!projectId.value) {
    drafts.value = []
    return
  }
  loading.value = true
  error.value = ''
  try {
    drafts.value = await api.drafts({ projectId: projectId.value })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function visibleItems(draft) {
  const query = keyword.value.trim().toLowerCase()
  if (!query) return draft.items
  return draft.items.filter((item) => `${item.code} ${item.value}`.toLowerCase().includes(query))
}

async function remove(draft) {
  if (!window.confirm(`删除 ${draft.code} 在 ${draft.batchNo} 的暂存草稿？`)) return
  try {
    await api.deleteDraft(draft.segmentId, draft.batchId)
    await loadDrafts()
  } catch (e) {
    error.value = e.message
  }
}

onMounted(async () => {
  try {
    projects.value = await api.projects()
    projectId.value = projects.value[0]?.id || ''
    await loadDrafts()
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <section class="p-card">
    <div class="p-card-hd">
      <h2>暂存草稿</h2><span class="spacer" />
      <select v-model="projectId" class="p-select" @change="loadDrafts">
        <option value="" disabled>选择项目</option>
        <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
      </select>
      <input v-model.trim="keyword" class="p-input" placeholder="筛选管段 / 细项 / 录入值" />
    </div>
    <div v-if="error" class="err">{{ error }}</div>
    <div v-if="loading" class="p-loading">正在读取草稿…</div>
    <div v-else-if="!drafts.length && !error" class="p-empty">当前项目没有未提交草稿。</div>
    <table v-else class="p-table">
      <thead><tr><th>管段</th><th>所属批次</th><th>保存时间</th><th>已暂存指标</th><th>录入值</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="draft in drafts" :key="`${draft.segmentId}-${draft.batchId}`">
          <td><b>{{ draft.code }}</b><div class="muted">{{ draft.name }} · {{ draft.nodeName }}</div></td>
          <td>{{ draft.batchNo }}</td>
          <td>{{ draft.updatedAt ? String(draft.updatedAt).replace('T', ' ').slice(0, 16) : '—' }}</td>
          <td>{{ draft.itemCount }} 项</td>
          <td>
            <details>
              <summary>查看 {{ visibleItems(draft).length }} 项</summary>
              <div v-for="item in visibleItems(draft)" :key="item.code" class="draft-item">
                <span>{{ item.code }}</span><b>{{ item.value ?? '未填写' }}</b>
                <small>{{ item.source === 'API' ? '接口取数' : '人工录入' }}</small>
              </div>
            </details>
          </td>
          <td class="actions">
            <router-link :to="`/segments/${draft.segmentId}/fill?batchId=${draft.batchId}`" class="p-btn sm primary">继续填报</router-link>
            <button class="p-btn sm ghost" @click="remove(draft)">删除草稿</button>
          </td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.spacer { flex: 1; }
.err { margin: 12px 16px; padding: 10px 12px; color: var(--c-bad); background: #fff4f3; border-radius: 8px; }
.muted { color: var(--c-ink-3); font-size: 11px; margin-top: 3px; }
.draft-item { display: flex; gap: 10px; padding: 5px 0; border-bottom: 1px solid var(--c-line); font-size: 11px; }
.draft-item span { color: var(--c-ink-3); }.draft-item b { max-width: 180px; overflow-wrap: anywhere; }
.draft-item small { color: var(--c-ink-3); margin-left: auto; }
.actions { display: flex; gap: 6px; white-space: nowrap; }
</style>
