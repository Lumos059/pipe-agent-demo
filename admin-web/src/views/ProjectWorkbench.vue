<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, CATEGORIES, reports } from '../api/client'
import { useBatch } from '../composables/useBatch'
import { useProject } from '../composables/useProject'
import StatCard from '../components/StatCard.vue'
import LevelTag from '../components/LevelTag.vue'
import AppModal from '../components/AppModal.vue'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.id)
const { bootstrap } = useBatch()
const { setCurrentProject } = useProject()

const wb = ref(null)
const loading = ref(true)
const batchId = ref(null)
const tab = ref('segments')
const members = ref([])
const memberDialog = ref(false)
const memberEditing = ref(null)
const memberSaving = ref(false)
const memberLookingUp = ref(false)
const memberError = ref('')
const memberLookup = ref(null)
const showProjectEdit = ref(false)
const projectSaving = ref(false)
const projectError = ref('')
const projectOwners = ref([])
const projectForm = reactive({
  code: '', name: '', category: '', ownerUserId: null, yearNo: null,
  coverage: '', district: '', startDate: '', endDate: '', orgName: '', source: '', status: 'ACTIVE'
})
const memberForm = reactive({
  userId: null, name: '', phone: '', password: '', employeeNo: '', orgName: '', role: 'INPUT', scope: 'SELF'
})
const canManageProject = computed(() => ['ADMIN', 'LEADER'].includes(wb.value?.projectRole))
const canInputProject = computed(() => ['ADMIN', 'LEADER', 'INPUT'].includes(wb.value?.projectRole))

// ---- 新建批次 ----
const showBatch = ref(false)
const saving = ref(false)
const batchError = ref('')
const versions = ref([])
const batchForm = reactive({ yearNo: 2026, roundNo: 1, startDate: '', endDate: '', stdVersionId: null })

async function openBatch() {
  batchError.value = ''
  const y = new Date().getFullYear()
  batchForm.yearNo = y
  batchForm.roundNo = 1
  batchForm.startDate = `${y}-01-01`
  batchForm.endDate = `${y}-12-31`
  batchForm.stdVersionId = null
  showBatch.value = true
  try {
    const cat = (wb.value?.project?.category) || 'MUNICIPAL_WATER'
    versions.value = await api.versions(cat)
    if (versions.value.length) batchForm.stdVersionId = versions.value[0].id
  } catch (e) {
    batchError.value = e.message
  }
}

async function submitBatch() {
  if (!batchForm.stdVersionId) {
    batchError.value = '请选择体检标准版本（批次会锁定它）'
    return
  }
  saving.value = true
  batchError.value = ''
  try {
    await api.createBatch(projectId, { ...batchForm })
    showBatch.value = false
    await load()
  } catch (e) {
    batchError.value = e.message
  } finally {
    saving.value = false
  }
}

async function showMembers() {
  tab.value = 'members'
  memberError.value = ''
  try {
    members.value = await api.projectMembers(projectId)
  } catch (e) {
    memberError.value = e.message
  }
}

async function openProjectEdit() {
  const project = wb.value.project
  Object.assign(projectForm, {
    code: project.code || '', name: project.name || '', category: project.category || '',
    ownerUserId: project.ownerUserId || null, yearNo: project.yearNo || null,
    coverage: project.coverage || '', district: project.district || '',
    startDate: project.startDate ? String(project.startDate).slice(0, 10) : '',
    endDate: project.endDate ? String(project.endDate).slice(0, 10) : '',
    orgName: project.orgName || '', source: project.source || '', status: project.status || 'ACTIVE'
  })
  projectError.value = ''
  showProjectEdit.value = true
  try {
    projectOwners.value = await api.projectMembers(projectId)
  } catch (e) {
    projectError.value = e.message
  }
}

async function saveProject() {
  projectSaving.value = true
  projectError.value = ''
  try {
    await api.updateProject(projectId, {
      ...projectForm,
      code: projectForm.code.trim(),
      name: projectForm.name.trim(),
      coverage: projectForm.coverage.trim() || null,
      district: projectForm.district.trim() || null,
      startDate: projectForm.startDate || null,
      endDate: projectForm.endDate || null,
      orgName: projectForm.orgName.trim() || null,
      source: projectForm.source.trim() || null
    })
    showProjectEdit.value = false
    await load()
  } catch (e) {
    projectError.value = e.message
  } finally {
    projectSaving.value = false
  }
}

function openMember(member = null) {
  memberEditing.value = member
  memberError.value = ''
  memberLookup.value = null
  Object.assign(memberForm, member
    ? {
        userId: member.userId, name: member.name, phone: member.phone, password: '', employeeNo: member.employeeNo || '',
        orgName: member.orgName || '', role: member.role, scope: member.scope || 'SELF'
      }
    : { userId: null, name: '', phone: '', password: '', employeeNo: '', orgName: '', role: 'INPUT', scope: 'SELF' })
  memberDialog.value = true
}

async function lookupMember() {
  const phone = memberForm.phone.trim()
  if (!phone) {
    memberError.value = '请先填写手机号'
    return
  }
  memberLookingUp.value = true
  memberError.value = ''
  memberLookup.value = null
  try {
    const result = await api.lookupProjectMember(projectId, phone)
    if (result.found) {
      memberLookup.value = result.user
      Object.assign(memberForm, {
        userId: result.user.userId, name: result.user.name,
        employeeNo: result.user.employeeNo || ''
      })
      if (result.user.status !== 'ACTIVE') memberError.value = '该账号已停用，不能添加到项目'
    } else {
      memberForm.userId = null
      memberLookup.value = false
    }
  } catch (e) {
    memberError.value = e.message
  } finally {
    memberLookingUp.value = false
  }
}

async function saveMember() {
  if (!memberEditing.value && memberLookup.value === null) {
    memberError.value = '请先查询手机号，确认关联已有账号或创建新账号'
    return
  }
  if (!memberEditing.value && memberLookup.value?.status && memberLookup.value.status !== 'ACTIVE') {
    memberError.value = '该账号已停用，不能添加到项目'
    return
  }
  if (!memberEditing.value && !memberForm.userId && memberForm.password.length < 8) {
    memberError.value = '新账号初始密码至少需要 8 位'
    return
  }
  memberSaving.value = true
  memberError.value = ''
  try {
    if (memberEditing.value) {
      await api.updateProjectMember(projectId, memberEditing.value.userId, {
        employeeNo: memberForm.employeeNo, orgName: memberForm.orgName,
        role: memberForm.role, scope: memberForm.scope
      })
    } else {
      await api.addProjectMember(projectId, { ...memberForm })
    }
    memberDialog.value = false
    members.value = await api.projectMembers(projectId)
  } catch (e) {
    memberError.value = e.message
  } finally {
    memberSaving.value = false
  }
}

async function removeMember(member) {
  if (!window.confirm(`确定将 ${member.name} 移出此项目吗？`)) return
  memberError.value = ''
  try {
    await api.removeProjectMember(projectId, member.userId)
    members.value = await api.projectMembers(projectId)
  } catch (e) {
    memberError.value = e.message
  }
}

async function load() {
  loading.value = true
  const pid = Number(route.params.id)
  try {
    wb.value = await reports.workbench(pid, batchId.value)
    batchId.value = wb.value.currentBatchId
    setCurrentProject({ id: pid, name: wb.value.project.name, batchId: batchId.value, category: wb.value.project.category })
  } finally {
    loading.value = false
  }
}

function switchBatch(e) {
  batchId.value = Number(e.target.value)
  load()
}

function goReport() {
  router.push(`/reports/project?projectId=${projectId}&batchId=${batchId.value}`)
}
function goCompare() {
  router.push(`/compare?projectId=${projectId}`)
}

const otherBatch = computed(() => (wb.value?.batches || []).find((b) => b.id !== batchId.value))

onMounted(async () => {
  await bootstrap()
  await load()
})

watch(() => route.params.id, async () => {
  batchId.value = null
  await load()
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>

  <template v-else-if="wb">
    <div class="p-card head">
      <div>
        <div class="code">{{ wb.project.code }} · L{{ wb.project.levelNo }}</div>
        <div class="title">{{ wb.project.name }}</div>
        <div class="sub">
          当前批次 {{ (wb.batches.find(b => b.id === batchId) || {}).batchNo }} ·
          标准 {{ (wb.batches.find(b => b.id === batchId) || {}).stdVersionNo || 'V1.1.0' }}
        </div>
        <div class="sub">
          {{ wb.project.district || '行政区未设置' }} · {{ wb.project.coverage || '覆盖范围未设置' }}
        </div>
      </div>
      <div class="head-right">
        <button v-if="canManageProject" class="p-btn" @click="openProjectEdit">编辑项目档案</button>
        <select class="p-select" :value="batchId" @change="switchBatch">
          <option v-for="b in wb.batches" :key="b.id" :value="b.id">
            {{ b.batchNo }} · {{ b.done }}/{{ b.total }} 已评
          </option>
        </select>
        <router-link
          class="p-btn agent-link"
          :to="{ path: '/chat', query: { projectId, batchId, projectName: wb.project.name } }"
        >✦ 智能体协助</router-link>
        <button class="p-btn" @click="goCompare">批次比对</button>
        <button v-if="canManageProject" class="p-btn" @click="openBatch">＋ 新建批次</button>
        <button class="p-btn primary" @click="goReport">项目评估报告</button>
      </div>
    </div>

    <div class="p-grid c4" style="margin-top: 14px">
      <StatCard label="管段总数" :value="wb.kpi.segments" unit="根" hint="本批次纳入体检" />
      <StatCard label="已出分" :value="wb.kpi.submitted" unit="根" :hint="`完成度 ${wb.kpi.progress}%`" tone="ok" />
      <StatCard label="一票否决" :value="wb.kpi.vetoCount" unit="根" hint="强制更换" tone="bad" />
      <StatCard label="平均得分" :value="wb.kpi.avgScore ?? '—'" unit="分" hint="已录管段等权平均" />
    </div>

    <div class="tabs">
      <button class="tab" :class="{ on: tab === 'segments' }" @click="tab = 'segments'">管段（按类别）</button>
      <button class="tab" :class="{ on: tab === 'levels' }" @click="tab = 'levels'">层级</button>
      <button class="tab" :class="{ on: tab === 'batches' }" @click="tab = 'batches'">批次</button>
      <button v-if="canManageProject" class="tab" :class="{ on: tab === 'members' }" @click="showMembers">项目成员</button>
    </div>

    <!-- 管段 -->
    <section v-if="tab === 'segments'" class="p-card">
      <div v-for="g in wb.groups" :key="g.category" class="group">
        <div class="group-hd">
          <span class="group-name">{{ g.categoryName }}</span>
          <span class="p-tag mute">{{ g.total }} 根</span>
          <span class="muted">已评 {{ g.done }}</span>
          <span class="spacer" />
          <span class="muted">均分 {{ g.avgScore ?? '—' }}</span>
        </div>
        <table class="p-table">
          <thead>
            <tr>
              <th style="width: 110px">管段编号</th><th>名称</th>
              <th style="width: 130px">进度</th><th style="width: 70px">得分</th>
              <th style="width: 130px">判定</th><th style="width: 210px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="s in g.segments" :key="s.id">
              <td class="code">{{ s.code }}</td>
              <td>{{ s.name }}</td>
              <td>
                <div class="inline">
                  <div class="p-progress" style="flex: 1">
                    <i :style="{ width: (s.itemCount ? Math.round(s.filledCount * 100 / s.itemCount) : 0) + '%' }" />
                  </div>
                  <span class="num">{{ s.filledCount }}/{{ s.itemCount }}</span>
                </div>
              </td>
              <td class="num">{{ s.score ?? '—' }}</td>
              <td>
                <LevelTag :code="s.levelCode || ''" />
                <span v-if="s.veto" class="p-tag I" style="margin-left: 4px">否决</span>
              </td>
              <td>
                <router-link v-if="canInputProject" :to="`/segments/${s.id}/fill`" class="p-btn sm">
                  {{ s.status === 'SUBMITTED' ? '重录' : '录入' }}
                </router-link>
                <router-link v-if="s.status === 'SUBMITTED'" :to="`/segments/${s.id}/result?batchId=${batchId}`" class="p-btn sm ghost">结果</router-link>
                <router-link :to="`/segments/${s.id}/history`" class="p-btn sm ghost">记录</router-link>
                <router-link :to="`/segments/${s.id}/compare`" class="p-btn sm ghost">比对</router-link>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 层级 -->
    <section v-else-if="tab === 'levels'" class="p-card">
      <table class="p-table">
        <thead><tr><th>层级</th><th style="width: 90px">层级号</th><th style="width: 110px">管段数</th></tr></thead>
        <tbody>
          <tr v-for="c in wb.children" :key="c.id">
            <td>{{ c.name }}</td><td class="muted">L{{ c.levelNo }}</td><td class="num">{{ c.segmentCount }}</td>
          </tr>
          <tr v-if="!wb.children.length"><td colspan="3" class="p-empty">当前项目下没有子项目。</td></tr>
        </tbody>
      </table>
    </section>

    <!-- 批次 -->
    <section v-else-if="tab === 'batches'" class="p-card">
      <table class="p-table">
        <thead><tr><th>批次</th><th style="width: 90px">年度</th><th style="width: 110px">状态</th><th style="width: 120px">进度</th><th style="width: 110px">标准</th></tr></thead>
        <tbody>
          <tr v-for="b in wb.batches" :key="b.id">
            <td class="code">{{ b.batchNo }}</td>
            <td class="num">{{ b.yearNo }}</td>
            <td><span class="p-tag" :class="b.status === 'ONGOING' ? 'due' : 'mute'">{{ b.status === 'ONGOING' ? '进行中' : '已归档' }}</span></td>
            <td>
              <div class="inline">
                <div class="p-progress" style="flex: 1"><i :style="{ width: (b.total ? Math.round(b.done * 100 / b.total) : 0) + '%' }" /></div>
                <span class="num">{{ b.done }}/{{ b.total }}</span>
              </div>
            </td>
            <td class="muted">{{ b.stdVersionNo }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="otherBatch" class="tip">
        可与上一批次（{{ otherBatch.batchNo }}）做比对：
        <button class="p-btn sm" @click="goCompare">查看差异</button>
      </div>
    </section>

    <section v-else class="p-card">
      <div class="member-toolbar">
        <div>
          <strong>项目成员与授权</strong>
          <div class="muted">项目角色独立于账号全局角色；“下级范围”会继承到该项目的子项目。</div>
        </div>
        <button class="p-btn primary" @click="openMember()">＋ 添加成员</button>
      </div>
      <div v-if="memberError" class="err member-error">{{ memberError }}</div>
      <table class="p-table">
        <thead><tr><th>人员</th><th>手机号</th><th>员工编号</th><th>组织</th><th>项目角色</th><th>范围</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="m in members" :key="m.userId">
            <td>{{ m.name }}</td>
            <td class="code">{{ m.phone }}</td>
            <td>{{ m.employeeNo || '—' }}</td>
            <td>{{ m.orgName || '—' }}</td>
            <td>{{ ({ LEADER: '负责人', INPUT: '录入员', VIEWER: '只读' })[m.role] || m.role }}</td>
            <td>{{ m.scope === 'SUBTREE' ? '本级及下级' : '仅本项目' }}</td>
            <td>{{ m.status === 'ACTIVE' ? '正常' : '已停用' }}</td>
            <td class="member-actions">
              <button class="p-btn sm" @click="openMember(m)">编辑</button>
              <button class="p-btn sm ghost" @click="removeMember(m)">移除</button>
            </td>
          </tr>
          <tr v-if="!members.length"><td colspan="8" class="p-empty">暂无项目成员，请添加授权人员。</td></tr>
        </tbody>
      </table>
    </section>

    <AppModal v-model="memberDialog" :title="memberEditing ? '编辑项目成员' : '添加项目成员'">
      <div class="form">
        <label v-if="!memberEditing" class="f">
          <span>手机号 <i>*</i></span>
          <div class="member-lookup">
            <input v-model.trim="memberForm.phone" class="p-input" inputmode="tel"
              @input="memberLookup = null; memberForm.userId = null; memberForm.name = ''; memberForm.employeeNo = ''; memberForm.password = ''" />
            <button class="p-btn" :disabled="memberLookingUp" @click="lookupMember">
              {{ memberLookingUp ? '查询中…' : '查询账号' }}
            </button>
          </div>
          <small v-if="memberLookup && memberLookup !== false">已匹配账号：{{ memberLookup.name }}，{{ memberLookup.status === 'ACTIVE' ? '添加后不会修改其账号密码。' : '此账号已停用，不能添加。' }}</small>
          <small v-else-if="memberLookup === false">未找到此手机号，将创建新账号。</small>
          <small v-else>先查询手机号；已注册账号将直接关联，未注册则创建新账号。</small>
        </label>
        <div v-if="!memberEditing && !memberForm.userId" class="row2">
          <label class="f"><span>姓名 <i>*</i></span><input v-model.trim="memberForm.name" class="p-input" /></label>
          <label class="f"><span>初始密码</span><input v-model="memberForm.password" type="password" class="p-input" autocomplete="new-password" /></label>
        </div>
        <label v-if="!memberEditing && memberForm.userId" class="f">
          <span>姓名</span><input :value="memberForm.name" class="p-input" disabled />
        </label>
        <div class="row2">
          <label v-if="!memberEditing" class="f"><span>员工编号</span><input v-model.trim="memberForm.employeeNo" class="p-input" /></label>
          <label class="f"><span>所属组织</span><input v-model.trim="memberForm.orgName" class="p-input" /></label>
        </div>
        <div v-if="memberEditing" class="row2">
          <label class="f"><span>员工编号</span><input v-model.trim="memberForm.employeeNo" class="p-input" /></label>
          <div />
        </div>
        <div class="row2">
          <label class="f">
            <span>项目角色</span>
            <select v-model="memberForm.role" class="p-select">
              <option value="LEADER">项目负责人</option><option value="INPUT">录入员</option><option value="VIEWER">只读</option>
            </select>
          </label>
          <label class="f">
            <span>授权范围</span>
            <select v-model="memberForm.scope" class="p-select">
              <option value="SELF">仅本项目</option><option value="SUBTREE">本级及所有下级</option>
            </select>
          </label>
        </div>
        <div v-if="!memberEditing" class="tip">新账号初始密码至少 8 位。已有手机号会直接关联账号，不会重置密码。</div>
        <div v-if="memberError" class="err">{{ memberError }}</div>
      </div>
      <template #footer>
        <button class="p-btn" @click="memberDialog = false">取消</button>
        <button class="p-btn primary" :disabled="memberSaving" @click="saveMember">
          {{ memberSaving ? '保存中…' : '保存成员' }}
        </button>
      </template>
    </AppModal>

    <AppModal v-model="showProjectEdit" title="编辑项目档案">
      <div class="form">
        <div class="row2">
          <label class="f"><span>项目编号</span><input v-model.trim="projectForm.code" class="p-input" /></label>
          <label class="f"><span>项目名称</span><input v-model.trim="projectForm.name" class="p-input" /></label>
        </div>
        <div class="row2">
          <label class="f">
            <span>管道类别</span>
            <select v-model="projectForm.category" class="p-select">
              <option v-for="c in CATEGORIES" :key="c.code" :value="c.code">{{ c.name }}</option>
            </select>
          </label>
          <label class="f">
            <span>负责人</span>
            <select v-model.number="projectForm.ownerUserId" class="p-select">
              <option :value="null">保持当前负责人</option>
              <option v-for="m in projectOwners" :key="m.userId" :value="m.userId">{{ m.name }} · {{ m.phone }}</option>
            </select>
          </label>
        </div>
        <div class="row2">
          <label class="f"><span>年度</span><input v-model.number="projectForm.yearNo" type="number" class="p-input" /></label>
          <label class="f">
            <span>项目状态</span>
            <select v-model="projectForm.status" class="p-select"><option value="ACTIVE">进行中</option><option value="INACTIVE">已停用</option></select>
          </label>
        </div>
        <label class="f"><span>覆盖范围</span><input v-model.trim="projectForm.coverage" class="p-input" /></label>
        <div class="row2">
          <label class="f"><span>所属行政区</span><input v-model.trim="projectForm.district" class="p-input" /></label>
          <label class="f"><span>参与单位</span><input v-model.trim="projectForm.orgName" class="p-input" /></label>
        </div>
        <div class="row2">
          <label class="f"><span>计划开始</span><input v-model="projectForm.startDate" type="date" class="p-input" /></label>
          <label class="f"><span>计划结束</span><input v-model="projectForm.endDate" type="date" class="p-input" /></label>
        </div>
        <label class="f"><span>项目来源</span><input v-model.trim="projectForm.source" class="p-input" /></label>
        <div class="tip">上级项目与层级由项目树维护，不在此处修改。</div>
        <div v-if="projectError" class="err">{{ projectError }}</div>
      </div>
      <template #footer>
        <button class="p-btn" @click="showProjectEdit = false">取消</button>
        <button class="p-btn primary" :disabled="projectSaving" @click="saveProject">
          {{ projectSaving ? '保存中…' : '保存档案' }}
        </button>
      </template>
    </AppModal>

    <AppModal v-model="showBatch" title="新建体检批次">
      <div class="form">
        <div class="row2">
          <label class="f">
            <span>年度</span>
            <input v-model.number="batchForm.yearNo" type="number" class="p-input" />
          </label>
          <label class="f">
            <span>轮次</span>
            <input v-model.number="batchForm.roundNo" type="number" class="p-input" />
          </label>
        </div>
        <div class="row2">
          <label class="f">
            <span>开始日期</span>
            <input v-model="batchForm.startDate" type="date" class="p-input" />
          </label>
          <label class="f">
            <span>结束日期</span>
            <input v-model="batchForm.endDate" type="date" class="p-input" />
          </label>
        </div>
        <label class="f">
          <span>体检标准版本 <i>*</i></span>
          <select v-model.number="batchForm.stdVersionId" class="p-select">
            <option v-for="v in versions" :key="v.id" :value="v.id">
              {{ v.versionNo }} · {{ v.versionName }}（{{ v.itemCount }} 项）
            </option>
          </select>
        </label>
        <div class="tip">
          批次一旦创建并引用该标准版本，版本将被锁定（不能修改；后续新版本发布后归档），
          报告按此版本快照生成，可长期追溯。
        </div>
        <div v-if="batchError" class="err">{{ batchError }}</div>
      </div>
      <template #footer>
        <button class="p-btn" @click="showBatch = false">取消</button>
        <button class="p-btn primary" :disabled="saving" @click="submitBatch">
          {{ saving ? '创建中…' : '创建批次' }}
        </button>
      </template>
    </AppModal>
  </template>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 16px; padding: 16px; flex-wrap: wrap; }
.code { font-size: 11.5px; color: var(--c-ink-3); letter-spacing: .4px; }
.title { font-size: 17px; font-weight: 700; margin-top: 3px; }
.sub { font-size: 12px; color: var(--c-ink-3); margin-top: 5px; }
.head-right { margin-left: auto; display: flex; gap: 8px; align-items: center; justify-content: flex-end; flex-wrap: wrap; }
.agent-link { color: var(--c-brand-2); border-color: #c9dced; background: #f7fbff; }
.agent-link:hover { border-color: var(--c-brand-3); background: var(--c-brand-soft); }
.member-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 14px 16px; }
.member-toolbar .muted { margin-top: 5px; }
.member-actions { display: flex; gap: 5px; }
.member-error { margin: 0 16px 10px; }
.member-lookup { display: flex; gap: 8px; }
.member-lookup .p-input { flex: 1; }

.tabs { display: flex; gap: 4px; margin: 16px 0 10px; }
.tab {
  border: 0; background: transparent; font-family: inherit; font-size: 13px;
  color: var(--c-ink-2); padding: 7px 14px; border-radius: 7px; cursor: pointer;
}
.tab.on { background: var(--c-brand-soft); color: var(--c-brand-2); font-weight: 600; }

.group + .group { border-top: 1px solid var(--c-line); }
.group-hd { display: flex; align-items: center; gap: 10px; padding: 12px 16px; }
.group-name { font-weight: 700; font-size: 13px; }
.spacer { flex: 1; }
.muted { color: var(--c-ink-3); font-size: 12px; }
.code { font-weight: 600; font-variant-numeric: tabular-nums; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.inline { display: flex; align-items: center; gap: 8px; }
.tip { padding: 12px 16px; border-top: 1px solid var(--c-line); font-size: 12.5px; color: var(--c-ink-2); display: flex; align-items: center; gap: 8px; }

.form { display: grid; gap: 14px; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.f { display: block; }
.f > span { display: block; font-size: 12.5px; color: var(--c-ink-2); margin-bottom: 6px; }
.f > span i { color: var(--c-bad); font-style: normal; }
.f small { display: block; margin-top: 5px; color: var(--c-ink-3); font-size: 11px; }
.f .p-input, .f .p-select { width: 100%; }
.form .tip { border: 0; padding: 0; font-size: 11.5px; color: var(--c-ink-3); line-height: 1.7; }
.err {
  background: #fdeaea; color: #b23b38; border: 1px solid #f3d2d0;
  border-radius: 8px; padding: 8px 11px; font-size: 12.5px;
}
</style>
