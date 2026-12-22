import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { title: '登录', blank: true } },
  { path: '/register', name: 'register', component: () => import('../views/Register.vue'), meta: { title: '注册', blank: true } },
  { path: '/', name: 'overview', component: () => import('../views/Overview.vue'), meta: { title: '总览', sub: '项目群视角 · 五类专业体检进度' } },
  { path: '/projects', name: 'projects', component: () => import('../views/ProjectList.vue'), meta: { title: '项目管理', sub: '项目 → 子项目 → 批次 → 人员权限' } },
  { path: '/projects/:id', name: 'project-workbench', component: () => import('../views/ProjectWorkbench.vue'), meta: { title: '项目工作台', sub: '批次、层级与管段维护' } },
  { path: '/ledger', name: 'ledger', component: () => import('../views/Ledger.vue'), meta: { title: '管段台账', sub: '五类台账同一套列，跨类别可比' } },
  { path: '/drafts', name: 'drafts', component: () => import('../views/Drafts.vue'), meta: { title: '暂存草稿', sub: '继续现场填报，未提交数据不参与评分' } },
  { path: '/compare', name: 'compare', component: () => import('../views/Compare.vue'), meta: { title: '批次比对', sub: '同一管段跨批次差异标注' } },
  { path: '/river-3d', name: 'river-3d', component: () => import('../views/River3D.vue'), meta: { title: '三维河道', sub: '交互式河道点云与地形示意' } },
  { path: '/reports/project', name: 'project-report', component: () => import('../views/ProjectReport.vue'), meta: { title: '项目评估报告', sub: 'A4 版式，可直接打印或导出 PDF' } },
  { path: '/reports/segment/:id', name: 'segment-report', component: () => import('../views/SegmentReport.vue'), meta: { title: '管段评分报告', sub: 'A4 报告 · 历史趋势 · PDF / Word 导出' } },
  { path: '/segments/:id/fill', name: 'segment-fill', component: () => import('../views/SegmentFill.vue'), meta: { title: '管段体检录入', sub: '字段由标准驱动，提交即出分' } },
  { path: '/segments/:id/result', name: 'segment-result', component: () => import('../views/SegmentResult.vue'), meta: { title: '管段评分结果', sub: '结论、维度分与细项明细' } },
  { path: '/segments/:id/history', name: 'segment-history', component: () => import('../views/SegmentHistory.vue'), meta: { title: '管段批次记录', sub: '查看同一管段的历次评分与标准快照' } },
  { path: '/segments/:id/compare', name: 'segment-compare', component: () => import('../views/SegmentCompare.vue'), meta: { title: '管段批次比对', sub: '逐维度、逐细项对照两次体检变化' } },
  { path: '/standards', name: 'standards', component: () => import('../views/Standards.vue'), meta: { title: '体检标准', sub: '五类管道 · 版本 · 维度/细项/判定线' } },
  { path: '/standards/:id', name: 'standard-detail', component: () => import('../views/StandardDetail.vue'), meta: { title: '标准明细', sub: '该版本的维度权重、判定线与依据' } },
  { path: '/chat', name: 'chat', component: () => import('../views/Chat.vue'), meta: { title: '智能体', sub: '问答 + 引导 + 报告 + 播报，全程留痕' } }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

router.beforeEach((to) => {
  const token = localStorage.getItem('wcp.token')
  if (to.meta.blank) {
    return token ? { path: '/' } : true
  }
  if (!token) return { path: '/login', query: { redirect: to.fullPath } }
  return true
})

router.afterEach((to) => {
  document.title = `${to.meta.title || '管理端'} · 管道体检平台`
})

export default router
