<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { reports, LEVELS } from '../api/client'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const projectId = Number(route.query.projectId)
const batchId = route.query.batchId ? Number(route.query.batchId) : null

const data = ref(null)
const loading = ref(true)

const totalLevel = computed(() =>
  (data.value?.levelDist || []).reduce((s, x) => s + x.count, 0) || 0
)

const scoreBuckets = computed(() => {
  const rows = data.value?.segments || []
  return [
    { code: 'I', label: 'Ⅰ级 · <70', count: rows.filter((row) => row.score < 70).length, color: LEVELS.I.color },
    { code: 'II', label: 'Ⅱ级 · 70–79', count: rows.filter((row) => row.score >= 70 && row.score < 80).length, color: LEVELS.II.color },
    { code: 'III', label: 'Ⅲ级 · 80–89', count: rows.filter((row) => row.score >= 80 && row.score < 90).length, color: LEVELS.III.color },
    { code: 'IV', label: 'Ⅳ级 · ≥90', count: rows.filter((row) => row.score >= 90).length, color: LEVELS.IV.color }
  ]
})
const donutParts = computed(() => {
  const circumference = 2 * Math.PI * 52
  let offset = 0
  return (data.value?.levelDist || []).map((level) => {
    const length = totalLevel.value ? circumference * level.count / totalLevel.value : 0
    const part = { ...level, length, offset, circumference }
    offset += length
    return part
  })
})
const categoryCharts = computed(() => (data.value?.categoryStats || []).map((category) => {
  const segments = data.value?.segments || []
  const rows = segments.filter((segment) => segment.category === category.category)
  const levels = ['IV', 'III', 'II', 'I'].map((code) => ({
    code,
    count: rows.filter((segment) => segment.levelCode === code).length
  }))
  const low = levels.find((level) => level.code === 'II').count + levels.find((level) => level.code === 'I').count
  return { ...category, levels, lowPercent: rows.length ? Math.round(low * 100 / rows.length) : 0 }
}))
const hierarchyRows = computed(() => (data.value?.levelRows || [])
  .filter((row) => Number(row.levelNo) > Number(data.value?.project?.level_no || 1)))
const lowestLevel = computed(() => [...hierarchyRows.value]
  .filter((row) => row.avgScore != null).sort((a, b) => a.avgScore - b.avgScore)[0])
const below70 = computed(() => {
  const scored = data.value?.segments || []
  const count = scored.filter((row) => row.score < 70).length
  return { count, percent: scored.length ? Math.round(count * 100 / scored.length) : 0 }
})

function print() {
  window.print()
}

function exportWord() {
  const report = document.querySelector('.sheet')
  if (!report) return
  // Word 的 HTML 渲染器不支持 scoped 样式 / CSS 变量 / flex / grid，
  // 所以这里带一份完整的、Word 兼容的样式，并把 var(--c-*) 替换成具体色值。
  const css = `
    body { font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif; color: #1b2a3a; font-size: 11px; line-height: 1.6; margin: 24px; }
    .sheet { max-width: 100%; }
    /* 封面 */
    .cover { page-break-after: always; text-align: center; padding: 90px 20px 40px; }
    .brand { color: #84919c; font-size: 11px; letter-spacing: 1px; }
    .confidential { text-align: right; color: #84919c; font-size: 10px; margin: 18px 0; }
    .cover h1 { font-size: 28px; letter-spacing: 4px; margin: 60px 0 10px; }
    .cover-sub { color: #4a5a6a; font-size: 13px; }
    .cover-grid { width: 92%; margin: 36px auto 0; text-align: left; }
    .cover-item { padding: 7px 0; border-bottom: 1px solid #e3e9ef; font-size: 11px; }
    .cover-item b { color: #4a5a6a; display: inline-block; width: 42%; }
    /* 页眉 */
    .rpt-hd { border-bottom: 2px solid #245f9f; padding-bottom: 10px; margin-top: 20px; }
    .rpt-hd h1 { font-size: 20px; margin: 6px 0; }
    .sub { color: #4a5a6a; font-size: 12px; }
    .meta { color: #84919c; font-size: 10px; margin-top: 8px; }
    .meta span { margin-right: 16px; }
    /* 区块 */
    .blk { margin-top: 18px; }
    .blk h2 { font-size: 14px; border-left: 3px solid #337fc9; padding-left: 8px; margin-bottom: 10px; }
    .subheading { font-size: 12px; margin: 14px 0 6px; }
    /* 结论 */
    .conclusion { margin: 10px 0; }
    .score-box { text-align: center; margin-bottom: 10px; }
    .score { font-size: 38px; font-weight: bold; color: #245f9f; }
    .score-unit { color: #84919c; font-size: 11px; margin: 4px 0 8px; }
    .kpi { display: inline-block; width: 22%; border: 1px solid #e3e9ef; padding: 8px 10px; margin-right: 2%; text-align: center; vertical-align: top; }
    .kpi b { display: block; font-size: 16px; }
    .kpi span { font-size: 10px; color: #84919c; }
    .bad { color: #c0392b; }
    .lead { font-size: 11px; color: #4a5a6a; margin-top: 12px; }
    /* 图表区（Word 里降级为简单排版） */
    .chart-card { border: 1px solid #e3e9ef; padding: 10px 12px; margin-bottom: 10px; }
    .chart-card h3 { font-size: 12px; margin: 0 0 8px; }
    .chart-row { margin: 6px 0; font-size: 10px; }
    .chart-row span { display: inline-block; width: 120px; }
    .chart-track { display: inline-block; height: 7px; width: 200px; background: #edf2f7; vertical-align: middle; }
    .chart-track i { display: block; height: 7px; background: #337fc9; }
    .chart-row b { margin: 0 8px; }
    .chart-note { color: #84919c; font-size: 10px; margin-top: 6px; }
    .histogram-column { display: inline-block; width: 18%; text-align: center; font-size: 10px; vertical-align: bottom; }
    .histogram-column i { display: block; margin: 0 auto; width: 60%; }
    .category-stack { margin: 8px 0; font-size: 10px; }
    .category-stack-label { margin-bottom: 4px; }
    .category-stack-label span { color: #84919c; }
    .stack { height: 10px; background: #edf1f6; }
    .stack i { display: inline-block; height: 10px; }
    .donut-card { text-align: center; }
    .donut-card svg { width: 140px; }
    .legend { font-size: 10px; color: #4a5a6a; margin: 8px 0; }
    .legend span { margin-right: 14px; }
    .muted { color: #84919c; }
    /* 表格 */
    .tbl { width: 100%; border-collapse: collapse; font-size: 10px; margin: 8px 0; }
    .tbl th, .tbl td { border: 1px solid #ccd5df; padding: 6px 8px; text-align: left; }
    .tbl th { background: #fafbfc; font-weight: 600; }
    /* 说明 */
    .notes ul { padding-left: 18px; font-size: 10.5px; color: #4a5a6a; }
    .notes li { margin: 3px 0; }
    /* 页脚 */
    .rpt-ft { border-top: 1px solid #e3e9ef; margin-top: 20px; padding-top: 8px; font-size: 9px; color: #84919c; text-align: center; }
    .rpt-ft span { margin: 0 16px; }
    .p-empty { color: #84919c; font-size: 11px; padding: 10px 0; }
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
  const html = `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body>${body}</body></html>`
  const blob = new Blob(['\ufeff', html], { type: 'application/msword;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${data.value.reportNo || '项目评估报告'}.doc`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

onMounted(async () => {
  try {
    data.value = await reports.project(projectId, batchId)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else-if="data">
    <div class="toolbar">
      <router-link :to="`/projects/${projectId}`" class="p-btn">返回工作台</router-link>
      <router-link :to="{ path: '/chat', query: { say: '播报报告' } }" class="p-btn">让智能体播报</router-link>
      <span class="spacer" />
      <button class="p-btn" @click="exportWord">导出 Word</button>
      <button class="p-btn primary" @click="print">打印 / 导出 PDF</button>
    </div>

    <article class="sheet">
      <section class="cover">
        <div class="brand">水效碳管一体化平台 · 城市管道体检</div>
        <div class="confidential">项目评估资料 · 内部使用</div>
        <h1>项目评估报告</h1>
        <div class="cover-sub">{{ data.project.name }} · {{ data.batchNo }} · 含可见下级项目范围</div>
        <div class="cover-grid">
          <div class="cover-item"><b>报告编号</b><span>{{ data.reportNo }}</span></div>
          <div class="cover-item"><b>项目编号</b><span>{{ data.project.code }}</span></div>
          <div class="cover-item"><b>项目名称</b><span>{{ data.project.name }}</span></div>
          <div class="cover-item"><b>评估层级</b><span>L{{ data.project.level_no }}</span></div>
          <div class="cover-item"><b>项目批次</b><span>{{ data.batchNo }} · {{ data.yearNo }}</span></div>
          <div class="cover-item"><b>纳入管段</b><span>{{ data.conclusion.total }} 根</span></div>
          <div class="cover-item"><b>体检标准版本</b><span>{{ data.standardVersionNo || '—' }} · 批次快照</span></div>
          <div class="cover-item"><b>报告状态</b><span>{{ data.conclusion.completion === 100 ? '评估完成' : '阶段性评估' }}</span></div>
        </div>
      </section>

      <header class="rpt-hd">
        <div class="brand">水效碳管一体化平台 · 城市管道体检</div>
        <h1>项目评估报告</h1>
        <div class="sub">{{ data.project.name }}（{{ data.project.code }}） · {{ data.batchNo }} · {{ data.scopeProjectCount }} 个层级节点</div>
        <div class="meta">
          <span>报告编号：{{ data.reportNo }}</span>
          <span>标准版本：{{ data.standardVersionNo || 'V1.1.0' }}</span>
          <span>生成时间：{{ data.generatedAt }}</span>
        </div>
      </header>

      <!-- 一、评估结论 -->
      <section class="blk">
        <h2>一、评估结论</h2>
        <div class="conclusion">
          <div class="score-box">
            <div class="score">{{ data.conclusion.score ?? '—' }}</div>
            <div class="score-unit">综合得分</div>
            <LevelTag :code="data.conclusion.levelCode || ''" />
          </div>
          <div class="kpis">
            <div class="kpi"><b>{{ data.conclusion.submitted }}/{{ data.conclusion.total }}</b><span>已录 / 管段</span></div>
            <div class="kpi"><b>{{ data.conclusion.completion }}%</b><span>完成度</span></div>
            <div class="kpi"><b class="bad">{{ data.conclusion.vetoCount }}</b><span>一票否决</span></div>
            <div class="kpi"><b class="bad">{{ data.conclusion.redCount }}</b><span>Ⅰ 级管段</span></div>
          </div>
        </div>
        <p class="lead">
          本批次共 {{ data.conclusion.total }} 根管段，已评 {{ data.conclusion.submitted }} 根。
          综合得分 {{ data.conclusion.score ?? '—' }} 分，判定
          <b>{{ data.conclusion.levelCode }} 级（{{ data.conclusion.levelName }}）</b>。
          <template v-if="data.conclusion.vetoCount">
            另有 <b class="bad">{{ data.conclusion.vetoCount }}</b> 根命中一票否决，无论得分高低均须强制更换。
          </template>
        </p>
      </section>

      <!-- 二、结构分析 -->
      <section class="blk">
        <h2>二、结构分析</h2>
        <div v-if="!totalLevel" class="p-empty">本评估范围暂无已录管段，补齐录入后将生成结构分析。</div>
        <div v-else class="analysis-grid">
          <section class="chart-card">
            <h3>各类管道平均得分</h3>
            <div v-for="category in data.categoryStats" :key="category.category" class="chart-row">
              <span>{{ category.name }}</span>
              <div class="chart-track"><i :style="{ width: `${category.avgScore || 0}%` }" /></div>
              <b>{{ category.avgScore ?? '—' }}</b><small>{{ category.done }}/{{ category.count }} 根</small>
            </div>
          </section>
          <section class="chart-card donut-card">
            <h3>判定等级分布</h3>
            <svg viewBox="0 0 160 160" aria-label="判定等级分布环图">
              <circle cx="80" cy="80" r="52" class="donut-base" />
              <circle v-for="part in donutParts" :key="part.code" cx="80" cy="80" r="52"
                class="donut-segment" :style="{ stroke: LEVELS[part.code].color }"
                :stroke-dasharray="`${part.length} ${part.circumference - part.length}`"
                :stroke-dashoffset="-part.offset" />
              <text x="80" y="76" text-anchor="middle" class="donut-total">{{ totalLevel }}</text>
              <text x="80" y="94" text-anchor="middle" class="donut-label">已评管段</text>
            </svg>
          </section>
          <section class="chart-card">
            <h3>管段得分分布</h3>
            <div class="histogram">
              <div v-for="bucket in scoreBuckets" :key="bucket.code" class="histogram-column">
                <b>{{ bucket.count }}</b>
                <i :style="{ height: `${Math.max(4, totalLevel ? bucket.count * 100 / totalLevel : 0)}%`, background: bucket.color }" />
                <span>{{ bucket.code }}级</span>
              </div>
            </div>
            <p class="chart-note">低于70分 {{ below70.count }} 根（{{ below70.percent }}%）<template v-if="lowestLevel">；均分最低：{{ lowestLevel.name }}</template></p>
          </section>
          <section class="chart-card">
            <h3>各类别等级占比</h3>
            <div v-for="category in categoryCharts" :key="category.category" class="category-stack">
              <div class="category-stack-label">{{ category.name }} <span>Ⅱ级及以下 {{ category.lowPercent }}%</span></div>
              <div class="stack">
                <i v-for="level in category.levels" :key="level.code"
                  :style="{ flex: level.count || 0.001, background: LEVELS[level.code].color }" />
              </div>
            </div>
            <div v-if="!categoryCharts.length" class="muted">暂无类别统计</div>
          </section>
          <section v-if="hierarchyRows.length > 1" class="chart-card hierarchy-chart">
            <h3>下级层级得分对比</h3>
            <div v-for="node in hierarchyRows" :key="node.id" class="chart-row">
              <span>{{ node.name }}</span>
              <div class="chart-track"><i :style="{ width: `${node.avgScore || 0}%` }" /></div>
              <b>{{ node.avgScore ?? '—' }}</b><small>{{ node.submitted }}/{{ node.segmentCount }} 根</small>
            </div>
          </section>
        </div>
        <div class="legend">
          <span v-for="lv in data.levelDist" :key="lv.code">
            <i :style="{ background: LEVELS[lv.code].color }" />
            {{ lv.code }} {{ lv.name }}：{{ lv.count }} 根
          </span>
          <span class="muted">合计 {{ totalLevel }} 根</span>
        </div>

      </section>

      <!-- 三、层级评估 -->
      <section class="blk">
        <h2>三、层级评估</h2>
        <table class="tbl">
          <thead><tr><th>层级</th><th>管段数</th><th>已评</th><th>平均得分</th><th>判定</th></tr></thead>
          <tbody>
            <tr v-for="r in data.levelRows" :key="r.name">
              <td>{{ r.name }}</td><td>{{ r.segmentCount }}</td><td>{{ r.submitted }}</td>
              <td>{{ r.avgScore ?? '—' }}</td><td>{{ r.levelCode ? r.levelCode + ' 级' : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 四、管段明细 -->
      <section class="blk">
        <h2>四、管段评分明细（按得分升序）</h2>
        <table class="tbl">
          <thead><tr><th>序号</th><th>管段编号</th><th>名称</th><th>类别</th><th>得分</th><th>判定</th></tr></thead>
          <tbody>
            <tr v-for="(s, i) in data.segments" :key="s.code">
              <td>{{ i + 1 }}</td><td>{{ s.code }}</td><td>{{ s.name }}</td>
              <td>{{ s.categoryName }}</td>
              <td :class="{ bad: s.score < 70 }">{{ s.score }}</td>
              <td>{{ s.levelCode }} 级{{ s.veto ? '（否决）' : '' }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 五、重点问题 -->
      <section class="blk">
        <h2>五、重点问题与整改建议（75分以下）</h2>
        <table class="tbl">
          <thead><tr><th>管段</th><th>得分</th><th>判定</th><th>建议</th></tr></thead>
          <tbody>
            <tr v-for="it in data.issues" :key="it.code">
              <td>{{ it.code }} {{ it.name }}</td>
              <td>{{ it.score }}</td>
              <td>{{ it.levelCode }} 级{{ it.veto ? '（否决）' : '' }}</td>
              <td>{{ it.advice }}</td>
            </tr>
            <tr v-if="!data.issues.length"><td colspan="4">暂无低于 75 分的重点问题管段。</td></tr>
          </tbody>
        </table>
        <h3 class="subheading">尚未完成评估</h3>
        <table class="tbl">
          <thead><tr><th>管段编号</th><th>管段名称</th><th>类别</th><th>所属层级</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="segment in data.pendingSegments" :key="segment.code">
              <td>{{ segment.code }}</td><td>{{ segment.name }}</td><td>{{ segment.categoryName }}</td>
              <td>{{ segment.nodeName }}</td><td>待录入</td>
            </tr>
            <tr v-if="!data.pendingSegments.length"><td colspan="5" class="muted">本批次管段均已提交评分。</td></tr>
          </tbody>
        </table>
      </section>

      <!-- 六、说明 -->
      <section class="blk notes">
        <h2>六、报告说明</h2>
        <ul>
          <li v-for="(n, i) in data.notes" :key="i">{{ n }}</li>
        </ul>
      </section>

      <footer class="rpt-ft">
        <span>{{ data.reportNo }}</span>
        <span>水效碳管一体化平台</span>
        <span>{{ data.standardVersionNo }} · {{ data.generatedAt }}</span>
      </footer>
    </article>
  </template>
</template>

<style scoped>
.toolbar { display: flex; gap: 8px; align-items: center; margin-bottom: 14px; }
.spacer { flex: 1; }

.sheet {
  background: #fff; margin: 0 auto; max-width: 880px;
  padding: 40px 46px 28px; border: 1px solid var(--c-line);
  box-shadow: var(--shadow-lg); border-radius: 4px;
}
.cover {
  min-height: 950px; display: flex; flex-direction: column; align-items: center;
  padding: 80px 26px 40px; text-align: center; page-break-after: always; break-after: page;
}
.confidential { align-self: flex-end; margin-top: 28px; color: var(--c-ink-3); font-size: 11px; }
.cover h1 { margin: 100px 0 14px; font-size: 30px; letter-spacing: 5px; }
.cover-sub { color: var(--c-ink-2); font-size: 14px; }
.cover-grid { width: 100%; max-width: 650px; display: grid; grid-template-columns: 1fr 1fr; gap: 8px 20px; margin-top: auto; text-align: left; }
.cover-item { display: flex; justify-content: space-between; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--c-line); font-size: 12px; }
.cover-item b { color: var(--c-ink-2); }.cover-item span { text-align: right; }
.rpt-hd { border-bottom: 2px solid var(--c-brand); padding-bottom: 14px; }
.brand { font-size: 11.5px; color: var(--c-ink-3); letter-spacing: 1px; }
.rpt-hd h1 { font-size: 24px; margin: 8px 0 6px; letter-spacing: 2px; }
.sub { font-size: 13px; color: var(--c-ink-2); }
.meta { display: flex; gap: 18px; flex-wrap: wrap; font-size: 11.5px; color: var(--c-ink-3); margin-top: 10px; }

.blk { margin-top: 22px; }
.blk h2 { font-size: 14px; margin: 0 0 12px; padding-left: 9px; border-left: 3px solid var(--c-brand-2); }

.conclusion { display: flex; gap: 24px; align-items: center; }
.score-box { text-align: center; min-width: 128px; }
.score { font-size: 44px; font-weight: 700; line-height: 1; color: var(--c-brand); font-variant-numeric: tabular-nums; }
.score-unit { font-size: 11.5px; color: var(--c-ink-3); margin: 4px 0 8px; }
.kpis { flex: 1; display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.kpi { border: 1px solid var(--c-line); border-radius: 8px; padding: 10px 12px; }
.kpi b { display: block; font-size: 18px; font-variant-numeric: tabular-nums; }
.kpi span { font-size: 11px; color: var(--c-ink-3); }
.bad { color: var(--c-bad) !important; }

.lead { font-size: 12.5px; line-height: 1.9; color: var(--c-ink-2); margin: 14px 0 0; }

.dist { display: flex; height: 12px; border-radius: 6px; overflow: hidden; background: #eef2f7; }
.legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 11.5px; color: var(--c-ink-2); margin: 10px 0 16px; }
.legend i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 5px; }
.muted { color: var(--c-ink-3); }
.analysis-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.chart-card { border: 1px solid var(--c-line); border-radius: 9px; padding: 13px; min-width: 0; }
.chart-card h3 { margin: 0 0 13px; font-size: 12.5px; }
.chart-row { display: grid; grid-template-columns: 100px 1fr 38px 62px; align-items: center; gap: 7px; margin: 10px 0; font-size: 10.5px; }
.chart-row > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chart-row small { color: var(--c-ink-3); text-align: right; font-size: 9px; }
.chart-track { height: 8px; background: #edf2f7; border-radius: 8px; overflow: hidden; }
.chart-track i { display: block; height: 100%; background: linear-gradient(90deg, #70aada, #2f6fb3); }
.donut-card { text-align: center; }.donut-card svg { width: 160px; max-width: 100%; }
.donut-base { fill: none; stroke: #edf1f6; stroke-width: 18; }
.donut-segment { fill: none; stroke-width: 18; transform: rotate(-90deg); transform-origin: 80px 80px; }
.donut-total { font-size: 26px; font-weight: 700; fill: #1b2a3a; }.donut-label { font-size: 10px; fill: #66758a; }
.histogram { height: 130px; display: flex; align-items: flex-end; justify-content: space-around; border-bottom: 1px solid var(--c-line); }
.histogram-column { height: 100%; width: 18%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 4px; font-size: 10px; }
.histogram-column i { display: block; width: 65%; min-height: 3px; border-radius: 4px 4px 0 0; }
.histogram-column span { padding-bottom: 5px; color: var(--c-ink-2); }
.chart-note { color: var(--c-ink-3); font-size: 10px; margin: 10px 0 0; }
.category-stack + .category-stack { margin-top: 12px; }
.category-stack-label { display: flex; justify-content: space-between; gap: 10px; margin-bottom: 5px; font-size: 10.5px; }
.category-stack-label span { color: var(--c-ink-3); }
.stack { display: flex; height: 10px; border-radius: 7px; overflow: hidden; background: #edf1f6; }
.stack i { min-width: 1px; }
.hierarchy-chart { grid-column: 1 / -1; }
.subheading { font-size: 12px; margin: 18px 0 8px; }

.tbl { width: 100%; border-collapse: collapse; font-size: 12px; }
.tbl th { text-align: left; background: #fafbfc; color: var(--c-ink-2); font-weight: 600; padding: 8px 10px; border: 1px solid var(--c-line); }
.tbl td { padding: 8px 10px; border: 1px solid var(--c-line); }
.notes ul { margin: 0; padding-left: 18px; font-size: 11.5px; color: var(--c-ink-2); line-height: 1.85; }

.rpt-ft {
  margin-top: 26px; padding-top: 10px; border-top: 1px solid var(--c-line);
  display: flex; justify-content: space-between; font-size: 10.5px; color: var(--c-ink-3);
}

@media print {
  .toolbar { display: none !important; }
  :global(.l-sidebar),
  :global(.l-topbar) { display: none !important; }
  :global(html),
  :global(body),
  :global(#app),
  :global(.l-shell),
  :global(.l-main),
  :global(.l-content) {
    display: block !important;
    width: auto !important;
    height: auto !important;
    min-height: 0 !important;
    overflow: visible !important;
  }
  :global(body) {
    background: #fff !important;
    color: #1b2a3a !important;
    font-size: 10pt;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  :global(.l-content) { padding: 0 !important; }
  .sheet {
    width: auto;
    max-width: none;
    margin: 0;
    padding: 0;
    border: 0;
    border-radius: 0;
    box-shadow: none;
  }
  .cover { min-height: 260mm; }
  .rpt-hd { break-after: avoid-page; page-break-after: avoid; }
  .blk { margin-top: 16px; }
  .blk h2 { break-after: avoid-page; page-break-after: avoid; }
  .tbl { font-size: 9pt; }
  .tbl thead { display: table-header-group; }
  .tbl tr { break-inside: avoid; page-break-inside: avoid; }
  .tbl th, .tbl td { padding: 5px 7px; border-color: #cdd5df; }
  .score { font-size: 38px; }
  .kpi { padding: 7px 9px; }
  .rpt-ft { break-inside: avoid; page-break-inside: avoid; }
  @page { size: A4; margin: 14mm 15mm; }
}
</style>
