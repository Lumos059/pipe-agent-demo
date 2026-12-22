<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, CATEGORIES, canWrite } from '../api/client'
import StatCard from '../components/StatCard.vue'
import AppModal from '../components/AppModal.vue'

const rows = ref([])
const loading = ref(true)
const filters = reactive({
  keyword: '', category: '', status: '', levelCode: '', veto: '', owner: '', startDate: '', endDate: ''
})
const showCreate = ref(false)
const saving = ref(false)
const error = ref('')
const createParent = ref(null)

const group = computed(() => rows.value.find((r) => r.levelNo === 1) || null)
const form = reactive({
  name: '', category: 'MUNICIPAL_WATER', yearNo: new Date().getFullYear(),
  coverage: '', district: '', startDate: '', endDate: '', orgName: '', source: ''
})

const owners = computed(() => [...new Set(rows.value.map((r) => r.ownerName).filter(Boolean))].sort())
const filtered = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return rows.value.filter((r) => {
    if (keyword && !`${r.code} ${r.name}`.toLowerCase().includes(keyword)) return false
    if (filters.category && r.category !== filters.category) return false
    if (filters.status && r.status !== filters.status) return false
    if (filters.levelCode && r.levelCode !== filters.levelCode) return false
    if (filters.veto === 'yes' && !r.veto) return false
    if (filters.veto === 'no' && r.veto) return false
    if (filters.owner && r.ownerName !== filters.owner) return false
    if (filters.startDate && (!r.startDate || r.startDate < filters.startDate)) return false
    if (filters.endDate && (!r.endDate || r.endDate > filters.endDate)) return false
    return true
  })
})

async function load() {
  loading.value = true
  try {
    rows.value = await api.projects()
  } finally {
    loading.value = false
  }
}

function openCreate(parent = group.value) {
  createParent.value = parent
  form.name = ''
  form.category = 'MUNICIPAL_WATER'
  form.yearNo = new Date().getFullYear()
  form.coverage = ''
  form.district = ''
  form.startDate = ''
  form.endDate = ''
  form.orgName = ''
  form.source = ''
  error.value = ''
  showCreate.value = true
}

async function submitCreate() {
  if (!form.name.trim()) {
    error.value = '请填写项目名称'
    return
  }
  saving.value = true
  error.value = ''
  try {
    await api.createProject({
      parentId: createParent.value ? createParent.value.id : null,
      name: form.name.trim(),
      category: form.category,
      yearNo: form.yearNo,
      coverage: form.coverage.trim() || null,
      district: form.district.trim() || null,
      startDate: form.startDate || null,
      endDate: form.endDate || null,
      orgName: form.orgName.trim() || null,
      source: form.source.trim() || null
    })
    showCreate.value = false
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else>
    <div class="p-grid c4" style="margin-bottom: 14px">
      <StatCard label="项目节点" :value="filtered.length" unit="个" hint="当前筛选结果" />
      <StatCard label="管段总数" :value="filtered.reduce((s, r) => s + (r.segmentCount || 0), 0)" unit="根" />
      <StatCard label="已评管段" :value="filtered.reduce((s, r) => s + (r.submittedCount || 0), 0)" unit="根" />
      <StatCard label="层级最深" :value="Math.max(...filtered.map(r => r.levelNo || 1), 1)" unit="级" />
    </div>

    <section class="p-card">
      <div class="project-head">
        <div>
          <h2>项目列表</h2>
          <p>维护项目层级、负责人和评估进度</p>
        </div>
        <span class="spacer" />
        <button v-if="canWrite()" class="p-btn primary create-project" @click="openCreate">
          <span class="create-icon" aria-hidden="true">＋</span>
          <span>新建子项目</span>
        </button>
      </div>
      <div class="filter-toolbar">
        <input v-model="filters.keyword" class="p-input keyword-filter" placeholder="搜索项目名称或编号" />
        <input v-model="filters.startDate" type="date" class="p-input date-filter" title="计划开始日期不早于" />
        <input v-model="filters.endDate" type="date" class="p-input date-filter" title="计划结束日期不晚于" />
        <select v-model="filters.category" class="p-select">
          <option value="">全部类别</option>
          <option v-for="c in CATEGORIES" :key="c.code" :value="c.code">{{ c.name }}</option>
        </select>
        <select v-model="filters.status" class="p-select">
          <option value="">全部状态</option><option value="ACTIVE">进行中</option><option value="INACTIVE">已停用</option>
        </select>
        <select v-model="filters.levelCode" class="p-select">
          <option value="">全部等级</option><option value="IV">Ⅳ级</option><option value="III">Ⅲ级</option>
          <option value="II">Ⅱ级</option><option value="I">Ⅰ级</option>
        </select>
        <select v-model="filters.veto" class="p-select">
          <option value="">全部否决状态</option><option value="yes">有否决</option><option value="no">无否决</option>
        </select>
        <select v-model="filters.owner" class="p-select">
          <option value="">全部负责人</option><option v-for="o in owners" :key="o" :value="o">{{ o }}</option>
        </select>
      </div>

      <table class="p-table">
        <thead>
          <tr>
            <th style="width: 150px">项目编号</th>
            <th>项目名称</th>
            <th style="width: 110px">管道类别</th>
            <th style="width: 80px">层级</th>
            <th style="width: 90px">管段 / 已评</th>
            <th style="width: 130px">评估结论</th>
            <th style="width: 120px">负责人</th>
            <th style="width: 100px">状态</th>
            <th style="width: 190px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id">
            <td class="code">{{ r.code }}</td>
            <td>
              <span :style="{ paddingLeft: ((r.levelNo || 1) - 1) * 14 + 'px' }">{{ r.name }}</span>
              <span v-if="r.levelNo === 1" class="p-tag mute" style="margin-left: 6px">项目群</span>
            </td>
            <td>{{ CATEGORIES.find(c => c.code === r.category)?.name || '—' }}</td>
            <td class="muted">L{{ r.levelNo }}</td>
            <td class="num">{{ r.segmentCount }} / {{ r.submittedCount }}</td>
            <td>
              <span v-if="r.levelCode">{{ ({ IV: 'Ⅳ级', III: 'Ⅲ级', II: 'Ⅱ级', I: 'Ⅰ级' })[r.levelCode] }} · {{ r.latestScore }}</span>
              <span v-else class="muted">未评估</span>
              <span v-if="r.veto" class="p-tag I" style="margin-left: 4px">否决</span>
            </td>
            <td>{{ r.ownerName || '—' }}</td>
            <td><span class="p-tag" :class="r.status === 'ACTIVE' ? 'due' : 'mute'">{{ r.status === 'ACTIVE' ? '进行中' : '已停用' }}</span></td>
            <td class="actions">
              <router-link :to="`/projects/${r.id}`" class="p-btn sm">进入工作台</router-link>
              <button v-if="canWrite()" class="p-btn sm ghost child-action" title="在此项目下新建下级"
                      @click="openCreate(r)">
                <span aria-hidden="true">＋</span>新建下级
              </button>
            </td>
          </tr>
          <tr v-if="!filtered.length"><td colspan="9" class="p-empty">没有匹配的项目。</td></tr>
        </tbody>
      </table>
    </section>

    <AppModal v-model="showCreate" title="新建子项目">
      <div class="form">
        <label class="f">
          <span>上级项目</span>
          <input class="p-input" :value="createParent?.name || '（根项目）'" disabled />
        </label>
        <label class="f">
          <span>项目名称 <i>*</i></span>
          <input v-model="form.name" class="p-input" placeholder="例如：城北片区再生水管网" />
        </label>
        <label class="f">
          <span>管道类别</span>
          <select v-model="form.category" class="p-select">
            <option v-for="c in CATEGORIES" :key="c.code" :value="c.code">{{ c.name }}</option>
          </select>
        </label>
        <label class="f">
          <span>年度</span>
          <input v-model.number="form.yearNo" type="number" class="p-input" />
        </label>
        <label class="f">
          <span>覆盖范围</span>
          <input v-model.trim="form.coverage" class="p-input" placeholder="例如：城北片区主干管网" />
        </label>
        <label class="f">
          <span>所属行政区</span>
          <input v-model.trim="form.district" class="p-input" placeholder="例如：XX市 XX区" />
        </label>
        <div class="row2">
          <label class="f"><span>计划开始</span><input v-model="form.startDate" type="date" class="p-input" /></label>
          <label class="f"><span>计划结束</span><input v-model="form.endDate" type="date" class="p-input" /></label>
        </div>
        <label class="f"><span>参与单位</span><input v-model.trim="form.orgName" class="p-input" /></label>
        <label class="f"><span>项目来源</span><input v-model.trim="form.source" class="p-input" placeholder="例如：年度计划 / 专项排查" /></label>
        <div class="tip">层级自动为 L{{ (createParent?.levelNo || 0) + 1 }}；上级与层级由项目树确定，不需要手选。</div>
        <div v-if="error" class="err">{{ error }}</div>
      </div>
      <template #footer>
        <button class="p-btn" @click="showCreate = false">取消</button>
        <button class="p-btn primary" :disabled="saving" @click="submitCreate">
          {{ saving ? '创建中…' : '创建' }}
        </button>
      </template>
    </AppModal>
  </template>
</template>

<style scoped>
.spacer { flex: 1; }
.project-head {
  display: flex; align-items: center; gap: 16px;
  min-height: 72px; padding: 13px 18px; border-bottom: 1px solid var(--c-line);
}
.project-head h2 { margin: 0; font-size: 15px; font-weight: 650; }
.project-head p { margin: 4px 0 0; color: var(--c-ink-3); font-size: 11.5px; }
.create-project { height: 36px; padding: 0 15px; border-radius: 8px; gap: 8px; box-shadow: 0 2px 5px rgba(47,111,179,.16); }
.create-icon {
  display: grid; width: 19px; height: 19px; place-items: center;
  border: 1px solid rgba(255,255,255,.55); border-radius: 6px;
  font-size: 16px; line-height: 1;
}
.filter-toolbar {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 9px; padding: 12px 16px; border-bottom: 1px solid var(--c-line); background: #fcfdff;
}
.filter-toolbar > * { width: 100%; min-width: 0; }
.keyword-filter { grid-column: span 2; }
.code { font-weight: 600; font-variant-numeric: tabular-nums; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.date-filter { min-width: 0; }
.actions { display: flex; align-items: center; gap: 5px; white-space: nowrap; }
.child-action { gap: 3px; padding: 0 7px; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.form { display: grid; gap: 14px; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.f { display: block; }
.f > span { display: block; font-size: 12.5px; color: var(--c-ink-2); margin-bottom: 6px; }
.f > span i { color: var(--c-bad); font-style: normal; }
.f .p-input, .f .p-select { width: 100%; }
.tip { font-size: 11.5px; color: var(--c-ink-3); line-height: 1.7; }
.err {
  background: #fdeaea; color: #b23b38; border: 1px solid #f3d2d0;
  border-radius: 8px; padding: 8px 11px; font-size: 12.5px;
}
@media (max-width: 1050px) {
  .filter-toolbar { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 700px) {
  .filter-toolbar { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .keyword-filter { grid-column: span 2; }
  .project-head { min-height: 64px; padding: 11px 13px; }
}
@media (max-width: 430px) {
  .filter-toolbar { grid-template-columns: minmax(0, 1fr); }
  .keyword-filter { grid-column: auto; }
}
</style>
