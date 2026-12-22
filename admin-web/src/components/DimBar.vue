<script setup>
import { computed } from 'vue'

const props = defineProps({
  name: { type: String, required: true },
  weight: { type: Number, default: 0 },
  score: { type: Number, default: null }, // 0~100
  showWeight: { type: Boolean, default: true }
})

const color = computed(() => {
  const s = props.score
  if (s == null) return 'var(--c-ink-3)'
  if (s >= 90) return 'var(--c-ok)'
  if (s >= 80) return 'var(--c-warn)'
  if (s >= 70) return 'var(--c-mid)'
  return 'var(--c-bad)'
})
</script>

<template>
  <div class="dim">
    <div class="dim-hd">
      <span class="dim-name">{{ name }}</span>
      <span v-if="showWeight" class="dim-w">权重 {{ weight }}%</span>
      <span class="dim-v" :style="{ color }">{{ score == null ? '—' : score }}</span>
    </div>
    <div class="dim-track">
      <i :style="{ width: (score == null ? 0 : Math.min(100, score)) + '%', background: color }" />
    </div>
  </div>
</template>

<style scoped>
.dim + .dim { margin-top: 11px; }
.dim-hd { display: flex; align-items: baseline; gap: 8px; margin-bottom: 4px; }
.dim-name { font-size: 12.5px; color: var(--c-ink-2); }
.dim-w { font-size: 11px; color: var(--c-ink-3); }
.dim-v { margin-left: auto; font-size: 12.5px; font-weight: 700; font-variant-numeric: tabular-nums; }
.dim-track { height: 7px; border-radius: 4px; background: #eef2f7; overflow: hidden; }
.dim-track > i { display: block; height: 100%; border-radius: 4px; transition: width .4s ease; }
</style>
