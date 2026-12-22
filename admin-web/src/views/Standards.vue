<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, CATEGORIES } from '../api/client'

const versions = ref([])
const loading = ref(true)
const error = ref('')
const statusNames = { ENABLED: '当前生效', DRAFT: '草稿', ARCHIVED: '历史版本', DISABLED: '已停用' }

const byCategory = computed(() =>
  CATEGORIES.map((c) => {
    const all = versions.value.filter((x) => x.category === c.code)
    const current = all.find((x) => x.status === 'ENABLED') || all[0] || null
    return { ...c, version: current, versions: all }
  })
)

onMounted(async () => {
  try {
    versions.value = await api.categories()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="p-loading">加载中…</div>
  <div v-else-if="error" class="p-card p-empty">{{ error }}</div>

  <template v-else>
    <div class="note p-card">
      <div class="p-card-bd note-bd">
        <strong>体检标准是评分的唯一依据。</strong>
        一个版本 = 一套完整标准（维度 / 细项 / 权重 / 4·3·2·1 判定线 / 一票否决 / 降级规则）。
        批次一经引用即锁定，不允许修改；新版本发布后，历史批次仍按原版本追溯。
      </div>
    </div>

    <div class="p-grid c2" style="margin-top: 14px">
      <div
        v-for="c in byCategory" :key="c.code"
        class="cat p-card" :class="{ empty: !c.version || c.version.pending }"
      >
        <div class="cat-hd">
          <div>
            <div class="cat-name">{{ c.name }}</div>
            <div class="cat-code">{{ c.code }}</div>
          </div>
          <span class="p-tag" :class="c.version?.pending ? 'mute' : 'due'">
            {{ c.version?.pending ? '细项待完善' : (statusNames[c.version?.status] || '已就绪') }}
          </span>
        </div>

        <div class="cat-stats" v-if="c.version">
          <div><b>{{ c.version.dimCount }}</b><span>维度</span></div>
          <div><b>{{ c.version.itemCount }}</b><span>细项</span></div>
          <div><b>{{ c.version.versionNo }}</b><span>版本</span></div>
          <div><b>{{ c.version.effectiveDate || '—' }}</b><span>生效</span></div>
        </div>

        <div class="cat-foot">
          <span class="muted">{{ c.versions.length }} 个完整版本 · 新版本从现有版本复制为草稿</span>
          <span class="go">查看版本 →</span>
        </div>
        <div v-if="c.versions.length" class="version-list">
          <router-link v-for="version in c.versions" :key="version.id"
            :to="`/standards/${version.id}`" class="version-row">
            <span><b>{{ version.versionNo }}</b> · {{ version.versionName }}</span>
            <span class="p-tag" :class="version.status === 'ENABLED' ? 'due' : 'mute'">
              {{ statusNames[version.status] || version.status }}{{ version.locked ? ' · 已锁定' : '' }}
            </span>
          </router-link>
        </div>
      </div>
    </div>
  </template>
</template>

<style scoped>
.note-bd { font-size: 12.5px; color: var(--c-ink-2); line-height: 1.75; }
.note-bd strong { color: var(--c-ink); }

.cat { display: block; padding: 16px; color: inherit; transition: box-shadow .15s, transform .15s; }
.cat:hover { box-shadow: var(--shadow-lg); transform: translateY(-1px); }
.cat.empty { opacity: .82; }

.cat-hd { display: flex; align-items: flex-start; gap: 10px; }
.cat-name { font-size: 15px; font-weight: 700; }
.cat-code { font-size: 11px; color: var(--c-ink-3); letter-spacing: .5px; margin-top: 2px; }

.cat-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 14px 0 12px; }
.cat-stats > div { background: #fafbfd; border: 1px solid var(--c-line); border-radius: var(--radius-sm); padding: 8px 10px; }
.cat-stats b { display: block; font-size: 15px; font-variant-numeric: tabular-nums; }
.cat-stats span { font-size: 11px; color: var(--c-ink-3); }

.cat-foot { display: flex; align-items: center; gap: 10px; font-size: 12px; }
.version-list { display: grid; gap: 6px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--c-line); }
.version-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; color: var(--c-ink-2); font-size: 12px; text-decoration: none; }
.version-row:hover { color: var(--c-brand-2); }
.version-row b { color: var(--c-ink); }
.muted { color: var(--c-ink-3); }
.go { margin-left: auto; color: var(--c-brand-2); font-weight: 600; }
</style>
