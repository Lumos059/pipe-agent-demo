<script setup>
defineProps({
  label: { type: String, required: true },
  value: { type: [String, Number], default: '—' },
  unit: { type: String, default: '' },
  hint: { type: String, default: '' },
  tone: { type: String, default: '' } // '' | 'bad' | 'warn' | 'ok'
})
</script>

<template>
  <div class="stat p-card" :class="tone">
    <div class="stat-label">{{ label }}</div>
    <div class="stat-value">
      {{ value }}<small v-if="unit">{{ unit }}</small>
    </div>
    <div v-if="hint" class="stat-hint">{{ hint }}</div>
  </div>
</template>

<style scoped>
.stat { padding: 14px 16px; }
.stat-label { font-size: 12px; color: var(--c-ink-3); margin-bottom: 6px; }
.stat-value {
  font-size: 26px; font-weight: 700; line-height: 1.15;
  font-variant-numeric: tabular-nums; letter-spacing: -.5px;
}
.stat-value small { font-size: 12px; font-weight: 500; color: var(--c-ink-3); margin-left: 3px; }
.stat-hint { font-size: 11.5px; color: var(--c-ink-3); margin-top: 5px; }
.stat.bad .stat-value { color: var(--c-bad); }
.stat.warn .stat-value { color: var(--c-mid); }
.stat.ok .stat-value { color: var(--c-brand-2); }
.stat.bad { border-color: #f3d2d0; background: linear-gradient(180deg, #fff, #fdf7f7); }
</style>
