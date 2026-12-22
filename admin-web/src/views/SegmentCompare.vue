<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, reports } from '../api/client'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const segmentId = Number(route.params.id)
const history = ref(null)
const data = ref(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const batchA = ref(null)
const batchB = ref(null)
const onlyChanged = ref(false)

const items = computed(() => {
  const rows = data.value?.items || []
  return onlyChanged.value
    ? rows.filter((item) => ['批次更新', '新增', '退出'].includes(item.type))
    : rows
})

function typeClass(type) {
  return {
    '批次更新': 'due',
    '新增': 'due',
    '退出': 'mute',
    '未变化': 'mute',
    '无数据': 'mute'
  }[type] || 'mute'
}

function formatScore(value) {
  return value == null ? '—' : value
}

function chronological(records) {
  return [...records].sort((a, b) =>
    (a.yearNo || 0) - (b.yearNo || 0)
    || (a.roundNo || 0) - (b.roundNo || 0)
    || a.batchId - b.batchId)
}

async function loadComparison() {
  if (!batchA.value || !batchB.value) return
  if (batchA.value === batchB.value) {
    error.value = '请选择两个不同的批次'
    return
  }
  loading.value = true
  error.value = ''
  try {
    data.value = await reports.segmentCompare(segmentId, batchA.value, batchB.value)
  } catch (e) {
    error.value = e.message
    data.value = null
  } finally {
    loading.value = false
  }
}

async function initialize() {
  loading.value = true
  error.value = ''
  notice.value = ''
  try {
    history.value = await api.segmentHistory(segmentId)
    const records = chronological(history.value.records || [])
    if (records.length < 2) {
      notice.value = '该管段目前少于两个已评分批次，完成第二次体检并提交后即可比对。'
      return
    }
    const ids = new Set(records.map((record) => record.batchId))
    const requestedA = Number(route.query.batchA)
    const requestedB = Number(route.query.batchB)
    batchA.value = ids.has(requestedA) ? requestedA : records[records.length - 2].batchId
    batchB.value = ids.has(requestedB) ? requestedB : records[records.length - 1].batchId
    if (batchA.value === batchB.value) {
      batchA.value = records[records.length - 2].batchId
      batchB.value = records[records.length - 1].batchId
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
  if (!error.value && !notice.value) await loadComparison()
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

onMounted(initialize)
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <section v-else-if="error" class="p-card compare-error">
    <span>{{ error }}</span>
    <button class="p-btn" @click="initialize">重新加载</button>
  </section>
  <template v-else-if="history">
    <header class="p-card compare-head">
      <div>
        <div class="code">{{ history.segment.code }} · {{ history.segment.categoryName }}</div>
        <h2>{{ history.segment.name }}</h2>
        <div class="muted">{{ history.segment.nodeName }}</div>
      </div>
      <div v-if="!notice" class="batch-selectors">
        <label>较早批次
          <select class="p-select" :value="batchA" @change="pick('a', $event)">
            <option v-for="record in chronological(history.records)" :key="record.batchId" :value="record.batchId">
              {{ record.batchNo }} · {{ record.yearNo }} / 第{{ record.roundNo }}轮
            </option>
          </select>
        </label>
        <span class="arrow">→</span>
        <label>较晚批次
          <select class="p-select" :value="batchB" @change="pick('b', $event)">
            <option v-for="record in chronological(history.records)" :key="record.batchId" :value="record.batchId">
              {{ record.batchNo }} · {{ record.yearNo }} / 第{{ record.roundNo }}轮
            </option>
          </select>
        </label>
      </div>
      <span class="spacer" />
      <router-link :to="`/segments/${segmentId}/history`" class="p-btn">批次记录</router-link>
    </header>

    <section v-if="notice" class="p-card notice">{{ notice }}</section>
    <template v-else-if="data">
      <div class="p-grid c2 score-pair">
        <div class="p-card score-card">
          <div class="muted">{{ data.batchA.batchNo }} · {{ data.batchA.yearNo }}</div>
          <div class="score-row"><strong>{{ formatScore(data.a.score) }}</strong><LevelTag :code="data.a.levelCode || ''" /></div>
        </div>
        <div class="p-card score-card">
          <div class="muted">{{ data.batchB.batchNo }} · {{ data.batchB.yearNo }}</div>
          <div class="score-row"><strong>{{ formatScore(data.b.score) }}</strong><LevelTag :code="data.b.levelCode || ''" /></div>
        </div>
      </div>

      <section class="p-card table-card">
        <div class="p-card-hd">
          <h2>维度得分对照</h2>
          <span class="hint">差异 = 较晚批次 − 较早批次</span>
        </div>
        <table class="p-table">
          <thead><tr><th>维度</th><th>较早批次得分</th><th>较晚批次得分</th><th>变化</th><th>类型</th></tr></thead>
          <tbody>
            <tr v-if="!data.dims.length"><td colspan="5" class="p-empty">没有可对照的维度数据。</td></tr>
            <tr v-for="dimension in data.dims" :key="dimension.code">
              <td>{{ dimension.name }}</td>
              <td>{{ formatScore(dimension.aScore) }}<small v-if="dimension.weightA != null"> · 权重 {{ dimension.weightA }}%</small></td>
              <td>{{ formatScore(dimension.bScore) }}<small v-if="dimension.weightB != null"> · 权重 {{ dimension.weightB }}%</small></td>
              <td class="num" :class="{ up: dimension.delta > 0, down: dimension.delta < 0 }">
                {{ dimension.delta == null ? '—' : `${dimension.delta > 0 ? '+' : ''}${dimension.delta}` }}
              </td>
              <td><span class="p-tag" :class="typeClass(dimension.type)">{{ dimension.type }}</span></td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="p-card table-card">
        <div class="p-card-hd">
          <h2>细项实测值与得分对照</h2>
          <span class="spacer" />
          <label class="filter"><input v-model="onlyChanged" type="checkbox" /> 只看变化项</label>
        </div>
        <table class="p-table">
          <thead>
            <tr>
              <th>维度</th><th>细项</th>
              <th>{{ data.batchA.batchNo }} 实测值 / 得分</th>
              <th>{{ data.batchB.batchNo }} 实测值 / 得分</th>
              <th>得分差</th><th>变化</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!items.length"><td colspan="6" class="p-empty">当前筛选下没有细项记录。</td></tr>
            <tr v-for="item in items" :key="`${item.code}-${item.dimensionNameA || item.dimensionNameB}`">
              <td>{{ item.dimensionNameA || item.dimensionNameB || '—' }}</td>
              <td><b>{{ item.name }}</b><small class="item-code">{{ item.code }}</small></td>
              <td>{{ item.valueA ?? '—' }} <small v-if="item.scoreA != null">/ {{ item.scoreA }} 分</small></td>
              <td>{{ item.valueB ?? '—' }} <small v-if="item.scoreB != null">/ {{ item.scoreB }} 分</small></td>
              <td class="num" :class="{ up: item.delta > 0, down: item.delta < 0 }">
                {{ item.delta == null ? '—' : `${item.delta > 0 ? '+' : ''}${item.delta}` }}
              </td>
              <td><span class="p-tag" :class="typeClass(item.type)">{{ item.type }}</span></td>
            </tr>
          </tbody>
        </table>
        <div class="note">细项名称、判定和得分分别按两次提交时绑定的标准版本快照读取；未录入的值不参与得分。</div>
      </section>
    </template>
  </template>
</template>

<style scoped>
.compare-head { display: flex; align-items: center; gap: 16px; padding: 16px; flex-wrap: wrap; }
.compare-head h2 { margin: 4px 0; font-size: 17px; }
.code { color: var(--c-ink-2); font-weight: 600; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.batch-selectors { display: flex; align-items: center; gap: 8px; }
.batch-selectors label { display: grid; gap: 5px; font-size: 11px; color: var(--c-ink-3); }
.batch-selectors .p-select { min-width: 190px; }
.arrow { color: var(--c-ink-3); }
.spacer { flex: 1; }
.score-pair { margin: 14px 0; }
.score-card { padding: 14px 16px; }
.score-row { display: flex; align-items: center; gap: 10px; margin-top: 6px; }
.score-row strong { font-size: 26px; font-variant-numeric: tabular-nums; }
.table-card { margin-top: 14px; overflow-x: auto; }
.table-card small { color: var(--c-ink-3); }
.item-code { display: block; font-size: 10px; margin-top: 3px; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.up { color: var(--c-brand-2); }
.down { color: var(--c-bad); }
.filter { font-size: 12px; color: var(--c-ink-2); display: inline-flex; gap: 6px; align-items: center; }
.note { padding: 12px 16px; border-top: 1px solid var(--c-line); font-size: 11.5px; color: var(--c-ink-3); }
.notice { margin-top: 14px; padding: 18px; color: var(--c-ink-2); }
.compare-error { display: flex; justify-content: space-between; align-items: center; padding: 18px; }
</style>
