<script setup>
defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '' },
  width: { type: String, default: '520px' }
})
const emit = defineEmits(['update:modelValue'])
function close() {
  emit('update:modelValue', false)
}
</script>

<template>
  <teleport to="body">
    <transition name="fade">
      <div v-if="modelValue" class="mask" @click.self="close">
        <div class="dialog" :style="{ width }">
          <div class="hd">
            <h3>{{ title }}</h3>
            <button class="x" @click="close">×</button>
          </div>
          <div class="bd"><slot /></div>
          <div class="ft"><slot name="footer" /></div>
        </div>
      </div>
    </transition>
  </teleport>
</template>

<style scoped>
.mask {
  position: fixed; inset: 0; z-index: 1000;
  background: rgba(16, 28, 44, .42); backdrop-filter: blur(2px);
  display: grid; place-items: center; padding: 24px;
}
.dialog {
  background: #fff; border-radius: 14px; max-width: 100%;
  box-shadow: 0 24px 60px rgba(16, 24, 40, .28);
  display: flex; flex-direction: column; overflow: hidden;
}
.hd { display: flex; align-items: center; padding: 16px 20px; border-bottom: 1px solid #eef2f7; }
.hd h3 { margin: 0; font-size: 15px; font-weight: 700; }
.x {
  margin-left: auto; border: 0; background: transparent; font-size: 20px; line-height: 1;
  color: #8a99a8; cursor: pointer; padding: 0 2px;
}
.x:hover { color: #1b2a3a; }
.bd { padding: 18px 20px; max-height: 64vh; overflow-y: auto; }
.ft {
  display: flex; justify-content: flex-end; gap: 8px;
  padding: 12px 20px; border-top: 1px solid #eef2f7; background: #fbfcfe;
}
.fade-enter-active, .fade-leave-active { transition: opacity .16s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
