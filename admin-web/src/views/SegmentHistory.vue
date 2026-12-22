<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api/client'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const segmentId = Number(route.params.id)
const data = ref(null)
const loading = ref(true)
const error = ref('')

function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

onMounted(async () => {
  try {
    data.value = await api.segmentHistory(segmentId)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <section v-else-if="error" class="p-card p-empty">{{ error }}</section>
  <template v-else-if="data">
    <header class="p-card history-head">
      <div>
        <div class="code">{{ data.segment.code }} · {{ data.segment.categoryName }}</div>
        <h2>{{ data.segment.name }}</h2>
        <div class="muted">{{ data.segment.nodeName }} · 已评分批次 {{ data.records.length }} 个</div>
      </div>
      <span class="spacer" />
      <router-link :to="`/projects/${data.segment.projectId}`" class="p-btn">返回工作台</router-link>
      <router-link :to="`/segments/${segmentId}/compare`" class="p-btn primary">历史比对</router-link>
    </header>

    <section class="p-card records">
      <div class="p-card-hd">
        <h2>历次体检记录</h2>
        <span class="spacer" />
        <span class="hint">仅展示已提交并评分的批次，草稿不计入历史结果</span>
      </div>
      <table class="p-table">
        <thead>
          <tr>
            <th>批次</th>
            <th>标准版本</th>
            <th>提交时间</th>
            <th>录入人</th>
            <th>已录指标</th>
            <th>得分</th>
            <th>判定</th>
            <th>一票否决</th>
            <th>报告编号</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!data.records.length">
            <td colspan="10" class="p-empty">该管段还没有已评分批次。完成一次录入并提交后，记录会显示在这里。</td>
          </tr>
          <tr v-for="record in data.records" :key="record.batchId">
            <td class="code">{{ record.batchNo }} · {{ record.yearNo }} / 第{{ record.roundNo }}轮</td>
            <td>{{ record.standardVersionNo || '—' }}</td>
            <td>{{ formatTime(record.submittedAt) }}</td>
            <td>{{ record.submittedBy || '—' }}</td>
            <td>{{ record.filledCount }}/{{ record.itemCount }}</td>
            <td class="num">{{ record.score ?? '—' }}</td>
            <td><LevelTag :code="record.levelCode || ''" /></td>
            <td><span class="p-tag" :class="record.veto ? 'I' : 'mute'">{{ record.veto ? '命中' : '未命中' }}</span></td>
            <td class="code">{{ record.reportNo || '—' }}</td>
            <td>
              <router-link
                :to="`/segments/${segmentId}/result?batchId=${record.batchId}`"
                class="p-btn sm"
              >查看结果</router-link>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="data.records.length < 2" class="history-note">
        目前少于两个已评分批次，暂时无法做历史比对。
      </div>
    </section>
  </template>
</template>

<style scoped>
.history-head { display: flex; align-items: center; gap: 10px; padding: 16px; }
.history-head h2 { margin: 4px 0; font-size: 17px; }
.code { font-weight: 600; font-variant-numeric: tabular-nums; color: var(--c-ink-2); }
.muted { color: var(--c-ink-3); font-size: 12px; }
.spacer { flex: 1; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.records { margin-top: 14px; overflow-x: auto; }
.history-note { padding: 12px 16px; border-top: 1px solid var(--c-line); color: var(--c-ink-3); font-size: 12px; }
</style>
