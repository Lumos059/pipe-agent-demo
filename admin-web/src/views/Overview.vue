<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, LEVELS } from '../api/client'
import StatCard from '../components/StatCard.vue'
import LevelTag from '../components/LevelTag.vue'
import { useProject } from '../composables/useProject'

const { currentProjectId, currentProjectName, currentBatchId } = useProject()

const group = ref(null)
const data = ref(null)
const loading = ref(true)

const agentLink = computed(() => ({
  path: '/chat',
  query: currentProjectId.value
    ? { projectId: currentProjectId.value, batchId: currentBatchId.value, projectName: currentProjectName.value }
    : {}
}))

const totalLevel = computed(() =>
  (data.value?.levelDist || []).reduce((s, x) => s + x.count, 0) || 0
)
const pct = (count) => (totalLevel.value ? Math.round(count * 100 / totalLevel.value) : 0)

async function load() {
  loading.value = true
  try {
    const projects = await api.projects()
    group.value = projects.find((p) => p.levelNo === 1) || projects[0] || null
    if (group.value) data.value = await api.overviewGroup(group.value.id)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else-if="data">
    <div class="head">
      <div>
        <div class="head-title">{{ group?.name || '项目群' }}</div>
        <div class="head-sub">
          {{ data.categories.length }} 个专业 · {{ data.kpi.segments }} 根管段 ·
          已评 {{ data.kpi.submitted }} 根 · 每类独立批次与标准
        </div>
      </div>
      <div class="head-actions">
        <router-link to="/ledger" class="p-btn">管段台账</router-link>
        <router-link :to="agentLink" class="p-btn primary">让智能体带我录</router-link>
      </div>
    </div>

    <div v-if="currentProjectId" class="current-bar">
      <span class="current-bar-label">当前项目</span>
      <b class="current-bar-name">{{ currentProjectName || '—' }}</b>
      <router-link :to="`/projects/${currentProjectId}`" class="p-btn sm">返回工作台</router-link>
    </div>

    <div class="p-grid c4" style="margin-bottom: 14px">
      <StatCard label="管段总数" :value="data.kpi.segments" unit="根" hint="五类管道合计" />
      <StatCard label="已出分" :value="data.kpi.submitted" unit="根"
                :hint="`完成度 ${data.kpi.progress}%`" tone="ok" />
      <StatCard label="一票否决" :value="data.kpi.vetoCount" unit="根" hint="无论得分，强制更换" tone="bad" />
      <StatCard label="平均得分" :value="data.kpi.avgScore ?? '—'" unit="分" hint="已录管段等权平均" />
    </div>

    <div class="p-grid">
      <section class="p-card">
        <div class="p-card-hd">
          <h2>判定等级分布</h2>
          <span class="spacer" />
          <span class="hint">共 {{ totalLevel }} 根已评</span>
        </div>
        <div class="p-card-bd">
          <div class="dist">
            <i v-for="lv in data.levelDist" :key="lv.code"
               :style="{ flex: lv.count || 0.001, background: LEVELS[lv.code].color }" />
          </div>
          <div class="legend">
            <div v-for="lv in data.levelDist" :key="lv.code" class="legend-item">
              <span class="dot" :style="{ background: LEVELS[lv.code].color }" />
              <span class="lv-code">{{ lv.code }} 级</span>
              <span class="lv-name">{{ lv.name }}</span>
              <div class="lv-bar"><i :style="{ width: pct(lv.count) + '%', background: LEVELS[lv.code].color }" /></div>
              <span class="lv-count">{{ lv.count }} 根 · {{ pct(lv.count) }}%</span>
            </div>
          </div>
          <div class="foot-note">
            判定线：≥90 Ⅳ 继续运行 / 80–89 Ⅲ 评估后更换 / 70–79 Ⅱ 限期更换 / &lt;70 Ⅰ 强制更换；
            命中一票否决者直接判 Ⅰ 级（分数照算）。
          </div>
        </div>
      </section>

      <section class="p-card">
        <div class="p-card-hd">
          <h2>待录入管段</h2>
          <span class="spacer" />
          <router-link to="/ledger" class="p-btn sm ghost">全部 →</router-link>
        </div>
        <div class="p-card-bd">
          <div v-if="!data.pending.length" class="p-empty">全部录完了。</div>
          <div v-for="s in data.pending.slice(0, 8)" :key="s.id" class="pending-row">
            <div>
              <div class="pending-code">{{ s.code }}</div>
              <div class="muted">{{ s.categoryName }} · {{ s.name }}</div>
            </div>
            <router-link :to="`/segments/${s.id}/fill`" class="p-btn sm">去录入</router-link>
          </div>
          <div v-if="data.pending.length > 8" class="muted" style="padding: 8px 0 0">
            还有 {{ data.pending.length - 8 }} 根待录，点右上「全部 →」查看
          </div>
        </div>
      </section>
    </div>

    <section class="p-card" style="margin-top: 14px">
      <div class="p-card-hd">
        <h2>各专业体检进度</h2>
        <span class="spacer" />
        <span class="hint">每类一个批次，绑定各自类别的标准版本</span>
      </div>
      <table class="p-table">
        <thead>
          <tr>
            <th style="width: 130px">专业</th>
            <th>子项目</th>
            <th style="width: 120px">批次</th>
            <th style="width: 90px">管段</th>
            <th style="width: 150px">已评</th>
            <th style="width: 90px">均分</th>
            <th style="width: 110px">状态</th>
            <th style="width: 100px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in data.categories" :key="c.projectId">
            <td><span class="p-tag due">{{ c.categoryName }}</span></td>
            <td>{{ c.name }}</td>
            <td class="muted">{{ c.batchNo || '—' }}</td>
            <td class="num">{{ c.total }}</td>
            <td>
              <div class="inline">
                <div class="p-progress" style="flex: 1">
                  <i :style="{ width: (c.total ? Math.round(c.done * 100 / c.total) : 0) + '%' }" />
                </div>
                <span class="num">{{ c.done }}/{{ c.total }}</span>
              </div>
            </td>
            <td class="num">{{ c.avgScore ?? '—' }}</td>
            <td>
              <span class="p-tag" :class="c.done === c.total && c.total > 0 ? 'due' : ''">
                {{ c.total === 0 ? '无管段' : c.done === c.total ? '已录完' : `待录 ${c.total - c.done} 根` }}
              </span>
              <span v-if="c.vetoCount" class="p-tag I" style="margin-left: 4px">否决 {{ c.vetoCount }}</span>
            </td>
            <td><router-link :to="`/projects/${c.projectId}`" class="p-btn sm">工作台</router-link></td>
          </tr>
        </tbody>
      </table>
    </section>
  </template>

  <div v-else class="p-empty">还没有项目数据。</div>
</template>

<style scoped>
.head { display: flex; align-items: flex-end; gap: 16px; margin-bottom: 14px; }
.head-title { font-size: 18px; font-weight: 700; letter-spacing: -.3px; }
.head-sub { font-size: 12.5px; color: var(--c-ink-3); margin-top: 4px; }
.head-actions { margin-left: auto; display: flex; gap: 8px; align-items: center; }
.current-bar { display: flex; align-items: center; gap: 10px; margin: -4px 0 14px; padding: 9px 12px; border: 1px solid #dfeaf5; border-radius: 9px; background: #f6fafd; }
.current-bar-label { color: #64809c; font-size: 10px; font-weight: 700; letter-spacing: .5px; }
.current-bar-name { color: #2b4864; font-size: 12.5px; font-weight: 600; }
.current-bar .p-btn { margin-left: auto; }

.dist { display: flex; height: 24px; border-radius: 12px; overflow: hidden; background: #eef2f7; }
.dist > i { display: block; transition: flex .4s ease; }

.legend { margin-top: 18px; }
.legend-item { display: grid; grid-template-columns: 9px 36px 1fr 120px 100px; align-items: center; gap: 9px; margin-bottom: 11px; font-size: 12px; }
.dot { width: 9px; height: 9px; border-radius: 3px; }
.lv-code { font-weight: 700; }
.lv-name { color: var(--c-ink-2); }
.lv-bar { height: 6px; border-radius: 4px; background: #eef2f7; overflow: hidden; }
.lv-bar i { display: block; height: 100%; border-radius: inherit; }
.lv-count { text-align: right; color: var(--c-ink-2); font-variant-numeric: tabular-nums; white-space: nowrap; }

.foot-note {
  margin-top: 14px; padding-top: 12px; border-top: 1px dashed var(--c-line);
  font-size: 11.5px; color: var(--c-ink-3); line-height: 1.7;
}

.pending-row { display: flex; align-items: center; gap: 10px; padding: 10px 0; border-bottom: 1px solid #f2f5f8; }
.pending-row:last-child { border-bottom: 0; }
.pending-code { font-weight: 600; font-size: 13px; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.inline { display: flex; align-items: center; gap: 10px; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.spacer { flex: 1; }
</style>
