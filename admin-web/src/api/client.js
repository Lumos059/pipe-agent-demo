/**
 * 接口层：前端只认这两组接口，页面里不出现 fetch 细节。
 * - api   → Java 业务后端（Vite 代理 /api → 18080）
 * - agent → Python 智能体（Vite 代理 /agent → 8000，去掉前缀）
 *
 * 鉴权：登录后 token 存 localStorage，请求自动带 Authorization；
 * 401 一律清 token 并跳登录（除了登录页自己）。
 */
const API = '/api'

export const auth = {
  token: () => localStorage.getItem('wcp.token'),
  user: () => {
    try {
      return JSON.parse(localStorage.getItem('wcp.user') || 'null')
    } catch {
      return null
    }
  },
  save(token, user) {
    localStorage.setItem('wcp.token', token)
    localStorage.setItem('wcp.user', JSON.stringify(user))
  },
  clear() {
    localStorage.removeItem('wcp.token')
    localStorage.removeItem('wcp.user')
  },
  login: (phone, password) =>
    request(`${API}/auth/login`, { method: 'POST', body: { phone, password }, auth: false }),
  register: (name, phone, password) =>
    request(`${API}/auth/register`, { method: 'POST', body: { name, phone, password }, auth: false })
}

async function request(path, { method = 'GET', body, auth: needAuth = true } = {}) {
  const headers = {}
  if (body) headers['content-type'] = 'application/json'
  const token = localStorage.getItem('wcp.token')
  if (needAuth && token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined
  })
  const raw = await res.text()
  let data = null
  try {
    data = raw ? JSON.parse(raw) : null
  } catch {
    data = raw
  }

  if (res.status === 401) {
    localStorage.removeItem('wcp.token')
    localStorage.removeItem('wcp.user')
    if (!location.pathname.startsWith('/login')) {
      location.href = `/login?redirect=${encodeURIComponent(location.pathname)}`
    }
    throw new Error('登录已过期，请重新登录')
  }
  if (!res.ok) {
    const msg = (data && (data.message || data.detail || data.error)) || `请求失败（${res.status}）`
    throw new Error(msg)
  }
  return data
}

export const api = {
  health: () => request(`${API}/health`, { auth: false }),
  overview: (batchId) => request(`${API}/overview${batchId ? `?batchId=${batchId}` : ''}`),
  overviewGroup: (groupId) => request(`${API}/overview/group?groupId=${groupId}`),

  projects: () => request(`${API}/projects`),
  createProject: (body) => request(`${API}/projects`, { method: 'POST', body }),
  updateProject: (id, body) => request(`${API}/projects/${id}`, { method: 'PUT', body }),
  projectMembers: (projectId) => request(`${API}/projects/${projectId}/members`),
  lookupProjectMember: (projectId, phone) =>
    request(`${API}/projects/${projectId}/members/lookup?phone=${encodeURIComponent(phone)}`),
  addProjectMember: (projectId, body) =>
    request(`${API}/projects/${projectId}/members`, { method: 'POST', body }),
  updateProjectMember: (projectId, userId, body) =>
    request(`${API}/projects/${projectId}/members/${userId}`, { method: 'PUT', body }),
  removeProjectMember: (projectId, userId) =>
    request(`${API}/projects/${projectId}/members/${userId}`, { method: 'DELETE' }),
  batches: (projectId) => request(`${API}/projects/${projectId}/batches`),
  createBatch: (projectId, body) => request(`${API}/projects/${projectId}/batches`, { method: 'POST', body }),
  segments: ({ batchId, category, status } = {}) => {
    const q = new URLSearchParams()
    q.set('batchId', batchId)
    if (category) q.set('category', category)
    if (status) q.set('status', status)
    return request(`${API}/segments?${q.toString()}`)
  },
  drafts: ({ projectId, batchId } = {}) => {
    const q = new URLSearchParams()
    if (projectId) q.set('projectId', projectId)
    if (batchId) q.set('batchId', batchId)
    return request(`${API}/drafts?${q.toString()}`)
  },
  deleteDraft: (segmentId, batchId) =>
    request(`${API}/segments/${segmentId}/draft?batchId=${batchId}`, { method: 'DELETE' }),
  segmentHistory: (segmentId) => request(`${API}/segments/${segmentId}/history`),
  createSegment: (body) => request(`${API}/segments`, { method: 'POST', body }),
  updateSegment: (id, body) => request(`${API}/segments/${id}`, { method: 'PUT', body }),
  importSegments: (projectId, csv) =>
    request(`${API}/segments/import`, { method: 'POST', body: { projectId, csv } }),

  form: (segmentId, batchId) =>
    request(`${API}/segments/${segmentId}/form${batchId ? `?batchId=${batchId}` : ''}`),
  submit: (segmentId, batchId, items) =>
    request(`${API}/segments/${segmentId}/submit?batchId=${batchId}`, { method: 'POST', body: { items } }),
  draft: (segmentId, batchId, items) =>
    request(`${API}/segments/${segmentId}/draft?batchId=${batchId}`, { method: 'POST', body: { items } }),
  result: (segmentId, batchId) =>
    request(`${API}/segments/${segmentId}/result${batchId ? `?batchId=${batchId}` : ''}`),

  categories: () => request(`${API}/standards/categories`),
  versions: (category) => request(`${API}/standards/${category}/versions`),
  version: (id) => request(`${API}/standards/versions/${id}`),
  createStandardDraft: (id, body) =>
    request(`${API}/standards/versions/${id}/draft`, { method: 'POST', body }),
  updateStandardDraft: (id, body) =>
    request(`${API}/standards/versions/${id}`, { method: 'PUT', body }),
  publishStandard: (id) =>
    request(`${API}/standards/versions/${id}/publish`, { method: 'POST' })
}

export const agent = {
  health: () => request('/agent/api/health'),
  chat: (sessionId, text, projectId = null, batchId = null) =>
    request('/agent/api/chat', {
      method: 'POST',
      body: { session_id: sessionId, text, project_id: projectId, batch_id: batchId }
    }),
  // 流式对话：SSE 逐段回传，onToken 收到文本增量，resolve 完整 ChatResponse
  chatStream: async (sessionId, text, projectId = null, batchId = null, onToken) => {
    const headers = { 'content-type': 'application/json' }
    const token = localStorage.getItem('wcp.token')
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch('/agent/api/chat/stream', {
      method: 'POST',
      headers,
      body: JSON.stringify({ session_id: sessionId, text, project_id: projectId, batch_id: batchId })
    })
    if (res.status === 401) {
      localStorage.removeItem('wcp.token')
      localStorage.removeItem('wcp.user')
      location.href = `/login?redirect=${encodeURIComponent(location.pathname)}`
      throw new Error('登录已过期，请重新登录')
    }
    if (!res.ok) {
      const raw = await res.text()
      let msg = `请求失败（${res.status}）`
      try { msg = JSON.parse(raw).detail || JSON.parse(raw).message || msg } catch { msg = raw.slice(0, 120) || msg }
      throw new Error(msg)
    }
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    let final = null
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      let idx
      while ((idx = buf.indexOf('\n\n')) >= 0) {
        const chunk = buf.slice(0, idx)
        buf = buf.slice(idx + 2)
        const line = chunk.split('\n').find((l) => l.startsWith('data:'))
        if (!line) continue
        const data = line.slice(5).trim()
        if (!data || data === '[DONE]') continue
        try {
          const obj = JSON.parse(data)
          if (typeof obj.t === 'string') onToken(obj.t)
          else if (obj.reply !== undefined || obj.session_id) final = obj
        } catch { /* 忽略不完整分片 */ }
      }
    }
    if (!final) throw new Error('流式响应意外结束')
    return final
  },
  reset: (sessionId, projectId = null, batchId = null) =>
    request('/agent/api/reset', {
      method: 'POST',
      body: { session_id: sessionId, project_id: projectId, batch_id: batchId }
    }),
  capabilities: () => request('/agent/api/capabilities'),
  sessions: () => request('/agent/api/sessions'),
  session: (id) => request(`/agent/api/sessions/${id}`),
  removeSession: (id) => request(`/agent/api/sessions/${id}`, { method: 'DELETE' })
}

export const reports = {
  project: (projectId, batchId) =>
    request(`/api/reports/project?projectId=${projectId}${batchId ? `&batchId=${batchId}` : ''}`),
  segment: (segmentId, batchId) => request(`/api/reports/segment/${segmentId}?batchId=${batchId}`),
  segmentCompare: (segmentId, batchA, batchB) =>
    request(`/api/compare/segment/${segmentId}?batchA=${batchA}&batchB=${batchB}`),
  compare: (projectId, batchA, batchB) =>
    request(`/api/compare/segments?projectId=${projectId}&batchA=${batchA}&batchB=${batchB}`),
  workbench: (projectId, batchId) =>
    request(`/api/projects/${projectId}/workbench${batchId ? `?batchId=${batchId}` : ''}`)
}

/** 四级判定的展示配置：文字、配色、含义，全站唯一来源 */
export const LEVELS = {
  IV: { code: 'IV', name: '继续运行', color: 'var(--c-ok)', desc: '≥90 分，常规管理' },
  III: { code: 'III', name: '评估后更换', color: 'var(--c-warn)', desc: '80–89 分，定期复核' },
  II: { code: 'II', name: '限期更换', color: 'var(--c-mid)', desc: '70–79 分，及时整治' },
  I: { code: 'I', name: '强制更换', color: 'var(--c-bad)', desc: '<70 分，立即整治' }
}

export const CATEGORIES = [
  { code: 'MUNICIPAL_WATER', name: '市政供水管' },
  { code: 'BUILDING_WATER', name: '建筑供水管' },
  { code: 'GAS', name: '燃气管道' },
  { code: 'SEWAGE', name: '污水管道' },
  { code: 'FIRE', name: '消防管道' }
]

/** 当前登录人能否新建/修改（后端也会再校验一次，这里只控制按钮显隐） */
export const canWrite = () => ['ADMIN', 'LEADER'].includes((auth.user() || {}).role)
