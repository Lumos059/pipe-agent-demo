<script setup>
import { computed } from 'vue'
import { LEVELS } from '../api/client'

const props = defineProps({
  score: { type: Number, default: null },
  level: { type: String, default: '' },
  size: { type: Number, default: 132 }
})

const R = 52
const C = 2 * Math.PI * R

const pct = computed(() => (props.score == null ? 0 : Math.max(0, Math.min(100, props.score)) / 100))
const dash = computed(() => `${(pct.value * C).toFixed(1)} ${C.toFixed(1)}`)
const color = computed(() => (LEVELS[props.level] || {}).color || 'var(--c-ink-3)')
const name = computed(() => (LEVELS[props.level] || {}).name || '无法判定')
</script>

<template>
  <div class="ring" :style="{ width: size + 'px' }">
    <svg :width="size" :height="size" viewBox="0 0 132 132">
      <circle cx="66" cy="66" :r="R" fill="none" stroke="#eef2f7" stroke-width="11" />
      <circle
        cx="66" cy="66" :r="R" fill="none" :stroke="color" stroke-width="11"
        stroke-linecap="round" :stroke-dasharray="dash" transform="rotate(-90 66 66)"
      />
    </svg>
    <div class="ring-center">
      <div class="ring-num" :style="{ color }">{{ score == null ? '—' : score }}</div>
      <div class="ring-lvl">{{ level ? level + ' 级' : '未评' }}</div>
    </div>
    <div class="ring-name">{{ name }}</div>
  </div>
</template>

<style scoped>
.ring { position: relative; display: flex; flex-direction: column; align-items: center; }
.ring svg { display: block; }
.ring-center {
  position: absolute; top: 0; left: 0; width: 132px; height: 132px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
}
.ring-num { font-size: 30px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.ring-lvl { font-size: 11.5px; color: var(--c-ink-3); margin-top: 4px; }
.ring-name { margin-top: 6px; font-size: 12.5px; font-weight: 600; color: var(--c-ink-2); }
</style>
