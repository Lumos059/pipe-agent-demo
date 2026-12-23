<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { DataAnalysis, EditPen, Search, Compass, QuestionFilled, Notebook, FolderAdd } from '@element-plus/icons-vue'
import { agent, api, LEVELS, reports } from '../api/client'
import { useProject } from '../composables/useProject'

const route = useRoute()
const router = useRouter()

const sessionId = ref(null)
const contextProjectId = ref(Number(route.query.projectId) || null)
const contextBatchId = ref(Number(route.query.batchId) || null)
const contextProjectName = ref(String(route.query.projectName || ''))

function sidKey() {
  return contextProjectId.value ? `wcp.agent.sid.${contextProjectId.value}` : 'wcp.agent.sid'
}

const { setCurrentProject } = useProject()
const projectList = ref([])
const switchableProjects = computed(() =>
  projectList.value.filter((p) => (p.levelNo ?? 1) > 1)
)

async function loadProjects() {
  try {
    projectList.value = await api.projects()
  } catch (e) {
    projectList.value = []
  }
}

async function switchProject(e) {
  const projectId = Number(e.target.value)
  if (!projectId || projectId === contextProjectId.value) return
  try {
    const wb = await reports.workbench(projectId, null)
    const name = wb?.project?.name || ''
    const batchId = wb?.currentBatchId || null
    setCurrentProject({ id: projectId, name, batchId, category: wb?.project?.category || '' })
    await router.replace({ path: '/chat', query: { projectId, batchId: batchId || undefined, projectName: name } })
  } catch (err) {
    /* ignore */
  }
}
const messages = ref([])        // { role, text, options, report, compare, speak }
const card = ref(null)
const sessions = ref([])
const capabilities = ref([])
const input = ref('')
const busy = ref(false)
const speakOn = ref(false)
const speaking = ref(false)
const speakError = ref('')
const listening = ref(false)
const llm = ref(null)
const chatEl = ref(null)
const deletingSessionId = ref(null)
const sessionError = ref('')
let speechGeneration = 0

const showGuide = ref(true)
function toggleGuide() {
  showGuide.value = !showGuide.value
}

const GUIDE = [
  {
    group: '评估与报告', icon: DataAnalysis,
    items: [
      { label: '生成项目评估报告', say: '生成项目评估报告' },
      { label: '生成管段评分报告', say: '生成管段评分报告' },
      { label: '播报报告结论', say: '播报报告结论' },
      { label: '查本批完成度', say: '本批评估的完成度是多少' }
    ]
  },
  {
    group: '填报与评分', icon: EditPen,
    items: [
      { label: '开始填报', say: '开始填报' },
      { label: '切换管段', say: '切换管段' },
      { label: '提交评分', say: '提交评分' },
      { label: '保存草稿', say: '保存草稿' }
    ]
  },
  {
    group: '项目管理', icon: FolderAdd,
    items: [
      { label: '新建子项目', say: '新建子项目' },
      { label: '新建批次', say: '新建批次' }
    ]
  },
  {
    group: '数据查询', icon: Search,
    items: [
      { label: '查 PPR 管数据', say: '查一下 PPR 管的体检数据' },
      { label: '查球墨铸铁管', say: '查球墨铸铁管的体检数据' },
      { label: '查Ⅰ级管段', say: '查出所有Ⅰ级管段' },
      { label: '查低分管段', say: '查出得分低于70的管段' }
    ]
  },
  {
    group: '页面导航', icon: Compass,
    items: [
      { label: '去总览', say: '打开总览' },
      { label: '去三维河道', say: '打开三维河道' },
      { label: '去报告页', say: '打开报告' },
      { label: '去体检台账', say: '打开体检台账' }
    ]
  },
  {
    group: '标准答疑', icon: QuestionFilled,
    items: [
      { label: '1级是什么意思', say: '1级是什么意思' },
      { label: '评分标准', say: '评分标准是什么' },
      { label: '一票否决', say: '一票否决是什么意思' }
    ]
  },
  {
    group: '待办与台账', icon: Notebook,
    items: [
      { label: '我的待办', say: '我的待办' },
      { label: '体检台账', say: '体检台账' },
      { label: '逾期提醒', say: '有哪些逾期未处理的管段' }
    ]
  }
]

function scrollBottom() {
  nextTick(() => {
    if (chatEl.value) chatEl.value.scrollTop = chatEl.value.scrollHeight
  })
}

function inlineMarkdown(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, '$1<em>$2</em>')
}

function renderMarkdown(text) {
  const source = String(text || '')
    .replace(/\r\n?/g, '\n')
    .replace(/\n?[—-]{2,}\s*回到当前项\s*[—-]{2,}[\s\S]*$/, '')
    .replace(/[ \t]*(?:→|->)[ \t]*/g, ' 对应 ')
  const lines = source.split('\n')
  const blocks = []
  const paragraph = []
  let listItems = []
  let listTag = ''
  const tableCells = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim())
  const tableSeparator = /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(`<p>${paragraph.map(inlineMarkdown).join('<br>')}</p>`)
      paragraph.length = 0
    }
  }
  const flushList = () => {
    if (listItems.length) {
      blocks.push(`<${listTag}>${listItems.map((item) => `<li>${inlineMarkdown(item)}</li>`).join('')}</${listTag}>`)
      listItems = []
      listTag = ''
    }
  }

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index]
    const trimmed = line.trim()
    const heading = trimmed.match(/^(#{1,3})\s+(.+)$/)
    const list = trimmed.match(/^(?:[-*+]|\d+[.)]|[·•])\s+(.+)$/)
    if (!trimmed) {
      flushParagraph()
      flushList()
    } else if (heading) {
      flushParagraph()
      flushList()
      const level = heading[1].length
      blocks.push(`<h${level}>${inlineMarkdown(heading[2])}</h${level}>`)
    } else if (/^(---+|___+|\*\*\*+)$/.test(trimmed)) {
      flushParagraph()
      flushList()
      blocks.push('<hr>')
    } else if (trimmed.includes('|') && tableSeparator.test(lines[index + 1] || '')) {
      flushParagraph()
      flushList()
      const headers = tableCells(line)
      const rows = []
      index += 2
      while (index < lines.length && lines[index].trim().includes('|')) {
        rows.push(tableCells(lines[index]))
        index += 1
      }
      index -= 1
      blocks.push(`<div class="md-table-wrap"><table><thead><tr>${headers.map((cell) => `<th>${inlineMarkdown(cell)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${headers.map((_, cellIndex) => `<td>${inlineMarkdown(row[cellIndex] || '')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`)
    } else if (list) {
      flushParagraph()
      const tag = /^\d+[.)]/.test(trimmed) ? 'ol' : 'ul'
      if (listTag && listTag !== tag) flushList()
      listTag = tag
      listItems.push(list[1])
    } else if (trimmed.startsWith('>')) {
      flushParagraph()
      flushList()
      blocks.push(`<blockquote>${inlineMarkdown(trimmed.replace(/^>\s?/, ''))}</blockquote>`)
    } else {
      flushList()
      paragraph.push(line)
    }
  }
  flushParagraph()
  flushList()
  return blocks.join('')
}

async function loadSessions() {
  try {
    sessions.value = await agent.sessions()
  } catch (e) {
    sessions.value = []
  }
}

async function openSession(id) {
  try {
    const d = await agent.session(id)
    sessionId.value = id
    localStorage.setItem(sidKey(), id)
    messages.value = d.messages.map((m) => ({
      role: m.role,
      text: m.text,
      options: m.payload?.options || [],
      report: m.payload?.report || null,
      compare: m.payload?.compare || null,
      speak: m.payload?.speak || null,
      nav: m.payload?.nav || null
    }))
    showGuide.value = !messages.value.some((m) => m.role === 'user')
    card.value = d.card
    scrollBottom()
  } catch (e) {
    /* ignore */
  }
}

async function newChat() {
  try {
    const d = await agent.reset(
      sessionId.value, contextProjectId.value, contextBatchId.value
    )
    sessionId.value = d.session_id
    localStorage.setItem(sidKey(), d.session_id)
    messages.value = []
    showGuide.value = true
    card.value = null
    await loadSessions()
  } catch (e) {
    messages.value.push({ role: 'agent', text: `新建对话失败：${e.message}`, options: [] })
  }
}

async function send(text) {
  const t = (text ?? input.value).trim()
  if (!t || busy.value) return
  const playbackGeneration = speechGeneration
  input.value = ''
  messages.value.push({ role: 'user', text: t })
  showGuide.value = false
  messages.value.push({ role: 'agent', text: '', options: [] })
  const agentIdx = messages.value.length - 1
  scrollBottom()
  busy.value = true
  try {
    const d = await chatStreamWithFallback(
      t,
      (tok) => { messages.value[agentIdx].text += tok; scrollBottom() },
      () => { messages.value[agentIdx].text = '' }
    )
    sessionId.value = d.session_id || sessionId.value
    if (d.session_id) localStorage.setItem(sidKey(), d.session_id)
    messages.value[agentIdx] = {
      role: 'agent',
      text: d.reply || '(无回复)',
      options: d.options || [],
      report: d.report || null,
      compare: d.compare || null,
      speak: d.speak || null,
      nav: d.nav || null
    }
    card.value = d.card
    if (d.capabilities) capabilities.value = d.capabilities
    const speechText = d.speak || d.reply
    if (speechText && (d.autoSpeak || speakOn.value) && playbackGeneration === speechGeneration) {
      speak(speechText)
    }
    await loadSessions()
  } catch (e) {
    messages.value[agentIdx] = {
      role: 'agent',
      text: `智能体没响应（${e.message}）。可能是服务正在重启——点下面重试，或稍等几秒。`,
      options: [],
      retryText: t
    }
  } finally {
    busy.value = false
    scrollBottom()
  }
}

/** 会话失效/服务刚重启时自愈：流式失败时丢掉旧 session 重试一次 */
async function chatStreamWithFallback(text, onToken, onReset) {
  let retried = false
  while (true) {
    try {
      return await agent.chatStream(
        sessionId.value, text, contextProjectId.value, contextBatchId.value, onToken
      )
    } catch (e) {
      if (retried) throw e
      retried = true
      onReset && onReset()
      localStorage.removeItem(sidKey())
      sessionId.value = null
      await new Promise((r) => setTimeout(r, 800))
    }
  }
}

/* ---------------------------------------------------------------- 语音 */
let currentAudio = null
function stopSpeak() {
  speechGeneration += 1
  if (currentAudio) {
    currentAudio.pause()
    URL.revokeObjectURL(currentAudio.src)
    currentAudio = null
  }
  if ('speechSynthesis' in window) speechSynthesis.cancel()
  speaking.value = false
  speakError.value = ''
}

function toggleSpeakOn() {
  speakOn.value = !speakOn.value
  if (!speakOn.value) stopSpeak()
}

function loadSpeechVoices() {
  const voices = speechSynthesis.getVoices()
  if (voices.length) return Promise.resolve(voices)
  return new Promise((resolve) => {
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      speechSynthesis.removeEventListener('voiceschanged', finish)
      resolve(speechSynthesis.getVoices())
    }
    speechSynthesis.addEventListener('voiceschanged', finish, { once: true })
    window.setTimeout(finish, 1500)
  })
}

async function speakWithServer(text) {
  try {
    const res = await fetch('/agent/api/tts', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text })
    })
    const ct = res.headers.get('content-type') || ''
    if (res.ok && ct.includes('audio')) {
      const blob = await res.blob()
      currentAudio = new Audio(URL.createObjectURL(blob))
      currentAudio.onended = () => (speaking.value = false)
      speaking.value = true
      await currentAudio.play()
      return true
    }
  } catch (e) {
    if (currentAudio) {
      currentAudio.pause()
      URL.revokeObjectURL(currentAudio.src)
      currentAudio = null
    }
  }
  return false
}

/** Start browser speech before waiting on the remote TTS service. */
async function speak(text) {
  if (!text) return
  stopSpeak()
  speakError.value = ''
  if (!('speechSynthesis' in window)) {
    if (await speakWithServer(text)) return
    speakError.value = '浏览器不支持语音朗读，且语音服务未返回可播放音频。'
    return
  }
  const voices = await loadSpeechVoices()
  if (voices.length) {
    const gen = speechGeneration
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'zh-CN'
    u.rate = 1.05
    u.voice = voices.find((voice) => voice.lang.toLowerCase() === 'zh-cn')
      || voices.find((voice) => voice.lang.toLowerCase().startsWith('zh'))
      || voices[0]
    u.onstart = () => { speakError.value = '' }
    u.onend = () => (speaking.value = false)
    u.onerror = (event) => {
      if (gen !== speechGeneration) return
      speaking.value = false
      // 被主动取消/打断是正常流程，不算错误，不弹提示
      if (event.error === 'interrupted' || event.error === 'canceled') return
      speakError.value = `语音播放失败${event.error ? `（${event.error}）` : ''}，请检查系统音量和输出设备。`
    }
    speaking.value = true
    speechSynthesis.speak(u)
    return
  }
  if (await speakWithServer(text)) return
  speakError.value = '未检测到系统语音，语音服务也未返回可播放音频。'
}

function testSpeak() {
  speak('语音播报测试。如果你能听到这句话，朗读功能正常。')
}

/* 录音 → 服务端 ASR（灵 Ming-3.0-asr）→ 自动发送 */
let recorder = null
let chunks = []

async function mic() {
  if (listening.value) {
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    return
  }
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    return speechFallback()
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    chunks = []
    recorder = new MediaRecorder(stream)
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data)
    recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      listening.value = false
      const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' })
      if (blob.size < 1000) return
      busy.value = true
      try {
        const res = await fetch('/agent/api/asr', {
          method: 'POST',
          headers: { 'content-type': blob.type || 'audio/webm' },
          body: blob
        })
        const d = await res.json()
        if (d.available && d.text) {
          busy.value = false
          send(d.text)
        } else {
          busy.value = false
          messages.value.push({ role: 'agent', text: `没听清（${d.hint || '识别服务不可用'}）。再说一次，或者直接打字。`, options: [] })
        }
      } catch (e) {
        busy.value = false
        messages.value.push({ role: 'agent', text: `语音上传失败：${e.message}`, options: [] })
      }
      scrollBottom()
    }
    recorder.start()
    listening.value = true
    setTimeout(() => {
      if (listening.value && recorder && recorder.state !== 'inactive') recorder.stop()
    }, 8000)
  } catch (e) {
    speechFallback()
  }
}

function speechFallback() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!SR) {
    messages.value.push({
      role: 'agent',
      text: '当前浏览器拿不到麦克风权限，也不支持语音识别。可以直接打字，或换 Edge/Chrome 再试。',
      options: []
    })
    scrollBottom()
    return
  }
  const rec = new SR()
  rec.lang = 'zh-CN'
  rec.interimResults = false
  rec.maxAlternatives = 1
  listening.value = true
  rec.onresult = (e) => send(e.results[0][0].transcript)
  rec.onerror = () => (listening.value = false)
  rec.onend = () => (listening.value = false)
  rec.start()
}

async function removeSession(id) {
  if (deletingSessionId.value) return
  const session = sessions.value.find((item) => item.id === id)
  const title = session?.title || '这条历史对话'
  if (!window.confirm(`确定删除“${title}”吗？删除后无法恢复。`)) return
  deletingSessionId.value = id
  sessionError.value = ''
  try {
    await agent.removeSession(id)
    sessions.value = sessions.value.filter((s) => s.id !== id)
    if (id === sessionId.value) {
      stopSpeak()
      sessionId.value = null
      localStorage.removeItem(sidKey())
      messages.value = []
      card.value = null
    }
    await loadSessions()
  } catch (e) {
    sessionError.value = `删除失败：${e.message}`
  } finally {
    deletingSessionId.value = null
  }
}

const lvlColor = (c) => (LEVELS[c] || {}).color || 'var(--c-ink-3)'

async function initContext() {
  contextProjectId.value = Number(route.query.projectId) || null
  contextBatchId.value = Number(route.query.batchId) || null
  contextProjectName.value = String(route.query.projectName || '')
  sessionId.value = localStorage.getItem(sidKey()) || null

  if (contextProjectId.value) {
    // 项目上下文：该项目的会话接着用（不重建），没有才新建；不重复弹欢迎语
    if (sessionId.value) {
      await openSession(sessionId.value)
      if (!messages.value.length) {
        try {
          const d = await agent.chat(sessionId.value, '', contextProjectId.value, contextBatchId.value)
          card.value = d.card || null
        } catch (e) {
          /* ignore */
        }
      }
      return
    }
    try {
      const d = await agent.reset(null, contextProjectId.value, contextBatchId.value)
      sessionId.value = d.session_id
      localStorage.setItem(sidKey(), d.session_id)
      messages.value = [{
        role: 'agent',
        text: `已切换到「${contextProjectName.value || '当前项目'}」项目。`,
        options: []
      }]
      card.value = null
      await loadSessions()
    } catch (e) {
      messages.value = [{ role: 'agent', text: `无法定位当前项目：${e.message}。`, options: [] }]
    }
    return
  }

  const say = route.query.say
  if (say) {
    router.replace({ path: '/chat' })
    await send(String(say))
    return
  }
  if (sessionId.value) {
    await openSession(sessionId.value)
    if (!messages.value.length) await newChat()
  } else {
    await newChat()
  }
}

onMounted(async () => {
  try {
    const h = await agent.health()
    llm.value = h.llm || null
  } catch (e) {
    llm.value = null
    messages.value.push({
      role: 'agent',
      text: '智能体服务当前未启动。先跑 tools\\start-all.ps1，再点「重试」。',
      options: [],
      retryText: '你好'
    })
  }
  try {
    const cap = await agent.capabilities()
    capabilities.value = cap.groups
  } catch (e) {
    capabilities.value = []
  }
  await loadSessions()
  await loadProjects()
  await initContext()
})

watch(() => route.query.projectId, () => {
  initContext()
})

watch(speaking, (v) => { if (!v) speaking.value = false })
</script>

<template>
  <div class="chat">
    <!-- 历史会话 -->
    <aside class="p-card history">
      <div class="p-card-hd">
        <h2>历史对话</h2>
        <span class="spacer" />
        <button class="p-btn sm" @click="newChat">新对话</button>
      </div>
      <div class="his-list">
        <div v-if="sessionError" class="session-error" role="alert">{{ sessionError }}</div>
        <div
          v-for="s in sessions" :key="s.id" class="his-item"
          :class="{ on: s.id === sessionId }" @click="openSession(s.id)"
        >
          <div class="his-top">
            <span class="his-title">{{ s.title || '未命名对话' }}</span>
            <button
              class="del" :aria-label="`删除历史对话：${s.title || '未命名对话'}`"
              title="删除历史对话" :disabled="deletingSessionId === s.id"
              @click.stop="removeSession(s.id)"
            >{{ deletingSessionId === s.id ? '…' : '×' }}</button>
          </div>
          <div class="his-meta">
            {{ s.message_count }} 条 · {{ (s.updated_at || '').slice(5, 16) }}
          </div>
        </div>
        <div v-if="!sessions.length" class="p-empty">还没有对话记录</div>
      </div>
    </aside>

    <!-- 对话 -->
    <div class="p-card pane">
      <div class="p-card-hd">
        <h2>管道体检助手</h2>
        <select v-if="switchableProjects.length" class="project-switch"
                :value="contextProjectId || ''" @change="switchProject">
          <option v-if="!contextProjectId" value="">选择项目…</option>
          <option v-for="p in switchableProjects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <span class="p-tag" :class="llm?.enabled ? 'due' : 'mute'" :title="llm?.reason || ''">
          {{ llm?.enabled ? 'LLM 已接入' : 'LLM 未接入' }}
        </span>
        <span class="spacer" />
        <button class="p-btn sm" :class="{ primary: showGuide }" @click="toggleGuide">快捷指令</button>
        <button class="p-btn sm" @click="testSpeak">试听</button>
        <button class="p-btn sm" :class="{ primary: speakOn }" @click="toggleSpeakOn">
          朗读{{ speakOn ? '：开' : '：关' }}
        </button>
        <button v-if="speaking" class="p-btn sm" @click="stopSpeak">停止播报</button>
      </div>
      <div v-if="speakError" class="session-error" role="status">{{ speakError }}</div>

      <div ref="chatEl" class="stream">
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <div class="who">{{ m.role === 'user' ? '我' : '管' }}</div>
          <div class="body">
            <div v-if="m.role === 'agent'" class="bubble markdown" v-html="renderMarkdown(m.text)" />
            <div v-else class="bubble">{{ m.text }}</div>
            <div v-if="m.role === 'agent' && !m.report && m.text" class="message-actions">
              <button class="p-btn sm" @click="speak(m.text)">🔊 朗读回答</button>
            </div>

            <!-- 报告卡片 -->
            <div v-if="m.report" class="report" :class="`report-${m.report.levelCode || 'default'}`">
              <div class="rp-hd">
                <div class="rp-icon">评</div>
                <div class="rp-title">
                  <span class="rp-kind">{{ m.report.kind === 'PROJECT' ? '项目评估报告' : '管段评分报告' }}</span>
                  <span class="rp-no">{{ m.report.reportNo || '评估结果' }}</span>
                </div>
                <span class="spacer" />
                <button v-if="m.speak" class="p-btn sm" @click="speak(m.speak)">🔊 播报</button>
              </div>
              <div class="rp-overview">
                <div class="rp-scorebox">
                  <span class="rp-label">综合得分</span>
                  <div class="rp-score" :style="{ color: lvlColor(m.report.levelCode) }">
                    {{ m.report.score ?? '—' }}<small>分</small>
                  </div>
                  <span class="rp-level" :class="m.report.levelCode">
                    {{ m.report.levelName || `${m.report.levelCode || '—'} 级` }}
                  </span>
                </div>
                <div class="rp-kpis">
                  <div><b>{{ m.report.submitted ?? m.report.total ?? '—' }}</b><span>已评管段</span></div>
                  <div v-if="m.report.completion != null"><b>{{ m.report.completion }}%</b><span>完成度</span></div>
                  <div><b :class="{ bad: (m.report.vetoCount ?? (m.report.veto ? 1 : 0)) > 0 }">{{ m.report.vetoCount ?? (m.report.veto ? 1 : 0) }}</b><span>一票否决</span></div>
                  <div v-if="m.report.redCount != null"><b class="bad">{{ m.report.redCount }}</b><span>Ⅰ级管段</span></div>
                </div>
              </div>
              <div v-if="m.report.completion != null" class="rp-completion">
                <div><span>本批评估进度</span><b>{{ m.report.completion }}%</b></div>
                <div class="rp-track">
                  <i :style="{ width: `${Math.min(100, Math.max(0, m.report.completion))}%` }" />
                </div>
              </div>
              <div v-if="m.report.veto && m.report.vetoHits?.length" class="rp-veto">
                <b>一票否决</b><span>{{ m.report.vetoHits.join('、') }}</span>
              </div>
              <div v-if="m.report.issues && m.report.issues.length" class="rp-issues">
                <div class="rp-issues-title">重点关注</div>
                <div v-for="it in m.report.issues.slice(0, 3)" :key="it.code || it.name" class="rp-issue">
                  <span class="rp-issue-name">{{ it.code ? `${it.code} · ` : '' }}{{ it.name }}</span>
                  <span class="rp-issue-score">{{ it.score }} 分</span>
                </div>
              </div>
              <div class="rp-ft">
                <span class="muted">{{ m.report.batchNo }} · {{ m.report.standardVersionNo }} · {{ m.report.generatedAt }}</span>
                <router-link v-if="m.report.url" :to="m.report.url" class="p-btn sm primary">查看完整报告</router-link>
              </div>
            </div>

            <!-- 比对卡片 -->
            <div v-if="m.compare" class="compare">
              <div class="cmp-hd">
                <span>{{ m.compare.batchA?.batchNo }}</span>
                <span class="cmp-label">对比</span>
                <span>{{ m.compare.batchB?.batchNo }}</span>
                <span class="spacer" />
                <router-link :to="m.compare.url" class="p-btn sm">打开比对页</router-link>
              </div>
              <div class="cmp-sum">
                <span>变化 {{ m.compare.summary.changed }}</span>
                <span class="up">↑ {{ m.compare.summary.up }}</span>
                <span class="down">↓ {{ m.compare.summary.down }}</span>
                <span>新增 {{ m.compare.summary.added }}</span>
              </div>
            </div>

            <div v-if="m.options && m.options.length" class="chips">
              <button v-for="o in m.options" :key="o.value" class="chip" @click="send(o.value)">
                {{ o.label }}
              </button>
            </div>
            <div v-if="m.nav" class="nav-row">
              <router-link :to="m.nav.path" class="nav-btn">{{ m.nav.label }} →</router-link>
            </div>
            <div v-if="m.retryText" class="chips">
              <button class="chip" @click="send(m.retryText)">重试</button>
              <button class="chip" @click="newChat">新开对话</button>
            </div>
          </div>
        </div>

        <!-- 引导面板：新对话开始时展示分类入口 -->
        <div v-if="showGuide" class="guide">
          <div class="guide-head">
            <div class="guide-hero">👋 你好，我是<b>城市管道体检助手</b></div>
            <p>点下面的分类直接开始，或直接打字告诉我你想做什么</p>
          </div>
          <div class="guide-grid">
            <div v-for="g in GUIDE" :key="g.group" class="guide-card">
              <div class="guide-card-hd">
                <span class="guide-icon"><component :is="g.icon" /></span>
                <span class="guide-title">{{ g.group }}</span>
              </div>
              <div class="guide-items">
                <button v-for="i in g.items" :key="i.say" class="guide-item" @click="send(i.say)">
                  <span class="guide-item-label">{{ i.label }}</span>
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="busy" class="typing"><i /><i /><i /><span>助手正在处理</span></div>
      </div>

      <div class="composer">
        <input
          v-model="input" class="p-input grow"
          placeholder="说「生成项目报告」「播报报告」「我的待办」，或「开始填报」"
          @keyup.enter="send()"
        />
        <button class="p-btn" :class="{ primary: listening }" @click="mic">
          {{ listening ? '听着…' : '🎤 语音' }}
        </button>
        <button class="p-btn primary" :disabled="busy" @click="send()">发送</button>
      </div>
    </div>

    <!-- 任务卡 -->
    <aside class="p-card card">
      <div class="p-card-hd"><h2>当前任务</h2></div>
      <div class="p-card-bd">
        <div class="task-summary">
          <div class="task-summary-top">
            <span class="task-kicker">当前工作</span>
            <span class="task-status" :class="{ active: card?.total && card?.progress < 100, complete: card?.progress >= 100 }">
              {{ card?.progress >= 100 ? '已完成' : card?.total ? '进行中' : '待开始' }}
            </span>
          </div>
          <strong>{{ card?.segment || '尚未选择管段' }}</strong>
          <span class="task-step">{{ card?.stepLabel || '开始填报后显示任务进度' }}</span>
        </div>

        <div class="task-context">
          <div class="task-context-item">
            <span>项目</span>
            <b :title="card?.project || ''">{{ card?.project || '尚未选择' }}</b>
          </div>
          <div class="task-context-item">
            <span>批次</span>
            <b :title="card?.batch || ''">{{ card?.batch || '尚未选择' }}</b>
          </div>
        </div>

        <div v-if="card?.total" class="task-progress">
          <div class="task-progress-head">
            <div><span class="task-progress-title">总体进度</span><span class="task-progress-step">本管段细项完成情况</span></div>
            <strong>{{ card?.progress || 0 }}<small>%</small></strong>
          </div>
          <div
            class="task-progress-track" :class="{ complete: (card?.progress || 0) >= 100 }"
            role="progressbar" aria-label="填报进度" :aria-valuenow="card?.progress || 0"
            aria-valuemin="0" aria-valuemax="100"
          >
            <i :style="{ width: `${Math.min(100, Math.max(0, card?.progress || 0))}%` }" />
          </div>
          <div class="task-progress-foot">
            <span>已完成 <b>{{ card?.done || 0 }}</b> 项</span>
            <span>剩余 <b>{{ Math.max((card?.total || 0) - (card?.done || 0), 0) }}</b> 项</span>
          </div>
        </div>
        <div v-else class="progress-empty">
          <span class="progress-empty-icon">＋</span>
          <span>开始填报后，任务进度会显示在这里</span>
        </div>

        <div v-if="card?.currentItem" class="task-current">
          <div class="task-current-head">
            <span>正在填写</span>
            <span v-if="card?.weight != null" class="task-weight">权重 {{ card.weight }}%</span>
          </div>
          <strong>{{ card.currentItem }}</strong>
          <div class="task-current-foot">
            <span>{{ card.dimension || '当前细项' }}</span>
            <span v-if="card?.currentIndex && card?.total">{{ card.currentIndex }} / {{ card.total }}</span>
          </div>
        </div>
        <div v-else class="task-current idle">
          <div class="task-current-head"><span>当前阶段</span></div>
          <strong>{{ card?.stepLabel || '尚未开始' }}</strong>
          <div class="task-current-foot"><span>完成任务后，评分结果会显示在此</span></div>
        </div>

        <div v-if="card?.score != null" class="result">
          <div class="score" :style="{ color: lvlColor(card.level) }">{{ card.score }}</div>
          <div class="lvl">{{ card.level }} 级</div>
          <div v-if="card.veto" class="veto">命中一票否决 · 强制更换</div>
        </div>

        <div class="task-note">
          <span class="task-note-mark">i</span>
          <span>选择档位或直接描述现场情况，助手会继续引导填报。</span>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.pane > .p-card-hd { flex-wrap: wrap; row-gap: 6px; }
.pane > .p-card-hd h2 { white-space: nowrap; }
.project-switch { max-width: 200px; height: 28px; padding: 0 8px; border: 1px solid #dfe7ea; border-radius: 6px; color: #334d59; font: inherit; font-size: 12px; background: #fff; outline: none; cursor: pointer; }
.project-switch:focus { border-color: #5b9bd8; }
.chat {
  display: grid; grid-template-columns: minmax(190px, 232px) minmax(0, 1fr) minmax(250px, 300px);
  gap: 12px; height: calc(100vh - 56px - 40px); min-width: 0;
}

/* 历史 */
.history { display: flex; flex-direction: column; min-height: 0; }
.his-list { flex: 1; overflow-y: auto; padding: 8px; }
.his-item { padding: 9px 10px; border-radius: 7px; cursor: pointer; margin-bottom: 4px; }
.his-item:hover { background: #f7fafd; }
.his-item.on { background: var(--c-brand-soft); box-shadow: inset 3px 0 0 var(--c-brand-2); }
.his-top { display: flex; align-items: center; gap: 6px; }
.his-title { font-size: 12.5px; font-weight: 600; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.del { border: 0; background: transparent; color: var(--c-ink-3); cursor: pointer; font-size: 14px; line-height: 1; padding: 0 2px; }
.del:hover { color: var(--c-bad); }
.del:disabled { cursor: wait; opacity: .55; }
.session-error { color: var(--c-bad); font-size: 11px; padding: 5px 8px; }
.his-meta { font-size: 10.5px; color: var(--c-ink-3); margin-top: 3px; }

/* 对话 */
.pane { display: flex; flex-direction: column; min-height: 0; }
.stream { flex: 1; overflow-y: auto; padding: 16px 18px; }
.msg { display: flex; gap: 10px; margin-bottom: 18px; }
.msg.user { flex-direction: row-reverse; }
.who {
  width: 30px; height: 30px; border-radius: 50%; flex: 0 0 auto;
  display: flex; align-items: center; justify-content: center;
  font-size: 12.5px; font-weight: 700; color: #fff;
  background: linear-gradient(135deg, #58a6df, #2f6fb0);
  box-shadow: 0 2px 6px rgba(47, 111, 176, .26);
}
.msg.user .who {
  background: linear-gradient(135deg, #b0bcc8, #8794a3);
  box-shadow: 0 2px 6px rgba(110, 130, 150, .2);
}
.body { max-width: min(660px, 80%); }
.bubble {
  background: #fff; border: 1px solid var(--c-line); border-radius: 12px;
  padding: 11px 14px; font-size: 13px; line-height: 1.7; white-space: pre-wrap;
  box-shadow: 0 1px 4px rgba(27, 55, 87, .06);
}
.msg.user .bubble { background: var(--c-brand-soft); border-color: #cfe1f5; }
.markdown { white-space: normal; padding: 12px 15px; }
.markdown :deep(p) { margin: 0 0 8px; }
.markdown :deep(p:last-child) { margin-bottom: 0; }
.markdown :deep(h1), .markdown :deep(h2), .markdown :deep(h3) {
  color: var(--c-brand); line-height: 1.4; margin: 3px 0 8px; font-weight: 700;
}
.markdown :deep(h1) { font-size: 16px; }
.markdown :deep(h2) { font-size: 14.5px; }
.markdown :deep(h3) { font-size: 13.5px; }
.markdown :deep(h2), .markdown :deep(h3) {
  padding-left: 9px; border-left: 3px solid #8bb9e5;
}
.markdown :deep(ul), .markdown :deep(ol) { margin: 5px 0 9px; padding-left: 21px; }
.markdown :deep(li) { padding-left: 2px; margin: 2px 0; }
.markdown :deep(li::marker) { color: var(--c-brand-3); }
.markdown :deep(strong) { color: #233f5c; font-weight: 700; }
.markdown :deep(code) {
  border: 1px solid #e6ebf1; background: #f3f6f9; color: #37546f;
  border-radius: 4px; padding: 1px 5px; font: 12px Consolas, monospace;
}
.markdown :deep(blockquote) {
  margin: 7px 0; padding: 5px 10px; color: var(--c-ink-2);
  border-left: 3px solid var(--c-brand-3); background: #f6f9fc;
}
.markdown :deep(hr) { border: 0; border-top: 1px solid var(--c-line); margin: 9px 0; }
.md-table-wrap { max-width: 100%; margin: 8px 0 10px; overflow-x: auto; border: 1px solid #e6edf4; border-radius: 8px; }
.markdown :deep(table) { width: 100%; border-collapse: collapse; font-size: 11.5px; }
.markdown :deep(th), .markdown :deep(td) { padding: 7px 9px; text-align: left; border-bottom: 1px solid #e9eef4; }
.markdown :deep(th) { color: #355a7e; background: #f2f7fc; font-weight: 700; white-space: nowrap; }
.markdown :deep(tr:last-child td) { border-bottom: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 8px; }
.chip {
  border: 1px solid #bcd3ea; background: #fff; color: #1d4d80;
  font-size: 12px; font-family: inherit; padding: 5px 10px; border-radius: 14px; cursor: pointer;
}
.chip:hover { background: var(--c-brand-soft); border-color: #8db8e0; }
.nav-row { margin-top: 8px; }
.nav-btn {
  display: inline-flex; align-items: center; gap: 4px;
  border: 1px solid #2f6fb3; background: #2f6fb3; color: #fff;
  border-radius: 8px; padding: 6px 12px; font-size: 12px; cursor: pointer;
  text-decoration: none; font-weight: 600;
}
.nav-btn:hover { background: #245f9f; }
.typing { display: flex; align-items: center; gap: 4px; color: var(--c-ink-3); font-size: 12px; padding-left: 40px; }
.typing i { width: 5px; height: 5px; border-radius: 50%; background: #9ab3c9; animation: typing-bounce 1.2s infinite ease-in-out; }
.typing i:nth-child(2) { animation-delay: .15s; }
.typing i:nth-child(3) { animation-delay: .3s; }
.typing span { margin-left: 4px; }
@keyframes typing-bounce { 0%, 60%, 100% { transform: translateY(0); opacity: .5; } 30% { transform: translateY(-4px); opacity: 1; } }

/* 引导面板 */
.guide { margin: 2px 0 10px; }
.guide-head { margin-bottom: 13px; }
.guide-hero { font-size: 16px; font-weight: 700; color: #233f5c; letter-spacing: .2px; }
.guide-hero b { color: var(--c-brand); }
.guide-head p { margin: 5px 0 0; font-size: 12.5px; color: var(--c-ink-3); }
.guide-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.guide-card {
  border: 1px solid #e2ebf4; border-radius: 12px; background: #fff; padding: 11px 12px 12px;
  box-shadow: 0 2px 8px rgba(27, 55, 87, .05); transition: border-color .14s, box-shadow .14s, transform .14s;
}
.guide-card:hover { border-color: #c6ddf2; box-shadow: 0 7px 18px rgba(27, 55, 87, .08); transform: translateY(-1px); }
.guide-card-hd { display: flex; align-items: center; gap: 8px; margin-bottom: 9px; }
.guide-icon {
  flex: 0 0 28px; width: 28px; height: 28px; display: grid; place-items: center;
  border-radius: 8px; background: var(--c-brand-soft); color: var(--c-brand); font-size: 16px;
}
.guide-icon :deep(svg) { width: 1em; height: 1em; }
.guide-title { font-size: 13px; font-weight: 700; color: var(--c-brand); letter-spacing: .3px; }
.guide-items { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.guide-item {
  display: flex; align-items: center; text-align: left;
  border: 1px solid #eef2f7; background: #fafcfe; border-radius: 8px;
  padding: 7px 10px; cursor: pointer; font-family: inherit; font-size: 12px; color: #334d59;
  transition: background .12s, border-color .12s, color .12s;
}
.guide-item:hover { background: var(--c-brand-soft); border-color: #b9d4ee; color: #1d4d80; }
.guide-item-label { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* 报告卡片 */
.report {
  --report-accent: var(--c-brand-2);
  margin-top: 9px; border: 1px solid #dce6f1; border-radius: 12px; overflow: hidden;
  background: linear-gradient(145deg, #fff 0%, #f8fbff 100%);
  box-shadow: 0 5px 16px rgba(27, 55, 87, .07);
}
.report-IV { --report-accent: var(--c-ok); }
.report-III { --report-accent: var(--c-warn); }
.report-II { --report-accent: var(--c-mid); }
.report-I { --report-accent: var(--c-bad); }
.rp-hd {
  display: flex; align-items: center; gap: 9px; padding: 11px 13px;
  background: linear-gradient(110deg, color-mix(in srgb, var(--report-accent) 10%, white), #fff);
  border-bottom: 1px solid #edf1f6;
}
.rp-icon {
  width: 30px; height: 30px; display: grid; place-items: center; border-radius: 9px;
  color: var(--report-accent); background: color-mix(in srgb, var(--report-accent) 13%, white);
  font-weight: 800; font-size: 14px;
}
.rp-title { display: grid; gap: 2px; }
.rp-kind { font-size: 12.5px; font-weight: 700; color: var(--c-brand); }
.rp-no { font-size: 10px; color: var(--c-ink-3); letter-spacing: .2px; }
.rp-overview { display: grid; grid-template-columns: 132px 1fr; gap: 12px; padding: 13px; }
.rp-scorebox {
  display: flex; flex-direction: column; align-items: flex-start; justify-content: center;
  padding: 9px 12px; border-radius: 9px; background: #fff; border: 1px solid #edf1f6;
}
.rp-label { font-size: 10.5px; color: var(--c-ink-3); }
.rp-score { margin-top: 3px; font-size: 31px; font-weight: 800; line-height: 1; font-variant-numeric: tabular-nums; }
.rp-score small { font-size: 11px; font-weight: 600; margin-left: 3px; }
.rp-level { margin-top: 6px; border-radius: 20px; padding: 3px 8px; font-size: 10.5px; font-weight: 700; background: #eef3f8; color: var(--c-ink-2); }
.rp-level.IV { background: var(--c-ok-soft); color: var(--c-ok); }
.rp-level.III { background: var(--c-warn-soft); color: #96790f; }
.rp-level.II { background: var(--c-mid-soft); color: #b5591e; }
.rp-level.I { background: var(--c-bad-soft); color: var(--c-bad); }
.rp-kpis { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.rp-kpis > div { display: flex; flex-direction: column; justify-content: center; padding: 7px 9px; border: 1px solid #edf1f6; border-radius: 8px; background: rgba(255,255,255,.82); }
.rp-kpis b { font-size: 15px; font-variant-numeric: tabular-nums; }
.rp-kpis span { margin-top: 1px; font-size: 10px; color: var(--c-ink-3); }
.bad { color: var(--c-bad); }
.rp-completion { padding: 0 13px 10px; }
.rp-completion > div:first-child { display: flex; justify-content: space-between; color: var(--c-ink-2); font-size: 10.5px; margin-bottom: 5px; }
.rp-completion b { color: var(--report-accent); }
.rp-track { height: 6px; border-radius: 8px; background: #e9eef4; overflow: hidden; }
.rp-track i { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, color-mix(in srgb, var(--report-accent) 70%, white), var(--report-accent)); }
.rp-veto { display: flex; gap: 8px; margin: 0 13px 10px; padding: 8px 10px; border-radius: 8px; color: #a73330; background: #fff0ef; font-size: 10.5px; line-height: 1.5; }
.rp-veto b { flex: 0 0 auto; }
.rp-issues { padding: 0 13px 11px; color: var(--c-ink-2); font-size: 11px; }
.rp-issues-title { margin-bottom: 5px; color: var(--c-ink-3); font-size: 10px; font-weight: 700; letter-spacing: .5px; }
.rp-issue { display: flex; justify-content: space-between; gap: 10px; padding: 5px 8px; border-radius: 6px; background: #fff; margin-top: 4px; }
.rp-issue-name { min-width: 0; }
.rp-issue-score { flex: 0 0 auto; font-weight: 700; color: var(--report-accent); }
.rp-ft { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 9px 13px; border-top: 1px solid #edf1f6; background: rgba(255,255,255,.7); }
.rp-ft .muted { flex: 1; min-width: 120px; font-size: 10px; color: var(--c-ink-3); }
.spacer { flex: 1; }

/* 比对卡片 */
.compare { margin-top: 8px; border: 1px solid var(--c-line); border-radius: 10px; overflow: hidden; background: #fcfdfe; }
.cmp-hd { display: flex; align-items: center; gap: 8px; padding: 8px 12px; font-size: 12px; font-weight: 600; background: #f6f9fc; }
.cmp-label { padding: 2px 6px; border-radius: 10px; color: #47749d; background: #eaf3fc; font-size: 10px; font-weight: 600; }
.cmp-sum { display: flex; gap: 16px; padding: 10px 12px; font-size: 12px; color: var(--c-ink-2); }
.up { color: var(--c-brand-2); font-weight: 600; }
.down { color: var(--c-bad); font-weight: 600; }

.composer { display: flex; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--c-line); }
.grow { flex: 1; }

/* 任务卡 */
.card { height: 100%; }
.muted { color: var(--c-ink-3); font-size: 11.5px; }
.task-summary {
  position: relative; overflow: hidden; margin-bottom: 10px; padding: 14px;
  border: 1px solid #dfeaf5; border-radius: 12px;
  background: radial-gradient(circle at 100% 0, rgba(113,169,220,.2), transparent 42%),
    linear-gradient(145deg, #f8fbff, #edf5fd);
}
.task-summary::after {
  content: ""; position: absolute; right: -17px; bottom: -34px; width: 92px; height: 92px;
  border: 1px solid rgba(81,140,196,.12); border-radius: 50%;
  box-shadow: 0 0 0 12px rgba(81,140,196,.04), 0 0 0 24px rgba(81,140,196,.03);
}
.task-summary-top { position: relative; z-index: 1; display: flex; align-items: center; justify-content: space-between; margin-bottom: 11px; }
.task-kicker { color: #64809c; font-size: 10px; font-weight: 700; letter-spacing: .8px; }
.task-status { padding: 3px 8px; border-radius: 20px; color: #74869a; background: #e9eef3; font-size: 10px; font-weight: 700; }
.task-status.active { color: #1c6b4d; background: #e0f4eb; }
.task-status.complete { color: #245f9f; background: #e1eefb; }
.task-summary > strong { position: relative; z-index: 1; display: block; color: #203d5b; font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
.task-step { position: relative; z-index: 1; display: block; margin-top: 4px; color: #72859a; font-size: 10.5px; }
.task-context { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; margin-bottom: 10px; }
.task-context-item { min-width: 0; padding: 8px 9px; border: 1px solid #edf1f5; border-radius: 8px; background: #fff; }
.task-context-item > span { display: block; margin-bottom: 4px; color: var(--c-ink-3); font-size: 9.5px; }
.task-context-item > b { display: block; overflow: hidden; color: #344e67; font-size: 10.5px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.task-progress {
  margin: 0 0 10px; padding: 13px 12px 11px; border: 1px solid #e7edf4;
  border-radius: 11px; background: linear-gradient(145deg, #fbfdff, #f3f8fd);
}
.task-progress-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.task-progress-head > div { display: grid; gap: 3px; }
.task-progress-title { color: var(--c-ink); font-size: 12px; font-weight: 700; }
.task-progress-step { color: var(--c-ink-3); font-size: 10px; }
.task-progress-head > strong { color: var(--c-brand-2); font-size: 22px; line-height: 1; font-variant-numeric: tabular-nums; }
.task-progress-head > strong small { margin-left: 2px; font-size: 11px; }
.task-progress-track { height: 10px; padding: 2px; border-radius: 9px; background: #e5ecf4; box-shadow: inset 0 1px 2px rgba(24,52,80,.08); }
.task-progress-track > i {
  position: relative; display: block; height: 100%; min-width: 0; border-radius: inherit;
  background: linear-gradient(90deg, #66a8ed, #337fc9 68%, #245f9f);
  box-shadow: 0 1px 5px rgba(47,111,179,.34); transition: width .45s cubic-bezier(.2,.8,.2,1);
}
.task-progress-track > i::after {
  content: ""; position: absolute; inset: 0; border-radius: inherit;
  background: linear-gradient(110deg, transparent 25%, rgba(255,255,255,.4) 50%, transparent 75%);
}
.task-progress-track.complete > i { background: linear-gradient(90deg, #54bf9b, #23916d); box-shadow: 0 1px 6px rgba(35,145,109,.3); }
.task-progress-foot { display: flex; justify-content: space-between; margin-top: 8px; color: var(--c-ink-3); font-size: 10px; }
.task-progress-foot b { color: var(--c-ink-2); font-variant-numeric: tabular-nums; }
.progress-empty { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; padding: 11px 10px; border: 1px dashed #dce5ef; border-radius: 9px; color: var(--c-ink-3); font-size: 10.5px; background: #fafcff; }
.progress-empty-icon { display: grid; flex: 0 0 22px; width: 22px; height: 22px; place-items: center; border-radius: 7px; color: var(--c-brand-2); background: var(--c-brand-soft); font-size: 16px; }
.task-current { padding: 11px 12px; border: 1px solid #e5edf5; border-radius: 10px; background: #fff; }
.task-current.idle { background: #fafbfd; }
.task-current-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 7px; color: var(--c-ink-3); font-size: 10px; }
.task-weight { padding: 3px 7px; border-radius: 20px; color: #3a6f9f; background: #edf5fc; font-weight: 600; }
.task-current > strong { display: block; color: #2b4864; font-size: 12px; line-height: 1.55; overflow-wrap: anywhere; }
.task-current-foot { display: flex; justify-content: space-between; gap: 8px; margin-top: 6px; color: #8292a3; font-size: 10px; }
.task-current-foot span:first-child { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.result { margin-top: 14px; padding-top: 12px; border-top: 1px dashed var(--c-line); text-align: center; }
.score { font-size: 34px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.lvl { font-size: 12px; color: var(--c-ink-2); margin-top: 3px; }
.veto { margin-top: 8px; background: var(--c-bad-soft); color: var(--c-bad); font-size: 11.5px; padding: 6px 8px; border-radius: 6px; }
.task-note { display: flex; align-items: flex-start; gap: 7px; margin-top: 11px; padding: 9px 2px 0; color: var(--c-ink-3); font-size: 10px; line-height: 1.6; }
.task-note-mark { display: grid; flex: 0 0 15px; width: 15px; height: 15px; place-items: center; border: 1px solid #cbd9e7; border-radius: 50%; color: #7890a8; font: 700 9px Georgia, serif; }
@media (max-width: 760px) {
  .rp-overview { grid-template-columns: 1fr; }
  .rp-scorebox { align-items: center; }
}
@media (max-width: 1180px) {
  .chat {
    grid-template-columns: minmax(164px, 190px) minmax(0, 1fr);
    grid-template-rows: minmax(0, 1fr) auto;
  }
  .history { grid-column: 1; grid-row: 1 / span 2; }
  .pane { grid-column: 2; grid-row: 1; }
  .pane > .p-card-hd { gap: 6px; padding: 10px; }
  .pane > .p-card-hd .p-tag { display: none; }
  .pane > .p-card-hd h2 { white-space: nowrap; }
  .pane > .p-card-hd .p-btn { padding: 0 7px; }
  .card { grid-column: 2; grid-row: 2; height: auto; }
  .card > .p-card-hd { display: none; }
  .card > .p-card-bd {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: stretch; gap: 8px; padding: 9px;
  }
  .card .task-summary, .card .task-context, .card .task-progress,
  .card .progress-empty, .card .task-current, .card .result, .card .task-note { grid-column: 1 / -1; margin: 0; }
  .card .task-progress { padding: 8px 10px; }
  .card .task-note { display: none; }
  .stream { padding: 12px; }
  .body { max-width: 100%; }
}
@media (max-width: 720px) {
  .chat {
    grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(300px, 1fr) auto auto;
    height: auto; min-height: calc(100vh - 56px - 40px);
  }
  .pane { grid-column: 1; grid-row: 1; min-height: 55vh; }
  .history { grid-column: 1; grid-row: 2; max-height: 190px; }
  .card { grid-column: 1; grid-row: 3; }
  .card > .p-card-bd { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .guide-grid { grid-template-columns: 1fr; }
}
</style>
