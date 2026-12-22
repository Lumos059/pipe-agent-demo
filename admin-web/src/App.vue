<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, agent, auth } from './api/client'
import { useProject } from './composables/useProject'

const route = useRoute()
const router = useRouter()
const title = computed(() => route.meta.title || '管理端')
const sub = computed(() => route.meta.sub || '')
const isBlank = computed(() => !!route.meta.blank)

const user = ref(auth.user())
const services = ref({ java: false, agent: false })
const { currentProjectId, currentProjectName, currentBatchId } = useProject()

// 侧边栏「智能体」：有当前项目时，自动带上项目上下文（全局一致）
const agentLink = computed(() => ({
  path: '/chat',
  query: currentProjectId.value
    ? { projectId: currentProjectId.value, batchId: currentBatchId.value, projectName: currentProjectName.value }
    : {}
}))

const NAV = [
  { group: '业务' },
  { to: '/', icon: '◎', label: '总览' },
  { to: '/projects', icon: '▣', label: '项目管理' },
  { to: '/ledger', icon: '▤', label: '管段台账' },
  { to: '/drafts', icon: '▧', label: '暂存草稿' },
  { to: '/compare', icon: '⇄', label: '批次比对' },
  { group: '空间' },
  { to: '/river-3d', icon: '◇', label: '三维河道' },
  { group: '智能' },
  { to: agentLink, icon: '✦', label: '智能体' },
  { group: '配置' },
  { to: '/standards', icon: '◈', label: '体检标准' }
]

function logout() {
  auth.clear()
  user.value = null
  router.replace('/login')
}

watch(() => route.fullPath, () => {
  user.value = auth.user()
})

onMounted(async () => {
  if (isBlank.value) return
  try {
    await api.health()
    services.value.java = true
  } catch {
    services.value.java = false
  }
  try {
    const h = await agent.health()
    services.value.agent = !!h.java
  } catch {
    services.value.agent = false
  }
})
</script>

<template>
  <!-- 登录页：整屏独立布局 -->
  <router-view v-if="isBlank" />

  <div v-else class="l-shell">
    <aside class="l-sidebar">
      <div class="l-brand">
        <span class="mark">管</span>
        <span>管道体检平台</span>
      </div>

      <nav class="l-nav">
        <template v-for="(item, i) in NAV" :key="i">
          <div v-if="item.group" class="l-nav-group">{{ item.group }}</div>
          <router-link v-else :to="item.to">
            <span class="ico">{{ item.icon }}</span>{{ item.label }}
          </router-link>
        </template>
      </nav>
    </aside>

    <div class="l-main">
      <header class="l-topbar">
        <div>
          <h1>{{ title }}</h1>
          <div class="sub">{{ sub }}</div>
        </div>
        <div class="spacer" />
        <span class="p-tag" :class="services.java ? 'due' : 'mute'">
          {{ services.java ? '业务正常' : '业务未连' }}
        </span>
        <span class="p-tag" :class="services.agent ? 'due' : 'mute'">
          {{ services.agent ? '智能体在线' : '智能体离线' }}
        </span>

        <div class="user" v-if="user">
          <span class="avatar">{{ (user.name || '?').slice(0, 1) }}</span>
          <div class="who">
            <b>{{ user.name }}</b>
            <span>{{ user.roleName }}</span>
          </div>
          <button class="logout" title="退出登录" @click="logout">退出</button>
        </div>
      </header>

      <div class="l-content">
        <router-view />
      </div>
    </div>
  </div>
</template>

<style scoped>
.user {
  display: flex; align-items: center; gap: 9px;
  padding-left: 14px; margin-left: 6px; border-left: 1px solid var(--c-line);
}
.avatar {
  width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center;
  background: linear-gradient(135deg, #4c8fd4, #2f6fb3); color: #fff; font-size: 13px; font-weight: 700;
}
.who b { display: block; font-size: 12.5px; line-height: 1.2; }
.who span { font-size: 10.5px; color: var(--c-ink-3); }
.logout {
  border: 1px solid var(--c-line); background: #fff; color: var(--c-ink-2);
  border-radius: 7px; padding: 5px 10px; font-size: 12px; font-family: inherit; cursor: pointer;
}
.logout:hover { border-color: #f0c9c7; color: var(--c-bad); background: #fdf7f7; }
</style>
