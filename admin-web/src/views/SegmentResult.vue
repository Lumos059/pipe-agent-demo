<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, LEVELS } from '../api/client'
import { useBatch } from '../composables/useBatch'
import ScoreRing from '../components/ScoreRing.vue'
import DimBar from '../components/DimBar.vue'
import LevelTag from '../components/LevelTag.vue'

const route = useRoute()
const { bootstrap } = useBatch()

const segmentId = Number(route.params.id)
const batchId = ref(route.query.batchId ? Number(route.query.batchId) : null)
const r = ref(null)
const loading = ref(true)

const scoreLabel = { 4: 'Ⅳ', 3: 'Ⅲ', 2: 'Ⅱ', 1: 'Ⅰ' }

const ladder = computed(() => {
  const order = ['IV', 'III', 'II', 'I']
  return order.map((code) => ({ ...LEVELS[code], active: r.value?.levelCode === code }))
})

const weak = computed(() =>
  (r.value?.items || []).filter((i) => i.score != null && i.score <= 2).sort((a, b) => a.score - b.score)
)

onMounted(async () => {
  await bootstrap()
  try {
    if (!batchId.value) {
      const history = await api.segmentHistory(segmentId)
      batchId.value = history.records?.[0]?.batchId || null
    }
    r.value = await api.result(segmentId, batchId.value)
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else-if="r">
    <div class="p-card hero">
      <ScoreRing :score="r.total" :level="r.levelCode" />

      <div class="hero-mid">
        <div class="hero-title">
          本次判定
          <LevelTag :code="r.levelCode" />
          <span v-if="r.veto" class="p-tag I" style="margin-left: 6px">一票否决</span>
        </div>
        <div class="hero-sub">
          算法版本 {{ r.calcVersion }} · 录入 {{ r.filledItems }}/{{ r.totalItems }} 项
        </div>

        <div class="ladder">
          <div v-for="s in ladder" :key="s.code" class="step" :class="{ active: s.active }">
            <b :style="{ color: s.color }">{{ s.code }}</b>
            <span>{{ s.name }}</span>
            <em>{{ s.desc }}</em>
          </div>
        </div>

        <div v-if="r.veto" class="veto">
          <b>命中一票否决，判定强制为 Ⅰ 级。</b>
          按分数本应为 {{ r.scoreLevelCode }} 级（{{ r.scoreLevelName }}），但否决优先于分数；
          得分照常展示，便于追溯。
          <div class="veto-list">
            <span v-for="(h, i) in r.vetoHits" :key="i">· {{ h }}</span>
          </div>
        </div>
      </div>

      <div class="hero-actions">
        <router-link to="/ledger" class="p-btn">返回台账</router-link>
        <router-link :to="`/segments/${segmentId}/history`" class="p-btn">批次记录</router-link>
        <router-link :to="`/segments/${segmentId}/compare`" class="p-btn">历史比对</router-link>
        <router-link v-if="batchId" :to="`/reports/segment/${segmentId}?batchId=${batchId}`" class="p-btn">正式报告</router-link>
        <router-link
          :to="batchId ? `/segments/${segmentId}/fill?batchId=${batchId}` : `/segments/${segmentId}/fill`"
          class="p-btn primary"
        >继续录入</router-link>
      </div>
    </div>

    <div class="p-grid c2" style="margin-top: 14px">
      <section class="p-card">
        <div class="p-card-hd"><h2>维度得分</h2><span class="spacer" /><span class="hint">达成率 = 均分 ÷ 4 × 100</span></div>
        <div class="p-card-bd">
          <DimBar v-for="d in r.dims" :key="d.code" :name="d.name" :weight="d.weight"
                  :score="d.score100" />
          <div class="note">
            有效权重已归一化：某维度全部“—”时从分母剔除，其余维度按比例放大，保证总分仍是百分制。
          </div>
        </div>
      </section>

      <section class="p-card">
        <div class="p-card-hd"><h2>优先整改</h2><span class="spacer" /><span class="hint">{{ weak.length }} 项 ≤2 分</span></div>
        <div class="p-card-bd">
          <div v-if="!weak.length" class="p-empty">没有 ≤2 分的细项，按周期巡检即可。</div>
          <div v-for="it in weak.slice(0, 8)" :key="it.code" class="weak-row">
            <span class="p-tag" :class="r.levelCode">{{ it.score }} 分</span>
            <div>
              <div class="weak-name">{{ it.name }}</div>
              <div class="muted">{{ it.dimensionName }}</div>
            </div>
          </div>
        </div>
      </section>
    </div>

    <section class="p-card" style="margin-top: 14px">
      <div class="p-card-hd">
        <h2>细项评分明细</h2>
        <span class="spacer" />
        <span class="hint">图表与明细同源，均由评分引擎一次算出</span>
      </div>
      <table class="p-table">
        <thead>
          <tr>
            <th style="width: 46px">序号</th>
            <th>评判细项</th>
            <th style="width: 130px">维度</th>
            <th style="width: 100px">来源</th>
            <th style="width: 120px">实测 / 接口值</th>
            <th style="width: 70px">得分</th>
            <th style="width: 80px">判定</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(it, i) in r.items" :key="it.code">
            <td class="muted">{{ i + 1 }}</td>
            <td>{{ it.name }}</td>
            <td class="muted">{{ it.dimensionName }}</td>
            <td><span class="p-tag mute">{{ it.source === 'API' ? '接口取数' : '人工录入' }}</span></td>
            <td class="num">{{ it.display }}{{ it.unit ? ' ' + it.unit : '' }}</td>
            <td class="num" :style="{ color: it.score <= 2 ? 'var(--c-bad)' : '' }">
              {{ it.score ?? '—' }}
            </td>
            <td>
              <span v-if="it.score" class="p-tag" :class="it.score === 4 ? 'IV' : it.score === 3 ? 'III' : it.score === 2 ? 'II' : 'I'">
                {{ scoreLabel[it.score] }}
              </span>
              <span v-else class="muted">不计分</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </template>
</template>

<style scoped>
.hero { display: flex; gap: 22px; padding: 18px; align-items: flex-start; }
.hero-mid { flex: 1; min-width: 0; }
.hero-title { font-size: 15px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
.hero-sub { font-size: 12px; color: var(--c-ink-3); margin-top: 5px; }
.hero-actions { display: flex; flex-direction: column; gap: 8px; }

.ladder { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 14px; }
.step { border: 1px solid var(--c-line); border-radius: var(--radius-sm); padding: 8px 10px; background: #fafbfd; }
.step b { display: block; font-size: 13px; }
.step span { font-size: 11.5px; color: var(--c-ink-2); }
.step em { display: block; font-style: normal; font-size: 10.5px; color: var(--c-ink-3); margin-top: 2px; }
.step.active { background: #fff; border-color: var(--c-brand-2); box-shadow: 0 0 0 2px rgba(47,111,179,.12); }

.veto { margin-top: 12px; background: #fdf7f7; border: 1px solid #f3d2d0; border-radius: var(--radius-sm); padding: 10px 12px; font-size: 12px; color: #8f322c; line-height: 1.65; }
.veto b { color: var(--c-bad); }
.veto-list { margin-top: 4px; color: #a5564f; }

.note { margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--c-line); font-size: 11.5px; color: var(--c-ink-3); line-height: 1.7; }

.weak-row { display: flex; gap: 10px; align-items: flex-start; padding: 8px 0; border-bottom: 1px solid #f3f6f9; }
.weak-row:last-child { border-bottom: 0; }
.weak-name { font-size: 12.5px; line-height: 1.5; }
.muted { color: var(--c-ink-3); font-size: 11.5px; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.spacer { flex: 1; }
</style>
