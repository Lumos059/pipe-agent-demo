<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useRouter } from 'vue-router'
import { api, auth } from '../api/client'
import AppModal from '../components/AppModal.vue'

const route = useRoute()
const router = useRouter()
const v = ref(null)
const loading = ref(true)
const open = ref({})
const editing = ref(false)
const editData = ref(null)
const saving = ref(false)
const error = ref('')
const showDraftDialog = ref(false)
const draftForm = ref({ versionNo: '', versionName: '' })
const isAdmin = computed(() => auth.user()?.role === 'ADMIN')
const statusNames = { ENABLED: '当前生效', DRAFT: '草稿', ARCHIVED: '历史版本', DISABLED: '已停用' }

const totalItems = computed(() => (v.value?.dimensions || []).reduce((s, d) => s + d.items.length, 0))
const weightSum = computed(() => (v.value?.dimensions || []).reduce((s, d) => s + d.weight, 0))

/** 判定线 → 一行可读文本（数值档用边界，定性档用文案） */
function fmtLevel(lv) {
  if (lv.label) return lv.label
  const p = []
  if (lv.ge != null) p.push(`≥${trim(lv.ge)}`)
  if (lv.gt != null) p.push(`>${trim(lv.gt)}`)
  if (lv.le != null) p.push(`≤${trim(lv.le)}`)
  if (lv.lt != null) p.push(`<${trim(lv.lt)}`)
  return p.join(' 且 ')
}
function trim(n) {
  return Number.isInteger(n) ? n : n
}

async function load() {
  loading.value = true
  try {
    v.value = await api.version(route.params.id)
    v.value.dimensions.forEach((d) => (open.value[d.code] = true))
    editing.value = false
    editData.value = null
    error.value = ''
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function startEditing() {
  editData.value = JSON.parse(JSON.stringify(v.value))
  editing.value = true
  error.value = ''
}

function openDraftDialog() {
  draftForm.value = { versionNo: '', versionName: `${v.value.versionName}（修订）` }
  error.value = ''
  showDraftDialog.value = true
}

async function createDraft() {
  if (!draftForm.value.versionNo.trim() || !draftForm.value.versionName.trim()) {
    error.value = '请填写版本号和版本名称'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const draft = await api.createStandardDraft(v.value.id, {
      versionNo: draftForm.value.versionNo.trim(),
      versionName: draftForm.value.versionName.trim()
    })
    showDraftDialog.value = false
    await router.push(`/standards/${draft.id}`)
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function addDimension() {
  editData.value.dimensions.push({
    code: '', name: '', weight: 0, sortNo: editData.value.dimensions.length + 1, items: []
  })
}

function addItem(dimension) {
  dimension.items.push({
    dimensionCode: dimension.code, code: '', name: '', unit: '', ruleType: 'QUALITATIVE',
    levels: [
      { score: 4, label: '良好' }, { score: 3, label: '较好' },
      { score: 2, label: '一般' }, { score: 1, label: '较差' }
    ],
    vetoOnScore: null, noDataPolicy: 'EXCLUDE', basis: '', note: '', online: '', offline: '',
    sources: ['MANUAL'], defaultSource: 'MANUAL'
  })
}

function addVeto() {
  editData.value.vetoClauses.push({ code: '', itemCode: '', text: '' })
}

function changeRuleType(item) {
  item.levels = item.levels.map((level, index) => item.ruleType === 'QUALITATIVE'
    ? { score: 4 - index, label: '' }
    : { score: 4 - index, ge: null, gt: null, le: null, lt: null })
}

function setBound(level, bound, value) {
  level[bound] = value === '' ? null : Number(value)
}

async function saveDraft() {
  saving.value = true
  error.value = ''
  try {
    const updated = await api.updateStandardDraft(v.value.id, {
      versionName: editData.value.versionName,
      effectiveDate: editData.value.effectiveDate,
      source: editData.value.source,
      thresholds: editData.value.thresholds,
      dimensions: editData.value.dimensions,
      vetoClauses: editData.value.vetoClauses
    })
    v.value = updated
    editing.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function publishDraft() {
  if (!window.confirm('发布后将成为该类别当前生效标准，原生效版本将归档。确认发布？')) return
  saving.value = true
  error.value = ''
  try {
    v.value = await api.publishStandard(v.value.id)
    editing.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

watch(() => route.params.id, load)
onMounted(load)
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <div v-else-if="error && !v" class="p-card p-empty">{{ error }}</div>

  <template v-else-if="v">
    <div class="hero p-card">
      <div class="hero-l">
        <div class="hero-title">{{ v.versionName }}</div>
        <div class="hero-sub">{{ v.categoryName }} · {{ v.versionNo }} · 生效 {{ v.effectiveDate || '—' }}</div>
        <div class="hero-src">来源：{{ v.source || '未填写' }}</div>
        <span class="p-tag" :class="v.status === 'ENABLED' ? 'due' : 'mute'">
          {{ statusNames[v.status] || v.status }}{{ v.locked ? ' · 已锁定' : '' }}
        </span>
      </div>
      <div class="hero-r">
        <div class="kpi"><b>{{ v.dimensions.length }}</b><span>维度</span></div>
        <div class="kpi"><b>{{ totalItems }}</b><span>细项</span></div>
        <div class="kpi"><b>{{ weightSum }}%</b><span>权重合计</span></div>
        <div class="kpi"><b>{{ v.vetoClauses.length }}</b><span>否决条款</span></div>
      </div>
      <div v-if="isAdmin" class="hero-actions">
        <template v-if="v.status === 'DRAFT' && !v.locked">
          <button class="p-btn" @click="editing ? (editing = false) : startEditing()">
            {{ editing ? '取消编辑' : '编辑草稿' }}
          </button>
          <button class="p-btn primary" :disabled="saving || editing" @click="publishDraft">
            {{ saving ? '处理中…' : '校验并发布' }}
          </button>
        </template>
        <button v-else class="p-btn primary" @click="openDraftDialog">基于此版本创建草稿</button>
      </div>
    </div>

    <div v-if="error" class="edit-error">{{ error }}</div>

    <section v-if="editing && editData" class="p-card editor" style="margin-top: 14px">
      <div class="p-card-hd">
        <h2>编辑标准草稿</h2>
        <span class="spacer" />
        <button class="p-btn primary" :disabled="saving" @click="saveDraft">
          {{ saving ? '保存中…' : '保存草稿' }}
        </button>
      </div>
      <div class="p-card-bd">
        <div class="editor-grid">
          <label class="f"><span>版本名称</span><input v-model.trim="editData.versionName" class="p-input" /></label>
          <label class="f"><span>生效日期</span><input v-model="editData.effectiveDate" type="date" class="p-input" /></label>
          <label class="f"><span>标准来源</span><input v-model.trim="editData.source" class="p-input" /></label>
          <label class="f"><span>Ⅳ级阈值</span><input v-model.number="editData.thresholds.level4" type="number" class="p-input" /></label>
          <label class="f"><span>Ⅲ级阈值</span><input v-model.number="editData.thresholds.level3" type="number" class="p-input" /></label>
          <label class="f"><span>Ⅱ级阈值</span><input v-model.number="editData.thresholds.level2" type="number" class="p-input" /></label>
        </div>

        <div class="editor-section-hd">
          <div><strong>评判维度与细项</strong><span class="muted">维度权重发布时必须合计 100%</span></div>
          <button class="p-btn sm" @click="addDimension">＋ 添加维度</button>
        </div>
        <article v-for="(dimension, di) in editData.dimensions" :key="di" class="edit-dimension">
          <div class="dimension-fields">
            <label class="f"><span>维度编码</span><input v-model.trim="dimension.code" class="p-input" /></label>
            <label class="f"><span>维度名称</span><input v-model.trim="dimension.name" class="p-input" /></label>
            <label class="f"><span>权重 (%)</span><input v-model.number="dimension.weight" type="number" min="0" step="0.1" class="p-input" /></label>
            <button class="p-btn sm danger" @click="editData.dimensions.splice(di, 1)">删除维度</button>
          </div>
          <div v-for="(item, ii) in dimension.items" :key="ii" class="edit-item">
            <div class="item-fields">
              <label class="f"><span>细项编码</span><input v-model.trim="item.code" class="p-input" /></label>
              <label class="f"><span>细项名称</span><input v-model.trim="item.name" class="p-input" /></label>
              <label class="f"><span>单位</span><input v-model.trim="item.unit" class="p-input" /></label>
              <label class="f">
                <span>规则类型</span>
                <select v-model="item.ruleType" class="p-select" @change="changeRuleType(item)">
                  <option value="QUALITATIVE">定性选项</option><option value="NUMERIC">数值区间</option>
                </select>
              </label>
              <label class="f">
                <span>无数据策略</span>
                <select v-model="item.noDataPolicy" class="p-select">
                  <option value="EXCLUDE">剔除并归一化</option><option value="SCORE_2">保守计 2 分</option>
                </select>
              </label>
              <label class="f">
                <span>否决分值</span>
                <select v-model.number="item.vetoOnScore" class="p-select">
                  <option :value="null">不否决</option><option :value="1">1 分时否决</option>
                </select>
              </label>
              <button class="p-btn sm danger" @click="dimension.items.splice(ii, 1)">删除细项</button>
            </div>
            <div class="level-editor">
              <div v-for="level in item.levels" :key="level.score" class="level-edit-row">
                <span class="lv-no" :class="'s' + level.score">{{ level.score }}</span>
                <input v-if="item.ruleType === 'QUALITATIVE'" v-model.trim="level.label" class="p-input" placeholder="选项文案" />
                <template v-else>
                  <label v-for="bound in ['ge', 'gt', 'le', 'lt']" :key="bound" class="bound-field">
                    <span>{{ ({ ge: '≥', gt: '>', le: '≤', lt: '<' })[bound] }}</span>
                    <input :value="level[bound]" type="number" step="any" class="p-input"
                      @input="setBound(level, bound, $event.target.value)" />
                  </label>
                </template>
              </div>
            </div>
            <div class="item-meta">
              <label class="f"><span>依据</span><input v-model.trim="item.basis" class="p-input" /></label>
              <label class="f"><span>备注</span><input v-model.trim="item.note" class="p-input" /></label>
              <label class="f"><span>线上取数方法</span><input v-model.trim="item.online" class="p-input" /></label>
              <label class="f"><span>线下取数方法</span><input v-model.trim="item.offline" class="p-input" /></label>
              <label class="f">
                <span>可用数据源</span>
                <select v-model="item.sources" multiple class="p-select multi-source">
                  <option value="MANUAL">人工填报</option><option value="API">接口取数</option>
                </select>
              </label>
              <label class="f">
                <span>默认数据源</span>
                <select v-model="item.defaultSource" class="p-select">
                  <option v-for="source in item.sources" :key="source" :value="source">{{ source === 'API' ? '接口取数' : '人工填报' }}</option>
                </select>
              </label>
            </div>
          </div>
          <button class="p-btn sm" @click="addItem(dimension)">＋ 添加细项</button>
        </article>

        <div class="editor-section-hd">
          <div><strong>一票否决条款</strong><span class="muted">关联细项可留空</span></div>
          <button class="p-btn sm" @click="addVeto">＋ 添加条款</button>
        </div>
        <div v-for="(veto, index) in editData.vetoClauses" :key="index" class="veto-edit-row">
          <input v-model.trim="veto.code" class="p-input" placeholder="条款编码" />
          <select v-model="veto.itemCode" class="p-select">
            <option value="">不关联特定细项</option>
            <option v-for="item in editData.dimensions.flatMap(d => d.items)" :key="item.code" :value="item.code">{{ item.code }} · {{ item.name }}</option>
          </select>
          <input v-model.trim="veto.text" class="p-input" placeholder="否决条件描述" />
          <button class="p-btn sm danger" @click="editData.vetoClauses.splice(index, 1)">删除</button>
        </div>
        <div class="editor-footer">
          <button class="p-btn" @click="editing = false">取消</button>
          <button class="p-btn primary" :disabled="saving" @click="saveDraft">保存草稿</button>
        </div>
      </div>
    </section>

    <section class="p-card" style="margin-top: 14px">
      <div class="p-card-hd">
        <h2>四级判定阈值</h2>
        <span class="spacer" />
        <span class="hint">按分数判定；一票否决优先，命中即强制 Ⅰ 级</span>
      </div>
      <div class="p-card-bd">
        <div class="ladder">
          <div class="step iv">
            <b>≥ {{ v.thresholds.level4 }}</b><span>Ⅳ 级 · 继续运行</span>
          </div>
          <div class="step iii">
            <b>{{ v.thresholds.level3 }}–{{ v.thresholds.level4 - 1 }}</b><span>Ⅲ 级 · 评估后更换</span>
          </div>
          <div class="step ii">
            <b>{{ v.thresholds.level2 }}–{{ v.thresholds.level3 - 1 }}</b><span>Ⅱ 级 · 限期更换</span>
          </div>
          <div class="step i">
            <b>&lt; {{ v.thresholds.level2 }}</b><span>Ⅰ 级 · 强制更换</span>
          </div>
        </div>

        <div v-if="v.vetoClauses.length" class="veto">
          <div class="veto-hd">一票否决条款（命中任一即强制更换，与得分无关）</div>
          <div v-for="x in v.vetoClauses" :key="x.code" class="veto-row">
            <span class="p-tag I">{{ x.code }}</span>
            <span>{{ x.text }}</span>
            <span class="muted">关联细项 {{ x.itemCode }}</span>
          </div>
        </div>
      </div>
    </section>

    <section class="p-card" style="margin-top: 14px">
      <div class="p-card-hd">
        <h2>维度与细项</h2>
        <span class="spacer" />
        <span class="hint">点击维度可折叠</span>
      </div>

      <div v-for="d in v.dimensions" :key="d.code" class="dim-block">
        <div class="dim-hd" @click="open[d.code] = !open[d.code]">
          <span class="caret">{{ open[d.code] ? '▾' : '▸' }}</span>
          <span class="dim-name">{{ d.name }}</span>
          <span class="p-tag due">权重 {{ d.weight }}%</span>
          <span class="muted">{{ d.items.length }} 个细项</span>
          <span class="spacer" />
          <span class="muted">{{ d.code }}</span>
        </div>

        <table v-if="open[d.code] && d.items.length" class="p-table">
          <thead>
            <tr>
              <th style="width: 46px">序号</th>
              <th>评判细项</th>
              <th style="width: 40%">判定线（4 / 3 / 2 / 1）</th>
              <th>依据</th>
              <th style="width: 66px">否决</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(it, i) in d.items" :key="it.code">
              <td class="muted">{{ i + 1 }}</td>
              <td>
                <div class="item-name">{{ it.name }}</div>
                <div class="muted">{{ it.code }}<template v-if="it.unit"> · 单位 {{ it.unit }}</template></div>
              </td>
              <td>
                <div v-for="lv in it.levels" :key="lv.score" class="lv-line">
                  <span class="lv-no" :class="'s' + lv.score">{{ lv.score }}</span>
                  <span class="lv-text">{{ fmtLevel(lv) }}</span>
                </div>
              </td>
              <td class="muted basis">{{ it.basis }}</td>
              <td>
                <span v-if="it.vetoOnScore" class="p-tag I">得 {{ it.vetoOnScore }} 分</span>
                <span v-else class="muted">—</span>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-else-if="open[d.code]" class="p-empty">
          该维度尚未导入细项（骨架已就绪，补 JSON 即可，见 README「M1.5」）。
        </div>
      </div>
    </section>

    <AppModal v-model="showDraftDialog" title="创建标准版本草稿">
      <div class="draft-form">
        <p>将复制当前版本的全部阈值、维度、细项和否决条款。编辑草稿不会影响已生效版本。</p>
        <label class="f"><span>新版本号 <i>*</i></span><input v-model.trim="draftForm.versionNo" class="p-input" placeholder="例如 V1.2.0" /></label>
        <label class="f"><span>版本名称 <i>*</i></span><input v-model.trim="draftForm.versionName" class="p-input" /></label>
        <div v-if="error" class="edit-error">{{ error }}</div>
      </div>
      <template #footer>
        <button class="p-btn" @click="showDraftDialog = false">取消</button>
        <button class="p-btn primary" :disabled="saving" @click="createDraft">
          {{ saving ? '创建中…' : '创建草稿' }}
        </button>
      </template>
    </AppModal>
  </template>
</template>

<style scoped>
.hero { display: flex; gap: 18px; padding: 18px; align-items: center; flex-wrap: wrap; }
.hero-l { min-width: 230px; }
.hero-title { font-size: 17px; font-weight: 700; }
.hero-sub { font-size: 12.5px; color: var(--c-ink-2); margin-top: 5px; }
.hero-src { font-size: 11.5px; color: var(--c-ink-3); margin-top: 6px; }
.hero-r { margin-left: auto; display: flex; gap: 10px; }
.hero-actions { display: flex; gap: 8px; }
.hero-l .p-tag { display: inline-flex; margin-top: 8px; }
.kpi { background: #fafbfd; border: 1px solid var(--c-line); border-radius: var(--radius-sm); padding: 8px 14px; text-align: center; }
.kpi b { display: block; font-size: 17px; font-variant-numeric: tabular-nums; }
.kpi span { font-size: 11px; color: var(--c-ink-3); }

.ladder { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.step { border-radius: var(--radius-sm); padding: 12px; text-align: center; border: 1px solid var(--c-line); }
.step b { display: block; font-size: 18px; font-variant-numeric: tabular-nums; }
.step span { font-size: 11.5px; color: var(--c-ink-2); }
.step.iv { background: var(--c-ok-soft); border-color: #cfe0f6; }
.step.iv b { color: var(--c-ok); }
.step.iii { background: var(--c-warn-soft); border-color: #f0e3b8; }
.step.iii b { color: #96790f; }
.step.ii { background: var(--c-mid-soft); border-color: #f4d9c4; }
.step.ii b { color: #b5591e; }
.step.i { background: var(--c-bad-soft); border-color: #f3d2d0; }
.step.i b { color: var(--c-bad); }

.veto { margin-top: 16px; background: #fdf7f7; border: 1px solid #f3d2d0; border-radius: var(--radius-sm); padding: 12px 14px; }
.veto-hd { font-size: 12.5px; font-weight: 600; color: var(--c-bad); margin-bottom: 8px; }
.veto-row { display: flex; align-items: center; gap: 9px; font-size: 12.5px; padding: 4px 0; }
.veto-row .muted { margin-left: auto; color: var(--c-ink-3); font-size: 11.5px; }

.dim-block { border-top: 1px solid var(--c-line); }
.dim-block:first-of-type { border-top: 0; }
.dim-hd { display: flex; align-items: center; gap: 9px; padding: 12px 16px; cursor: pointer; user-select: none; }
.dim-hd:hover { background: #fafcfe; }
.caret { color: var(--c-ink-3); width: 10px; }
.dim-name { font-weight: 600; font-size: 13px; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.spacer { flex: 1; }

.item-name { font-size: 12.5px; line-height: 1.5; }
.basis { font-size: 11.5px; line-height: 1.5; }
.lv-line { display: flex; gap: 7px; align-items: flex-start; font-size: 12px; line-height: 1.55; }
.lv-line + .lv-line { margin-top: 2px; }
.lv-no { flex: 0 0 16px; height: 16px; border-radius: 4px; text-align: center; line-height: 16px; font-size: 10.5px; font-weight: 700; color: #fff; }
.lv-no.s4 { background: var(--c-ok); }
.lv-no.s3 { background: var(--c-warn); }
.lv-no.s2 { background: var(--c-mid); }
.lv-no.s1 { background: var(--c-bad); }
.lv-text { color: var(--c-ink-2); }

.editor { margin-bottom: 14px; }
.editor-grid, .dimension-fields, .item-fields, .item-meta {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
}
.editor .f { min-width: 0; }
.editor .f > span, .draft-form .f > span {
  display: block; margin-bottom: 5px; font-size: 11.5px; color: var(--c-ink-2);
}
.editor-section-hd {
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
  margin: 20px 0 10px; padding-bottom: 9px; border-bottom: 1px solid var(--c-line);
}
.editor-section-hd strong { margin-right: 9px; font-size: 13px; }
.editor-section-hd .muted { font-size: 11.5px; }
.edit-dimension { margin-bottom: 12px; padding: 13px; border: 1px solid var(--c-line); border-radius: 9px; background: #fcfdff; }
.dimension-fields { grid-template-columns: 1fr 2fr 1fr auto; align-items: end; }
.item-fields { grid-template-columns: repeat(3, minmax(110px, 1fr)) auto; align-items: end; }
.edit-item { margin: 12px 0; padding: 12px; border: 1px solid var(--c-line); border-radius: 8px; background: #fff; }
.level-editor { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 12px 0; }
.level-edit-row { display: flex; align-items: center; gap: 6px; min-width: 0; }
.level-edit-row > .p-input { min-width: 0; }
.bound-field { display: flex; align-items: center; gap: 3px; min-width: 0; color: var(--c-ink-3); font-size: 11px; }
.bound-field .p-input { width: 70px; min-width: 0; padding: 5px; }
.item-meta { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.multi-source { min-height: 58px; }
.veto-edit-row { display: grid; grid-template-columns: 120px minmax(180px, 1fr) minmax(200px, 2fr) auto; gap: 8px; margin: 8px 0; }
.editor-footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 20px; }
.edit-error { margin-top: 10px; padding: 9px 12px; border: 1px solid #f3d2d0; border-radius: 8px; background: #fdeaea; color: #b23b38; font-size: 12.5px; }
.draft-form { display: grid; gap: 14px; }
.draft-form p { margin: 0; color: var(--c-ink-2); font-size: 12.5px; line-height: 1.6; }
.draft-form .f > span i { color: var(--c-bad); font-style: normal; }
.p-btn.danger { color: var(--c-bad); }

@media (max-width: 900px) {
  .hero-r { margin-left: 0; }
  .editor-grid, .dimension-fields, .item-fields, .item-meta { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .level-editor { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
