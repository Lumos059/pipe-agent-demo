<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, CATEGORIES, canWrite } from '../api/client'
import LevelTag from '../components/LevelTag.vue'
import AppModal from '../components/AppModal.vue'

const projects = ref([])
const projectId = ref(null)
const batches = ref([])
const batchId = ref(null)
const rows = ref([])
const loading = ref(false)
const filters = ref({ category: '', status: '', keyword: '', owner: '', levels: [] })
const owners = computed(() => {
  const found = new Map()
  rows.value.forEach((row) => {
    if (row.ownerUserId && row.ownerName) found.set(row.ownerUserId, row.ownerName)
  })
  return [...found.entries()].map(([id, name]) => ({ id, name }))
})

const filtered = computed(() => {
  const k = filters.value.keyword.trim().toLowerCase()
  return rows.value.filter((r) => {
    if (filters.value.category && r.category !== filters.value.category) return false
    if (filters.value.status === 'PENDING' && r.status === 'SUBMITTED') return false
    if (filters.value.status === 'SUBMITTED' && r.status !== 'SUBMITTED') return false
    if (filters.value.owner && String(r.ownerUserId) !== filters.value.owner) return false
    if (filters.value.levels.length && !filters.value.levels.includes(r.levelCode)) return false
    if (k && !(`${r.code} ${r.name}`.toLowerCase().includes(k))) return false
    return true
  })
})

const stats = computed(() => {
  const done = rows.value.filter((r) => r.status === 'SUBMITTED').length
  return { total: rows.value.length, done, pending: rows.value.length - done }
})

async function loadProjects() {
  const all = await api.projects()
  projects.value = all.filter((p) => (p.segmentCount || 0) > 0)
  if (!projectId.value && projects.value.length) projectId.value = projects.value[0].id
}

async function loadBatches() {
  if (!projectId.value) return
  batches.value = await api.batches(projectId.value)
  batchId.value = batches.value.length ? batches.value[0].id : null
}

async function load() {
  if (!batchId.value) {
    rows.value = []
    return
  }
  loading.value = true
  try {
    rows.value = await api.segments({ batchId: batchId.value })
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await loadProjects()
  await loadBatches()
  await load()
})

watch(projectId, async () => {
  await loadBatches()
  await load()
})
watch(batchId, load)

function progressOf(r) {
  if (!r.itemCount) return 0
  return Math.round((r.filledCount / r.itemCount) * 100)
}

// ---- 新建管段 / 批量导入 ----
const showSeg = ref(false)
const showImport = ref(false)
const saving = ref(false)
const segmentEditing = ref(null)
const dialogError = ref('')
const importResult = ref(null)
const availableOwners = ref([])
const segForm = reactive({ name: '', category: 'MUNICIPAL_WATER', ownerUserId: null })
const segmentAttributes = reactive({})
const csvText = ref('')
const importFile = ref(null)

const projectCategory = computed(() => {
  const p = projects.value.find((x) => x.id === projectId.value)
  return p?.category || 'MUNICIPAL_WATER'
})

async function openSegment(record = null) {
  segmentEditing.value = record
  dialogError.value = ''
  Object.keys(segmentAttributes).forEach((key) => delete segmentAttributes[key])
  segForm.name = record?.name || ''
  segForm.category = record?.category || projectCategory.value
  segForm.ownerUserId = record?.ownerUserId || null
  if (record?.attributes) Object.assign(segmentAttributes, record.attributes)
  try {
    availableOwners.value = (await api.projectMembers(projectId.value)).filter((member) => member.status === 'ACTIVE')
  } catch (e) {
    availableOwners.value = []
    dialogError.value = e.message
  }
  showSeg.value = true
}

const profileFields = computed(() => {
  const text = (key, label = key) => ({ key, label, type: 'text' })
  const select = (key, label, options) => ({ key, label, type: 'select', options })
  const status = select('运行状态', '运行状态', ['正常', '关注', '停用'])
  const fields = {
    MUNICIPAL_WATER: [text('管材'), text('管径'), text('管龄'), text('长度'), text('所在片区'), select('供水方式', '供水方式', ['重力', '加压', '混合']), status],
    BUILDING_WATER: [
      text('小区'), text('楼栋'), text('单元'),
      select('设施类型', '设施类型', ['水池', '水箱', '泵房', '无负压']),
      text('建成年代'), text('管材'), text('管径'),
      select('二次供水方式', '二次供水方式', ['水池', '水箱', '变频', '无负压']),
      status, select('卫生许可', '卫生许可', ['有', '无', '待核'])
    ],
    FIRE: [
      select('管材', '管材', ['镀锌钢管', '无缝钢管', '球墨铸铁管', '其他']),
      text('管龄'), text('PN'), text('系统工作压力'), text('最不利点'),
      select('阀门状态', '阀门状态', ['正常', '异常', '未检查']),
      text('稳压设施'), status
    ],
    SEWAGE: [
      select('管材', '管材', ['混凝土管', 'HDPE', 'PVC', '球墨铸铁管', '其他']),
      text('管龄'), text('管径'), text('长度'), text('所在片区'), text('坡度'),
      text('检查井信息'), select('雨污混接标记', '雨污混接标记', ['是', '否', '待核']),
      text('缺陷代码'), status
    ],
    GAS: [
      select('管材', '管材', ['钢管', 'PE 管', '球墨铸铁管', '其他']),
      text('管龄'), text('管径'), text('长度'), text('所在片区'),
      select('压力等级', '压力等级', ['高压', '次高压', '中压', '低压']),
      text('防腐层参数'), text('阴保电位'), text('投运日期'), status
    ]
  }
  return fields[segForm.category] || []
})

async function submitSegment() {
  if (!segForm.name.trim()) {
    dialogError.value = '请填写管段名称'
    return
  }
  saving.value = true
  dialogError.value = ''
  try {
    const body = {
      projectId: projectId.value,
      ...segForm,
      attributes: { ...segmentAttributes }
    }
    if (segmentEditing.value) await api.updateSegment(segmentEditing.value.id, body)
    else await api.createSegment(body)
    showSeg.value = false
    await load()
  } catch (e) {
    dialogError.value = e.message
  } finally {
    saving.value = false
  }
}

function openImport() {
  dialogError.value = ''
  importResult.value = null
  csvText.value = ''
  showImport.value = true
}

function downloadImportTemplate() {
  const content = '\uFEFF名称,类别,材质\n幸福街 DN200 段,供水,钢管\n朝阳路 DN400 段,市政供水,混凝土管\n'
  const url = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = '管段批量导入模板.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function chooseImportFile() {
  importFile.value?.click()
}

async function readImportFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  if (!/\.(csv|tsv|txt)$/i.test(file.name)) {
    dialogError.value = '暂不支持直接上传 .xlsx 文件，请从 Excel 另存为 CSV UTF-8，或复制单元格后粘贴。'
    return
  }
  try {
    csvText.value = await file.text()
    dialogError.value = csvText.value.trim() ? '' : '文件内容为空'
    importResult.value = null
  } catch (e) {
    dialogError.value = `读取文件失败：${e.message}`
  }
}

async function submitImport() {
  if (!csvText.value.trim()) {
    dialogError.value = '请上传文件或粘贴要导入的内容'
    return
  }
  saving.value = true
  dialogError.value = ''
  try {
    importResult.value = await api.importSegments(projectId.value, csvText.value)
    await load()
  } catch (e) {
    dialogError.value = e.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="toolbar p-card">
    <div class="p-card-bd bar">
      <select v-model="projectId" class="p-select" style="max-width: 220px">
        <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <select v-model="batchId" class="p-select">
        <option v-for="b in batches" :key="b.id" :value="b.id">{{ b.batchNo }}</option>
      </select>

      <select v-model="filters.category" class="p-select">
        <option value="">全部类别</option>
        <option v-for="c in CATEGORIES" :key="c.code" :value="c.code">{{ c.name }}</option>
      </select>

      <select v-model="filters.status" class="p-select">
        <option value="">全部状态</option>
        <option value="PENDING">待录入</option>
        <option value="SUBMITTED">已出分</option>
      </select>

      <select v-model="filters.owner" class="p-select">
        <option value="">全部负责人</option>
        <option v-for="owner in owners" :key="owner.id" :value="String(owner.id)">{{ owner.name }}</option>
      </select>
      <select v-model="filters.levels" class="p-select" multiple title="按判定等级筛选">
        <option value="IV">Ⅳ级</option><option value="III">Ⅲ级</option>
        <option value="II">Ⅱ级</option><option value="I">Ⅰ级</option>
      </select>

      <input v-model="filters.keyword" class="p-input" placeholder="管段编号 / 名称" style="width: 180px" />

      <span class="spacer" />
      <span class="muted">共 {{ stats.total }} 根 · 已评 {{ stats.done }} · 待录 {{ stats.pending }}</span>
      <template v-if="canWrite()">
        <button class="p-btn" @click="openImport">批量导入</button>
        <button class="p-btn" @click="openSegment">＋ 新建管段</button>
      </template>
      <router-link to="/chat" class="p-btn primary">智能体引导录入</router-link>
    </div>
  </div>

  <section class="p-card" style="margin-top: 14px">
    <div class="p-card-hd">
      <h2>管段台账</h2>
      <span class="spacer" />
      <span class="hint">五类台账同一套列，跨类别可比</span>
    </div>

    <table class="p-table">
      <thead>
        <tr>
          <th style="width: 110px">管段编号</th>
          <th>管段名称</th>
          <th style="width: 110px">类别</th>
          <th style="width: 100px">负责人</th>
          <th style="width: 150px">所属子项目</th>
          <th style="width: 140px">录入进度</th>
          <th style="width: 80px">得分</th>
          <th style="width: 130px">判定</th>
          <th style="width: 230px">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading"><td colspan="9" class="p-empty">加载中…</td></tr>
        <tr v-else-if="!filtered.length"><td colspan="9" class="p-empty">没有符合条件的管段。</td></tr>
        <tr v-for="r in filtered" :key="r.id">
          <td class="code">{{ r.code }}</td>
          <td>{{ r.name }}</td>
          <td><span class="p-tag mute">{{ r.categoryName }}</span></td>
          <td>{{ r.ownerName || '—' }}</td>
          <td class="muted">{{ r.nodeName }}</td>
          <td>
            <div class="inline">
              <div class="p-progress" style="flex: 1"><i :style="{ width: progressOf(r) + '%' }" /></div>
              <span class="num">{{ r.filledCount }}/{{ r.itemCount }}</span>
            </div>
          </td>
          <td class="num">{{ r.score ?? '—' }}</td>
          <td>
            <LevelTag :code="r.levelCode || ''" />
            <span v-if="r.veto" class="p-tag I" style="margin-left: 4px">否决</span>
          </td>
          <td>
            <div class="segment-actions">
              <router-link :to="`/segments/${r.id}/fill`" class="p-btn sm">
                {{ r.status === 'SUBMITTED' ? '重新录入' : '录入' }}
              </router-link>
              <router-link v-if="r.status === 'SUBMITTED'" :to="`/segments/${r.id}/result?batchId=${batchId}`" class="p-btn sm ghost">结果</router-link>
              <router-link :to="`/segments/${r.id}/history`" class="p-btn sm ghost">批次记录</router-link>
              <router-link :to="`/segments/${r.id}/compare`" class="p-btn sm ghost">历史比对</router-link>
              <button v-if="canWrite()" class="p-btn sm ghost" @click="openSegment(r)">档案</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </section>

  <!-- 新建管段 -->
  <AppModal v-model="showSeg" :title="segmentEditing ? '编辑管段档案' : '新建管段'">
    <div class="form">
      <label class="f">
        <span>管段名称 <i>*</i></span>
        <input v-model="segForm.name" class="p-input" placeholder="例如：复兴路 DN300 段" />
      </label>
      <label class="f">
        <span>管道类别</span>
        <select v-model="segForm.category" class="p-select">
          <option v-for="c in CATEGORIES" :key="c.code" :value="c.code">{{ c.name }}</option>
        </select>
      </label>
      <label class="f">
        <span>负责人</span>
        <select v-model.number="segForm.ownerUserId" class="p-select">
          <option :value="null">当前登录人</option>
          <option v-for="owner in availableOwners" :key="owner.userId" :value="owner.userId">
            {{ owner.name }} · {{ owner.phone }}
          </option>
        </select>
      </label>
      <label v-for="field in profileFields" :key="field.key" class="f">
        <span>{{ field.label }}</span>
        <select v-if="field.type === 'select'" v-model="segmentAttributes[field.key]" class="p-select">
          <option value="">请选择</option><option v-for="option in field.options" :key="option" :value="option">{{ option }}</option>
        </select>
        <input v-else v-model.trim="segmentAttributes[field.key]" class="p-input" />
      </label>
      <div class="tip">新建时可选择项目启用人员；未选择时负责人自动记录为当前登录人。GIS 编号与起终点由后续 GIS 接口提供，不在此手工重复录入。</div>
      <div class="tip">管段编号自动生成（按类别顺延，如 MW-S009），不用手填。</div>
      <div v-if="dialogError" class="err">{{ dialogError }}</div>
    </div>
    <template #footer>
      <button class="p-btn" @click="showSeg = false">取消</button>
      <button class="p-btn primary" :disabled="saving" @click="submitSegment">
        {{ saving ? '保存中…' : segmentEditing ? '保存档案' : '创建' }}
      </button>
    </template>
  </AppModal>

  <!-- 批量导入 -->
  <AppModal v-model="showImport" title="批量导入管段" width="560px">
    <div class="form">
      <div class="tip">
        模板列顺序：名称、类别、材质（材质可省略），第一行表头可保留。支持上传 CSV/TSV/TXT，也可以从 Excel 复制单元格区域直接粘贴；暂不支持直接上传 .xlsx。
        <br />类别可写中文：供水 / 建筑 / 燃气 / 排水 / 消防，也支持类别代码。
      </div>
      <div class="import-actions">
        <button class="p-btn" type="button" @click="downloadImportTemplate">下载 CSV 模板</button>
        <button class="p-btn" type="button" @click="chooseImportFile">选择 CSV/TSV 文件</button>
        <input ref="importFile" type="file" accept=".csv,.tsv,.txt" hidden @change="readImportFile" />
      </div>
      <textarea v-model="csvText" class="p-input area" rows="8"
                placeholder="名称,类别,材质&#10;幸福街 DN200 段,供水,钢管&#10;朝阳路 DN400 段,市政供水,混凝土管"></textarea>
      <div v-if="importResult" class="import-ok">
        成功导入 {{ importResult.created.length }} 根：{{ importResult.created.join('、') || '—' }}
        <div v-if="importResult.failed.length" class="import-fail">
          跳过 {{ importResult.failed.length }} 行：{{ importResult.failed.join('；') }}
        </div>
      </div>
      <div v-if="dialogError" class="err">{{ dialogError }}</div>
    </div>
    <template #footer>
      <button class="p-btn" @click="showImport = false">关闭</button>
      <button class="p-btn primary" :disabled="saving" @click="submitImport">
        {{ saving ? '导入中…' : '开始导入' }}
      </button>
    </template>
  </AppModal>
</template>

<style scoped>
.bar { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.spacer { flex: 1; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.code { font-weight: 600; font-variant-numeric: tabular-nums; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.inline { display: flex; align-items: center; gap: 8px; }
.segment-actions { display: flex; gap: 4px; flex-wrap: wrap; }

.form { display: grid; gap: 14px; }
.f { display: block; }
.f > span { display: block; font-size: 12.5px; color: var(--c-ink-2); margin-bottom: 6px; }
.f > span i { color: var(--c-bad); font-style: normal; }
.f .p-input, .f .p-select { width: 100%; }
.tip { font-size: 11.5px; color: var(--c-ink-3); line-height: 1.8; }
.tip code { background: #f2f5f9; padding: 1px 5px; border-radius: 4px; font-size: 11px; }
.import-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.area { width: 100%; height: auto; padding: 10px 12px; resize: vertical; line-height: 1.7; font-family: inherit; }
.import-ok {
  background: #eef7f1; border: 1px solid #cfe8da; color: #1d7a4d;
  border-radius: 8px; padding: 9px 12px; font-size: 12.5px; line-height: 1.7;
}
.import-fail { color: #a35c17; margin-top: 4px; }
.err {
  background: #fdeaea; color: #b23b38; border: 1px solid #f3d2d0;
  border-radius: 8px; padding: 8px 11px; font-size: 12.5px;
}
</style>
