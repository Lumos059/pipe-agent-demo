<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api/client'
import { useBatch } from '../composables/useBatch'

const route = useRoute()
const router = useRouter()
const { bootstrap } = useBatch()

const segmentId = Number(route.params.id)
const requestedBatchId = route.query.batchId ? Number(route.query.batchId) : null
const form = ref(null)
const batchId = ref(null)
const loading = ref(true)
const submitting = ref(false)
const error = ref('')
const answers = reactive({})

const items = computed(() =>
  (form.value?.standard?.dimensions || []).flatMap((d) =>
    d.items.map((it) => ({ ...it, dimName: d.name, dimWeight: d.weight }))
  )
)

const doneCount = computed(() => Object.values(answers).filter((a) => a && (a.value !== null && a.value !== '')).length)
const progress = computed(() => (items.value.length ? Math.round((doneCount.value / items.value.length) * 100) : 0))

function fmtLevel(lv) {
  if (lv.label) return lv.label
  const p = []
  if (lv.ge != null) p.push(`≥${lv.ge}`)
  if (lv.gt != null) p.push(`>${lv.gt}`)
  if (lv.le != null) p.push(`≤${lv.le}`)
  if (lv.lt != null) p.push(`<${lv.lt}`)
  return p.join(' 且 ')
}

/** 与后端 ValueSampler 同口径：选档位时反推一个落在档内的值 */
function sampleOf(item, lv) {
  if (lv.label) return lv.label
  let v
  if (lv.ge != null && lv.le != null) v = (lv.ge + lv.le) / 2
  else if (lv.gt != null && lv.le != null) v = (lv.gt + lv.le) / 2
  else if (lv.ge != null && lv.lt != null) v = (lv.ge + lv.lt) / 2
  else if (lv.gt != null && lv.lt != null) v = (lv.gt + lv.lt) / 2
  else if (lv.ge != null) v = item.unit === '%' && lv.ge >= 90 ? Math.min(100, lv.ge + 1) : lv.ge * 1.02
  else if (lv.gt != null) v = lv.gt * 1.02
  else if (lv.le != null) v = lv.le * 0.98
  else if (lv.lt != null) v = lv.lt * 0.98
  return v == null ? null : Math.round(v * 1000) / 1000
}

function pick(item, lv) {
  answers[item.code] = {
    score: lv.score,
    value: sampleOf(item, lv),
    source: item.defaultSource || 'MANUAL'
  }
}

function setValue(item, raw) {
  if (raw === '' || raw === null) {
    delete answers[item.code]
    return
  }
  const n = Number(raw)
  answers[item.code] = {
    score: null,
    value: Number.isNaN(n) ? raw : n,
    source: item.defaultSource || 'MANUAL'
  }
}

function clearItem(item) {
  delete answers[item.code]
}

function activeScore(item) {
  return answers[item.code]?.score ?? null
}

function payload() {
  return items.value
    .filter((it) => answers[it.code])
    .map((it) => ({
      code: it.code,
      source: answers[it.code].source || 'MANUAL',
      value: answers[it.code].value,
      missing: false
    }))
}

async function saveDraft() {
  try {
    await api.draft(segmentId, batchId.value, payload())
    error.value = ''
    alert(`已暂存 ${payload().length} 项（暂存不评分、不计完成度）`)
  } catch (e) {
    error.value = e.message
  }
}

async function submit() {
  submitting.value = true
  error.value = ''
  try {
    await api.submit(segmentId, batchId.value, payload())
    router.push(`/segments/${segmentId}/result?batchId=${batchId.value}`)
  } catch (e) {
    error.value = e.message
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  await bootstrap()
  try {
    form.value = await api.form(segmentId, requestedBatchId)
    batchId.value = form.value.batchId
    for (const ex of form.value.existing || []) {
      answers[ex.code] = { score: ex.score, value: ex.display, source: ex.source }
    }
    for (const draft of form.value.draftItems || []) {
      const standardItem = items.value.find((item) => item.code === draft.code)
      const selectedLevel = standardItem?.levels?.find((level) => level.label === draft.value)
      answers[draft.code] = { score: selectedLevel?.score ?? null, value: draft.value, source: draft.source }
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else-if="form">
    <!-- 头部：上下文 + 进度 + 动作 -->
    <div class="p-card hd">
      <div class="hd-l">
        <div class="hd-code">{{ form.segment.code }}</div>
        <div class="hd-name">{{ form.segment.name }}</div>
        <div class="hd-meta">
          {{ form.segment.categoryName }} · {{ form.standard.versionName }} ·
          {{ form.segment.itemCount || 0 }} 项（标准版本已锁定，报告按此快照生成）
        </div>
      </div>
      <div class="hd-r">
        <div class="prog">
          <div class="p-progress" style="width: 160px"><i :style="{ width: progress + '%' }" /></div>
          <span class="muted">{{ doneCount }}/{{ items.length }} 项</span>
        </div>
        <button class="p-btn" @click="saveDraft">暂存草稿</button>
        <button class="p-btn primary" :disabled="submitting" @click="submit">
          {{ submitting ? '提交中…' : '提交并评分' }}
        </button>
      </div>
    </div>

    <div v-if="error" class="err">{{ error }}</div>

    <!-- 维度分组 -->
    <section v-for="d in form.standard.dimensions" :key="d.code" class="p-card dim">
      <div class="dim-hd">
        <span class="dim-name">{{ d.name }}</span>
        <span class="p-tag due">权重 {{ d.weight }}%</span>
        <span class="spacer" />
        <span class="muted">{{ d.items.length }} 项</span>
      </div>

      <div v-for="it in d.items" :key="it.code" class="item">
        <div class="item-l">
          <div class="item-name">
            {{ it.name }}
            <span v-if="it.vetoOnScore" class="p-tag I" style="margin-left: 6px">否决项</span>
          </div>
          <div class="item-meta">
            {{ it.code }}<template v-if="it.unit"> · 单位 {{ it.unit }}</template>
            <template v-if="it.basis"> · {{ it.basis }}</template>
          </div>
        </div>

        <div class="item-r">
          <button
            v-for="lv in it.levels" :key="lv.score"
            class="opt" :class="['s' + lv.score, { on: activeScore(it) === lv.score }]"
            @click="pick(it, lv)"
          >
            <b>{{ lv.score }}</b>
            <span>{{ fmtLevel(lv) }}</span>
          </button>

          <div v-if="it.ruleType === 'NUMERIC'" class="val">
            <input
              class="p-input" style="width: 96px" type="number" step="any"
              placeholder="实测值"
              :value="activeScore(it) === null ? (answers[it.code]?.value ?? '') : answers[it.code]?.value"
              @change="setValue(it, $event.target.value)"
            />
            <button v-if="answers[it.code]" class="p-btn sm ghost" @click="clearItem(it)">清除</button>
          </div>
        </div>
      </div>
    </section>

    <div class="foot">
      <span class="muted">
        选档位即按该档反推一个代表性实测值；数值型细项也可直接填实测值（正式版必须填实测值）。
      </span>
      <span class="spacer" />
      <router-link to="/ledger" class="p-btn">返回台账</router-link>
      <button class="p-btn primary" :disabled="submitting" @click="submit">提交并评分</button>
    </div>
  </template>
</template>

<style scoped>
.hd { display: flex; align-items: center; gap: 16px; padding: 16px; }
.hd-code { font-size: 12px; color: var(--c-ink-3); font-variant-numeric: tabular-nums; }
.hd-name { font-size: 16px; font-weight: 700; margin-top: 2px; }
.hd-meta { font-size: 12px; color: var(--c-ink-3); margin-top: 5px; }
.hd-r { margin-left: auto; display: flex; align-items: center; gap: 10px; }
.prog { display: flex; align-items: center; gap: 8px; }

.err {
  margin-top: 12px; background: #fdeaea; color: var(--c-bad);
  border: 1px solid #f3d2d0; border-radius: var(--radius-sm); padding: 10px 12px; font-size: 12.5px;
}

.dim { margin-top: 14px; }
.dim-hd { display: flex; align-items: center; gap: 9px; padding: 12px 16px; border-bottom: 1px solid var(--c-line); }
.dim-name { font-weight: 700; font-size: 13.5px; }

.item { display: flex; gap: 16px; padding: 13px 16px; border-bottom: 1px solid #f3f6f9; }
.item:last-child { border-bottom: 0; }
.item-l { flex: 0 0 330px; }
.item-name { font-size: 12.5px; line-height: 1.55; font-weight: 500; }
.item-meta { font-size: 11px; color: var(--c-ink-3); margin-top: 4px; line-height: 1.5; }
.item-r { flex: 1; display: flex; flex-wrap: wrap; gap: 7px; align-items: flex-start; }

.opt {
  display: flex; align-items: center; gap: 7px;
  max-width: 100%;
  border: 1px solid var(--c-line); background: #fff;
  border-radius: var(--radius-sm); padding: 6px 9px;
  font-size: 11.5px; font-family: inherit; color: var(--c-ink-2);
  cursor: pointer; text-align: left; transition: all .12s;
}
.opt:hover { border-color: #b9cee4; background: #fafcff; }
.opt b {
  flex: 0 0 16px; height: 16px; border-radius: 4px;
  color: #fff; font-size: 10.5px; line-height: 16px; text-align: center;
}
.opt.s4 b { background: var(--c-ok); }
.opt.s3 b { background: var(--c-warn); }
.opt.s2 b { background: var(--c-mid); }
.opt.s1 b { background: var(--c-bad); }
.opt.on { border-color: var(--c-brand-2); background: var(--c-brand-soft); box-shadow: 0 0 0 2px rgba(47,111,179,.1); }

.val { display: flex; align-items: center; gap: 6px; }

.foot {
  display: flex; align-items: center; gap: 10px;
  margin: 14px 0 4px; padding: 12px 16px;
  background: #fff; border: 1px solid var(--c-line); border-radius: var(--radius);
}
.muted { color: var(--c-ink-3); font-size: 12px; }
.spacer { flex: 1; }
</style>
