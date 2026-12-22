<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { LEVELS, reports } from '../api/client'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const segmentId = Number(route.params.id)
const batchId = Number(route.query.batchId)
const data = ref(null)
const loading = ref(true)

const result = computed(() => data.value?.result)
const items = computed(() => result.value?.items || [])
const dimensions = computed(() => result.value?.dims || [])
const scoredItems = computed(() => items.value.filter((item) => item.score != null))
const weakItems = computed(() => data.value?.issues || [])
const scoreCounts = computed(() => [4, 3, 2, 1].map((score) => ({
  score,
  count: scoredItems.value.filter((item) => item.score === score).length
})))
const lowCount = computed(() => scoredItems.value.filter((item) => item.score <= 2).length)
const lowPercent = computed(() => scoredItems.value.length
  ? Math.round(lowCount.value * 100 / scoredItems.value.length) : 0)
const trendChart = computed(() => {
  const rows = data.value?.trend || []
  if (rows.length < 2) return { rows, points: '', labels: [] }
  const scores = rows.map((row) => Number(row.score)).filter(Number.isFinite)
  const min = Math.max(0, Math.floor(Math.min(...scores) / 10) * 10 - 10)
  const max = Math.min(100, Math.ceil(Math.max(...scores) / 10) * 10 + 10) || 100
  const span = max - min || 1
  const labels = rows.map((row, index) => {
    const x = rows.length === 1 ? 320 : 28 + index * 584 / (rows.length - 1)
    const y = 154 - (Number(row.score) - min) * 125 / span
    return { ...row, x, y, label: row.yearNo || row.submittedAt?.slice?.(0, 10) || row.batchNo }
  })
  return { rows, labels, points: labels.map((point) => `${point.x},${point.y}`).join(' '), min, max }
})
const trendSummary = computed(() => {
  const points = trendChart.value.labels || []
  if (points.length < 2) return ''
  const change = Number(points[points.length - 1].score) - Number(points[points.length - 2].score)
  return change > 0 ? `较上批次提升 ${change.toFixed(1)} 分`
    : change < 0 ? `较上批次下降 ${Math.abs(change).toFixed(1)} 分` : '较上批次保持稳定'
})
const dimensionsChart = computed(() => dimensions.value.map((dimension, index) => {
  const count = dimensions.value.length
  const angle = -Math.PI / 2 + index * Math.PI * 2 / count
  const radius = Math.max(0, Math.min(100, Number(dimension.score100) || 0)) * 0.72
  return {
    ...dimension,
    x: 90 + Math.cos(angle) * radius,
    y: 90 + Math.sin(angle) * radius,
    labelX: 90 + Math.cos(angle) * 85,
    labelY: 90 + Math.sin(angle) * 85
  }
}))
const radarPoints = computed(() => dimensionsChart.value.map((dimension) => `${dimension.x},${dimension.y}`).join(' '))
const strongest = computed(() => [...dimensions.value].filter((item) => item.score100 != null)
  .sort((a, b) => b.score100 - a.score100)[0])
const weakest = computed(() => [...dimensions.value].filter((item) => item.score100 != null)
  .sort((a, b) => a.score100 - b.score100)[0])

function printReport() {
  window.print()
}

function exportWord() {
  const report = document.querySelector('.segment-sheet')
  if (!report) return
  const css = `
    body { font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif; color: #1b2a3a; font-size: 11px; line-height: 1.6; margin: 24px; }
    .segment-sheet { max-width: 100%; }
    /* 封面 */
    .cover { page-break-after: always; text-align: center; padding: 90px 20px 40px; }
    .brand { color: #84919c; font-size: 11px; letter-spacing: 1px; }
    .confidential { text-align: right; color: #84919c; font-size: 10px; margin: 18px 0; }
    .cover h1 { font-size: 28px; letter-spacing: 4px; margin: 50px 0 8px; }
    .cover-path { color: #4a5a6a; font-size: 12px; }
    .cover-code { color: #245f9f; font-size: 15px; font-weight: bold; letter-spacing: 2px; }
    .cover-grid { width: 92%; margin: 30px auto 0; text-align: left; }
    .cover-item { padding: 7px 0; border-bottom: 1px solid #e3e9ef; font-size: 11px; }
    .cover-item b { color: #4a5a6a; display: inline-block; width: 40%; }
    /* 页眉 */
    .report-header { border-bottom: 2px solid #245f9f; padding-bottom: 10px; margin-top: 20px; }
    .report-header h1 { font-size: 20px; margin: 6px 0; }
    .report-sub { color: #4a5a6a; font-size: 12px; }
    .report-meta { color: #84919c; font-size: 10px; margin-top: 8px; }
    .report-meta span { margin-right: 16px; }
    /* 区块 */
    .section { margin-top: 18px; }
    .section h2 { font-size: 14px; border-left: 3px solid #337fc9; padding-left: 8px; margin-bottom: 10px; }
    /* 结论 */
    .score-card { text-align: center; margin-bottom: 10px; }
    .score-value { font-size: 40px; font-weight: bold; color: #245f9f; }
    .metric-grid > div { display: inline-block; width: 22%; border: 1px solid #e3e9ef; padding: 8px 10px; margin-right: 2%; text-align: center; vertical-align: top; }
    .metric-grid b { display: block; font-size: 16px; }
    .metric-grid span { font-size: 10px; color: #84919c; }
    .danger { color: #c0392b; }
    .veto { color: #c0392b; background: #fdf2f2; padding: 8px 10px; border: 1px solid #f2d5d5; margin: 8px 0; font-size: 11px; }
    .conclusion-text { font-size: 11px; color: #4a5a6a; }
    /* 维度与图表 */
    .dimension-row { margin: 7px 0; font-size: 10px; }
    .dimension-name { display: inline-block; width: 200px; }
    .dimension-name small { color: #84919c; }
    .bar-track { display: inline-block; height: 7px; width: 220px; background: #edf2f7; vertical-align: middle; }
    .bar-track i { display: block; height: 7px; background: #337fc9; }
    .dimension-row b { margin-left: 8px; }
    .radar-card { text-align: center; margin-top: 10px; }
    .radar-card svg { width: 140px; }
    .radar-caption { font-size: 10px; color: #4a5a6a; margin-top: 4px; }
    .radar-caption span { margin: 0 12px; }
    .trend-summary { font-size: 11px; color: #4a5a6a; margin-bottom: 6px; }
    .trend-chart { width: 100%; }
    .distribution-legend { font-size: 10px; color: #4a5a6a; margin: 8px 0; }
    .distribution-legend span { margin-right: 12px; }
    .stacked-bar { height: 10px; background: #edf1f6; }
    .stacked-bar i { display: inline-block; height: 10px; }
    .empty-note { color: #84919c; font-size: 11px; padding: 8px 0; }
    /* 表格 */
    .report-table { width: 100%; border-collapse: collapse; font-size: 10px; margin: 8px 0; }
    .report-table th, .report-table td { border: 1px solid #ccd5df; padding: 6px 8px; text-align: left; }
    .report-table th { background: #fafbfc; font-weight: 600; }
    /* 说明 */
    .notes { margin-top: 18px; font-size: 10.5px; color: #4a5a6a; }
    .notes summary { font-size: 13px; font-weight: 700; cursor: pointer; }
    .notes p { margin: 4px 0; }
    /* 页脚 */
    .report-footer { border-top: 1px solid #e3e9ef; margin-top: 20px; padding-top: 8px; font-size: 9px; color: #84919c; text-align: center; }
    .report-footer span { margin: 0 16px; }
    .muted { color: #84919c; }
  `
  const COLOR_MAP = {
    'var(--c-bad)': '#c0392b', 'var(--c-ok)': '#2e9e6b', 'var(--c-warn)': '#d99a3a',
    'var(--c-mid)': '#d98a3a', 'var(--c-brand)': '#245f9f', 'var(--c-brand-2)': '#337fc9',
    'var(--c-ink)': '#1b2a3a', 'var(--c-ink-2)': '#4a5a6a', 'var(--c-ink-3)': '#84919c',
    'var(--c-line)': '#e3e9ef', 'var(--c-brand-soft)': '#edf3fb'
  }
  let body = report.outerHTML
  for (const [key, value] of Object.entries(COLOR_MAP)) {
    body = body.split(key).join(value)
  }
  const documentHtml = `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body>${body}</body></html>`
  const blob = new Blob(['\ufeff', documentHtml], { type: 'application/msword;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${data.value.reportNo || '管段评估报告'}.doc`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

onMounted(async () => {
  try {
    data.value = await reports.segment(segmentId, batchId)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <template v-else-if="data">
    <div class="toolbar report-toolbar">
      <router-link :to="`/segments/${segmentId}/result?batchId=${batchId}`" class="p-btn">返回评分结果</router-link>
      <router-link :to="`/segments/${segmentId}/history`" class="p-btn">批次记录</router-link>
      <span class="spacer" />
      <button class="p-btn" @click="exportWord">导出 Word</button>
      <button class="p-btn primary" @click="printReport">打印 / 导出 PDF</button>
    </div>

    <article class="segment-sheet">
      <section class="cover">
        <div class="brand">水效碳管一体化平台 · 城市管道体检</div>
        <div class="confidential">项目评估资料 · 内部使用</div>
        <h1>管段评分报告</h1>
        <p class="cover-path">{{ data.segment.project_name }} / {{ data.segment.node_name }} / {{ data.segment.name }}</p>
        <p class="cover-code">{{ data.segment.code }}</p>
        <div class="cover-grid">
          <div class="cover-item"><b>报告编号</b><span>{{ data.reportNo }}</span></div>
          <div class="cover-item"><b>管道类别</b><span>{{ data.categoryName }}</span></div>
          <div class="cover-item"><b>所属项目</b><span>{{ data.segment.project_name }}</span></div>
          <div class="cover-item"><b>所属批次</b><span>{{ data.batchNo }}</span></div>
          <div class="cover-item"><b>体检标准版本</b><span>{{ data.standardVersionNo || '—' }} · 批次快照</span></div>
          <div class="cover-item"><b>录入负责人</b><span>{{ data.submittedBy || data.segment.owner_name || '—' }}</span></div>
          <div class="cover-item"><b>生成日期</b><span>{{ data.generatedAt }}</span></div>
          <div class="cover-item"><b>录入完成度</b><span>{{ data.completion }}%</span></div>
        </div>
      </section>

      <header class="report-header">
        <div class="brand">水效碳管一体化平台</div>
        <h1>管段评分报告</h1>
        <div class="report-sub">{{ data.segment.name }} · {{ data.segment.code }} · {{ data.categoryName }}</div>
        <div class="report-meta">
          <span>{{ data.reportNo }}</span>
          <span>{{ data.batchNo }}</span>
          <span>标准 {{ data.standardVersionNo || '—' }}（批次快照）</span>
          <span>生成于 {{ data.generatedAt }}</span>
        </div>
      </header>

      <section class="section">
        <h2>一、评估结论</h2>
        <div class="conclusion">
          <div class="score-card">
            <div class="score-value">{{ result.total ?? '—' }}</div>
            <div class="muted">综合得分</div>
            <LevelTag :code="result.levelCode || ''" />
          </div>
          <div class="metric-grid">
            <div><b>{{ data.completion }}%</b><span>录入完成度</span></div>
            <div><b>{{ result.filledItems }}/{{ result.totalItems }}</b><span>已录细项</span></div>
            <div><b>{{ result.totalItems - result.filledItems }}</b><span>未录入</span></div>
            <div><b class="danger">{{ result.veto ? '命中' : '未命中' }}</b><span>一票否决</span></div>
          </div>
        </div>
        <div v-if="result.veto" class="veto">
          命中一票否决，最终判定强制为Ⅰ级；按分数原本为{{ result.scoreLevelCode }}级。
          <span v-for="hit in result.vetoHits" :key="hit">{{ hit }} </span>
        </div>
        <p class="conclusion-text">本次综合得分为 {{ result.total ?? '—' }} 分，判定为
          <b>{{ result.levelCode || '—' }} 级（{{ result.levelName || '无法判定' }}）</b>。
          本批次共有 {{ result.totalItems }} 项，已录 {{ result.filledItems }} 项。</p>
      </section>

      <section class="section">
        <h2>二、历次体检得分趋势</h2>
        <div v-if="trendChart.rows.length < 2" class="empty-note">
          该管段目前只有 {{ trendChart.rows.length }} 个已评分批次，暂不生成趋势图。
        </div>
        <template v-else>
          <div class="trend-summary">{{ trendSummary }}</div>
          <svg class="trend-chart" viewBox="0 0 640 205" role="img" aria-label="历次体检得分趋势">
            <line v-for="tick in [0,1,2,3,4]" :key="tick" x1="28" :y1="25 + tick * 31" x2="612" :y2="25 + tick * 31" class="grid-line" />
            <polyline :points="trendChart.points" class="trend-line" />
            <g v-for="point in trendChart.labels" :key="point.batchNo">
              <circle :cx="point.x" :cy="point.y" r="4" class="trend-dot" />
              <text :x="point.x" :y="point.y - 10" text-anchor="middle" class="trend-score">{{ point.score }}</text>
              <text :x="point.x" y="188" text-anchor="middle" class="trend-label">{{ point.yearNo || point.batchNo }}</text>
            </g>
          </svg>
        </template>
      </section>

      <section class="section">
        <h2>三、维度得分</h2>
        <div class="dimension-layout">
          <div class="dimension-bars">
            <div v-for="dimension in dimensions" :key="dimension.code" class="dimension-row">
              <div class="dimension-name">{{ dimension.name }} <small>权重 {{ dimension.weight }}%</small></div>
              <div class="bar-track"><i :style="{ width: `${dimension.score100 || 0}%` }" /></div>
              <b>{{ dimension.score100 == null ? '—' : `${Number(dimension.score100).toFixed(1)}` }}</b>
            </div>
          </div>
          <div class="radar-card">
            <svg viewBox="0 0 180 180" role="img" aria-label="维度能力雷达图">
              <polygon v-for="ring in [25,50,75,100]" :key="ring"
                :points="dimensionsChart.map((d) => `${90 + Math.cos(Math.atan2(d.labelY - 90, d.labelX - 90)) * ring * .72},${90 + Math.sin(Math.atan2(d.labelY - 90, d.labelX - 90)) * ring * .72}`).join(' ')"
                class="radar-ring" />
              <polygon v-if="dimensionsChart.length >= 3" :points="radarPoints" class="radar-area" />
              <text v-for="dimension in dimensionsChart" :key="dimension.code"
                :x="dimension.labelX" :y="dimension.labelY" text-anchor="middle" class="radar-label">
                {{ dimension.name }}
              </text>
            </svg>
            <div class="radar-caption">
              <span>最强：{{ strongest?.name || '—' }}</span>
              <span>待提升：{{ weakest?.name || '—' }}</span>
            </div>
          </div>
        </div>
      </section>

      <section class="section">
        <h2>四、细项评分明细</h2>
        <div class="distribution">
          <div class="stacked-bar">
            <i v-for="entry in scoreCounts" :key="entry.score" :style="{ flex: entry.count || 0.001 }"
              :class="`score-${entry.score}`" />
          </div>
          <div class="distribution-legend">
            <span v-for="entry in scoreCounts" :key="entry.score">
              <i :class="`score-${entry.score}`" /> {{ ['','Ⅰ','Ⅱ','Ⅲ','Ⅳ'][entry.score] }}级 {{ entry.count }} 项
            </span>
            <b>Ⅱ级及以下：{{ lowCount }} 项（{{ lowPercent }}%）</b>
          </div>
        </div>
        <table class="report-table">
          <thead><tr><th>序号</th><th>评判细项</th><th>所属维度</th><th>数据来源</th><th>实测 / 接口值</th><th>得分</th><th>判定</th></tr></thead>
          <tbody>
            <tr v-for="(item, index) in items" :key="item.code">
              <td>{{ index + 1 }}</td><td>{{ item.name }}</td><td>{{ item.dimensionName }}</td>
              <td>{{ item.source === 'API' ? '接口取数' : '人工录入' }}</td>
              <td>{{ item.display || '—' }}{{ item.unit ? ` ${item.unit}` : '' }}</td>
              <td>{{ item.score ?? '—' }}</td>
              <td>{{ item.score == null ? '不计分' : `${['','Ⅰ','Ⅱ','Ⅲ','Ⅳ'][item.score]}级` }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="section">
        <h2>五、整改建议</h2>
        <table v-if="weakItems.length" class="report-table">
          <thead><tr><th>细项</th><th>维度</th><th>现状</th><th>建议</th></tr></thead>
          <tbody><tr v-for="issue in weakItems" :key="issue.name">
            <td>{{ issue.name }}</td><td>{{ issue.dimension }}</td><td>{{ issue.display }} · {{ issue.score }}分</td><td>{{ issue.advice }}</td>
          </tr></tbody>
        </table>
        <div v-else class="empty-note">本次没有得分≤2的细项，建议按周期开展巡检与复核。</div>
      </section>

      <details class="section notes">
        <summary>六、报告说明与档案信息</summary>
        <p>项目路径：{{ data.segment.project_path }} · {{ data.segment.node_name }}</p>
        <p>负责人：{{ data.segment.owner_name || '—' }}；提交人：{{ data.submittedBy || '—' }}；提交时间：{{ data.submittedAt || '—' }}</p>
        <p v-for="note in data.notes" :key="note">{{ note }}</p>
        <p>历史批次仅比较同一根管段；趋势图仅用于观察变化，不参与本次评分。</p>
      </details>

      <footer class="report-footer">
        <span>{{ data.reportNo }}</span><span>水效碳管一体化平台</span>
        <span>{{ data.standardVersionNo }} · {{ data.generatedAt }}</span>
      </footer>
    </article>
  </template>
</template>

<style scoped>
.toolbar { display:flex; gap:8px; align-items:center; margin-bottom:14px; }
.spacer { flex:1; }
.segment-sheet { max-width:900px; margin:0 auto; padding:38px 44px 30px; background:#fff; border:1px solid var(--c-line); box-shadow:var(--shadow-lg); }
.cover { min-height:950px; display:flex; flex-direction:column; align-items:center; padding:80px 26px 40px; text-align:center; page-break-after:always; break-after:page; }
.brand { color:var(--c-ink-3); font-size:12px; letter-spacing:1px; }
.confidential { align-self:flex-end; margin-top:28px; color:var(--c-ink-3); font-size:11px; }
.cover h1 { margin:100px 0 14px; font-size:30px; letter-spacing:5px; }
.cover-path { color:var(--c-ink-2); font-size:14px; }
.cover-code { font-size:19px; font-weight:700; letter-spacing:1px; color:var(--c-brand); }
.cover-grid { width:100%; max-width:650px; display:grid; grid-template-columns:1fr 1fr; gap:8px 20px; margin-top:auto; text-align:left; }
.cover-item { display:flex; justify-content:space-between; gap:12px; padding:10px 0; border-bottom:1px solid var(--c-line); font-size:12px; }
.cover-item b { color:var(--c-ink-2); }.cover-item span { text-align:right; }
.report-header { padding-bottom:16px; border-bottom:2px solid var(--c-brand); }
.report-header h1 { margin:8px 0; font-size:24px; }
.report-sub { color:var(--c-ink-2); font-size:13px; }
.report-meta { display:flex; flex-wrap:wrap; gap:8px 18px; margin-top:10px; font-size:11px; color:var(--c-ink-3); }
.section { margin-top:24px; }.section h2 { font-size:15px; margin:0 0 13px; padding-left:9px; border-left:3px solid var(--c-brand-2); }
.conclusion { display:flex; gap:24px; align-items:center; }.score-card { text-align:center; min-width:125px; }
.score-value { font-size:42px; line-height:1.05; color:var(--c-brand); font-weight:700; }.muted { color:var(--c-ink-3); font-size:11px; }
.metric-grid { flex:1; display:grid; grid-template-columns:repeat(4,1fr); gap:9px; }
.metric-grid div { border:1px solid var(--c-line); border-radius:8px; padding:10px; }
.metric-grid b { display:block; font-size:17px; }.metric-grid span { color:var(--c-ink-3); font-size:11px; }
.danger { color:var(--c-bad); }.veto { margin-top:12px; padding:10px; border:1px solid #e8c4c0; background:#fff8f7; color:#8f322c; font-size:12px; }
.conclusion-text { font-size:12px; line-height:1.8; color:var(--c-ink-2); }
.empty-note { padding:18px; text-align:center; color:var(--c-ink-3); background:#f8fafc; border-radius:8px; font-size:12px; }
.trend-summary { color:var(--c-brand-2); font-weight:600; font-size:12px; }.trend-chart { width:100%; height:auto; margin-top:8px; }
.grid-line { stroke:#e7edf4; stroke-width:1; }.trend-line { fill:none; stroke:#3276b7; stroke-width:3; }.trend-dot { fill:#fff; stroke:#3276b7; stroke-width:2; }
.trend-score { fill:#234f7c; font-size:10px; }.trend-label { fill:#66758a; font-size:10px; }
.dimension-layout { display:grid; grid-template-columns:1.4fr 1fr; gap:22px; }.dimension-row { display:grid; grid-template-columns:140px 1fr 42px; gap:8px; align-items:center; margin:12px 0; font-size:11px; }
.dimension-name small { display:block; color:var(--c-ink-3); }.bar-track { height:9px; background:#edf2f7; border-radius:8px; overflow:hidden; }.bar-track i { display:block; height:100%; background:linear-gradient(90deg,#61a0d4,#2f6fb3); }
.radar-card { text-align:center; }.radar-card svg { max-width:210px; width:100%; overflow:visible; }.radar-ring { fill:none; stroke:#dfe7ef; stroke-width:1; }
.radar-area { fill:rgba(48,111,179,.16); stroke:#2f6fb3; stroke-width:2; }.radar-label { fill:#66758a; font-size:8px; }
.radar-caption { display:flex; justify-content:center; gap:15px; font-size:10px; color:var(--c-ink-2); }
.stacked-bar { display:flex; height:13px; border-radius:9px; overflow:hidden; background:#eef2f6; }.stacked-bar i { min-width:1px; }
.score-4 { background:#3c9b73; }.score-3 { background:#dfad35; }.score-2 { background:#d87a35; }.score-1 { background:#c84a45; }
.distribution-legend { display:flex; flex-wrap:wrap; gap:10px 15px; align-items:center; margin:8px 0 14px; font-size:10.5px; }
.distribution-legend i { display:inline-block; width:9px; height:9px; border-radius:2px; }.distribution-legend b { margin-left:auto; color:var(--c-bad); }
.report-table { width:100%; border-collapse:collapse; font-size:10.5px; }.report-table th,.report-table td { border:1px solid var(--c-line); padding:7px 8px; text-align:left; }
.report-table th { background:#f8fafc; color:var(--c-ink-2); }.notes { font-size:11px; line-height:1.7; color:var(--c-ink-2); }
.notes summary { cursor:pointer; font-weight:700; color:var(--c-ink); }.report-footer { display:flex; justify-content:space-between; gap:10px; margin-top:30px; padding-top:10px; border-top:1px solid var(--c-line); color:var(--c-ink-3); font-size:10px; }
@media print {
  .report-toolbar,:global(.l-sidebar),:global(.l-topbar) { display:none!important; }
  :global(html),:global(body),:global(#app),:global(.l-shell),:global(.l-main),:global(.l-content) { display:block!important;width:auto!important;height:auto!important;min-height:0!important;overflow:visible!important; }
  :global(body) { background:#fff!important;color:#1b2a3a!important;font-size:9pt;-webkit-print-color-adjust:exact;print-color-adjust:exact; }
  :global(.l-content) { padding:0!important; }.segment-sheet { max-width:none;margin:0;padding:0;border:0;box-shadow:none; }
  .cover { min-height:260mm; }.section { margin-top:16px; }.section h2 { break-after:avoid-page; }
  .report-table tr { break-inside:avoid-page; }.report-table thead { display:table-header-group; }
  .report-footer { break-inside:avoid-page; }@page { size:A4;margin:14mm 15mm; }
}
</style>
