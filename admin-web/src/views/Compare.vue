<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, reports } from '../api/client'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const projectId = ref(route.query.projectId ? Number(route.query.projectId) : null)
const projects = ref([])
const data = ref(null)
const wb = ref(null)
const loading = ref(true)
const error = ref('')
const batchA = ref(route.query.batchA ? Number(route.query.batchA) : null)
const batchB = ref(route.query.batchB ? Number(route.query.batchB) : null)
const only = ref('all')

const rows = computed(() => {
  const all = data.value?.rows || []
  if (only.value === 'all') return all
  return all.filter((r) => r.type === only.value)
})

function typeClass(t) {
  return { '批次更新': 'due', '未变化': 'mute', '新增': 'due', '退出': 'mute', '无数据': 'mute' }[t] || 'mute'
}
function deltaClass(d) {
  if (d == null || d === 0) return ''
  return d > 0 ? 'up' : 'down'
}

async function loadComparison() {
  if (!projectId.value || !batchA.value || !batchB.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = await reports.compare(projectId.value, batchA.value, batchB.value)
    batchA.value = data.value.batchA.id
    batchB.value = data.value.batchB.id
  } catch (e) {
    error.value = e.message
    data.value = null
  } finally {
    loading.value = false
  }
}

async function loadProject(selectedProjectId, requestedA = null, requestedB = null) {
  loading.value = true
  data.value = null
  error.value = ''
  try {
    projectId.value = Number(selectedProjectId)
    wb.value = await reports.workbench(projectId.value, null)
    const sorted = [...wb.value.batches].sort((a, b) =>
      (a.yearNo || 0) - (b.yearNo || 0) || a.id - b.id)
    if (sorted.length < 2) {
      batchA.value = sorted[0]?.id || null
      batchB.value = null
      error.value = '该项目至少需要两个批次，才能进行批次对比。'
      return
    }
    const validIds = new Set(sorted.map((batch) => batch.id))
    batchA.value = requestedA && validIds.has(requestedA) ? requestedA : sorted[sorted.length - 2].id
    batchB.value = requestedB && validIds.has(requestedB) ? requestedB : sorted[sorted.length - 1].id
    if (batchA.value === batchB.value) {
      batchA.value = sorted[sorted.length - 2].id
      batchB.value = sorted[sorted.length - 1].id
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
  if (!error.value) await loadComparison()
}

function pick(which, event) {
  const selected = Number(event.target.value)
  if (which === 'a') {
    const previousA = batchA.value
    batchA.value = selected
    if (selected === batchB.value) batchB.value = previousA
  } else {
    const previousB = batchB.value
    batchB.value = selected
    if (selected === batchA.value) batchA.value = previousB
  }
  loadComparison()
}

async function initialize() {
  loading.value = true
  error.value = ''
  try {
    projects.value = (await api.projects()).filter((project) => project.levelNo > 1)
    if (!projects.value.length) {
      error.value = '当前账号没有可对比的项目。'
      return
    }
    const requestedProject = Number(route.query.projectId)
    const selected = projects.value.some((project) => project.id === requestedProject)
      ? requestedProject
      : (projects.value.some((project) => project.id === projectId.value)
          ? projectId.value
          : projects.value[0].id)
    await loadProject(selected, batchA.value, batchB.value)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function changeProject(event) {
  batchA.value = null
  batchB.value = null
  loadProject(event.target.value)
}

watch(() => route.query.projectId, initialize)
onMounted(initialize)
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <section v-else-if="error" class="p-card compare-error">
    <div>
      <div v-if="projects.length" class="error-project">
        <label for="compare-project-error">项目</label>
        <select id="compare-project-error" class="p-select project-select" :value="projectId" @change="changeProject">
          <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
        </select>
      </div>
      <div>{{ error }}</div>
    </div>
    <button class="p-btn" @click="initialize">重新加载</button>
  </section>

  <template v-else-if="data && wb">
    <div class="p-card head">
      <div class="sel">
        <label>项目</label>
        <select class="p-select project-select" :value="projectId" @change="changeProject">
          <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
        </select>
        <label>基准批次</label>
        <select class="p-select" :value="batchA" @change="pick('a', $event)">
          <option v-for="b in wb.batches" :key="b.id" :value="b.id">{{ b.batchNo }} · {{ b.yearNo }}</option>
        </select>
        <span class="arrow">→</span>
        <label>对比批次</label>
        <select class="p-select" :value="batchB" @change="pick('b', $event)">
          <option v-for="b in wb.batches" :key="b.id" :value="b.id">{{ b.batchNo }} · {{ b.yearNo }}</option>
        </select>
      </div>
      <span class="spacer" />
      <router-link :to="`/projects/${projectId}`" class="p-btn">返回工作台</router-link>
    </div>

    <div class="p-grid c4" style="margin: 14px 0">
      <div class="p-card stat"><div class="k">管段总数</div><div class="v">{{ data.summary.total }}</div></div>
      <div class="p-card stat"><div class="k">分数上升</div><div class="v up">↑ {{ data.summary.up }}</div></div>
      <div class="p-card stat"><div class="k">分数下降</div><div class="v down">↓ {{ data.summary.down }}</div></div>
      <div class="p-card stat"><div class="k">新增 / 退出</div><div class="v">{{ data.summary.added }} / {{ data.summary.removed }}</div></div>
    </div>

    <section class="p-card">
      <div class="p-card-hd">
        <h2>逐管段对照</h2>
        <span class="spacer" />
        <select v-model="only" class="p-select">
          <option value="all">全部</option>
          <option value="批次更新">仅变化</option>
          <option value="新增">仅新增</option>
          <option value="未变化">未变化</option>
          <option value="退出">已退出</option>
        </select>
      </div>

      <table class="p-table">
        <thead>
          <tr>
            <th style="width: 110px">管段编号</th>
            <th>名称</th>
            <th style="width: 150px">{{ data.batchA.batchNo }}</th>
            <th style="width: 150px">{{ data.batchB.batchNo }}</th>
            <th style="width: 90px">差异</th>
            <th style="width: 100px">类型</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!rows.length"><td colspan="6" class="p-empty">当前筛选条件下没有对比结果。</td></tr>
          <tr v-for="r in rows" :key="r.code">
            <td class="code">{{ r.code }}</td>
            <td>{{ r.name }}</td>
            <td>
              <span class="num">{{ r.aScore ?? '—' }}</span>
              <LevelTag v-if="r.aLevel" :code="r.aLevel" :show-name="false" />
            </td>
            <td>
              <span class="num">{{ r.bScore ?? '—' }}</span>
              <LevelTag v-if="r.bLevel" :code="r.bLevel" :show-name="false" />
            </td>
            <td class="num" :class="deltaClass(r.delta)">
              {{ r.delta == null ? '—' : (r.delta > 0 ? '+' : '') + r.delta }}
            </td>
            <td><span class="p-tag" :class="typeClass(r.type)">{{ r.type }}</span></td>
          </tr>
        </tbody>
      </table>

      <div class="note">
        口径：两批次各自按当时绑定的标准版本快照计分；差异 = 对比批次 − 基准批次。
        “新增”指基准批次无该管段评分，“退出”反之。
      </div>
    </section>
  </template>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; padding: 12px 16px; flex-wrap: wrap; }
.sel { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--c-ink-2); }
.project-select { min-width: 190px; max-width: 240px; }
.arrow { color: var(--c-ink-3); margin: 0 2px; }
.compare-error { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 18px; color: var(--c-ink-2); }
.error-project { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.spacer { flex: 1; }
.stat { padding: 14px 16px; }
.stat .k { font-size: 12px; color: var(--c-ink-3); }
.stat .v { font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
.up { color: var(--c-brand-2); }
.down { color: var(--c-bad); }
.code { font-weight: 600; font-variant-numeric: tabular-nums; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; margin-right: 6px; }
.note { padding: 12px 16px; border-top: 1px solid var(--c-line); font-size: 11.5px; color: var(--c-ink-3); line-height: 1.7; }
</style>
