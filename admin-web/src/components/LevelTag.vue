<script setup>
import { computed } from 'vue'
import { LEVELS } from '../api/client'

const props = defineProps({
  code: { type: String, default: '' },
  showName: { type: Boolean, default: true }
})

const meta = computed(() => LEVELS[props.code] || null)
</script>

<template>
  <span v-if="meta" class="p-tag" :class="meta.code">
    {{ meta.code }}<template v-if="showName"> · {{ meta.name }}</template>
  </span>
  <span v-else class="p-tag mute">待评</span>
</template>
