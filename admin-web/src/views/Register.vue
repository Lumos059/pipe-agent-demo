<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { auth } from '../api/client'

const router = useRouter()
const name = ref('')
const phone = ref('')
const password = ref('')
const confirm = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  if (loading.value) return
  error.value = ''
  const n = name.value.trim()
  const p = phone.value.trim()
  if (!n) { error.value = '请输入姓名'; return }
  if (!/^\d{11}$/.test(p)) { error.value = '手机号需为 11 位数字'; return }
  if (password.value.length < 6) { error.value = '密码至少 6 位'; return }
  if (password.value !== confirm.value) { error.value = '两次输入的密码不一致'; return }
  loading.value = true
  try {
    const d = await auth.register(n, p, password.value)
    auth.save(d.token, d.user)
    router.replace('/')
  } catch (e) {
    error.value = e.message || '注册失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (auth.token()) router.replace('/')
})
</script>

<template>
  <div class="register">
    <div class="card">
      <div class="brand">
        <span class="logo">管</span>
        <span class="name">管道体检平台</span>
      </div>
      <h1>注册账号</h1>
      <p class="sub">注册后即可查看项目总览与报告（默认只读权限）</p>

      <label class="field">
        <span>姓名</span>
        <input v-model="name" type="text" placeholder="你的姓名" @keyup.enter="submit" />
      </label>
      <label class="field">
        <span>手机号</span>
        <input v-model="phone" type="text" inputmode="numeric" placeholder="11 位手机号" @keyup.enter="submit" />
      </label>
      <label class="field">
        <span>密码</span>
        <input v-model="password" type="password" placeholder="至少 6 位" @keyup.enter="submit" />
      </label>
      <label class="field">
        <span>确认密码</span>
        <input v-model="confirm" type="password" placeholder="再次输入密码" @keyup.enter="submit" />
      </label>

      <div v-if="error" class="err">{{ error }}</div>

      <button class="submit" :disabled="loading" @click="submit">
        {{ loading ? '注册中…' : '注 册' }}
      </button>

      <div class="back">已有账号？<router-link to="/login">去登录</router-link></div>
    </div>
  </div>
</template>

<style scoped>
.register {
  min-height: 100vh; display: grid; place-items: center;
  background: radial-gradient(1000px 500px at 20% 0%, #1e4a78 0%, #12263c 55%, #0c1a2a 100%);
  padding: 24px;
}
.card {
  width: 100%; max-width: 380px; padding: 34px 36px 30px;
  background: #fff; border-radius: 14px; box-shadow: 0 20px 60px rgba(10,26,42,.4);
}
.brand { display: flex; align-items: center; gap: 9px; margin-bottom: 22px; }
.logo {
  width: 30px; height: 30px; border-radius: 8px; display: grid; place-items: center;
  background: linear-gradient(135deg, #4c8fd4, #2f6fb3); color: #fff; font-weight: 700; font-size: 14px;
}
.name { font-size: 13.5px; font-weight: 600; color: #22364a; letter-spacing: .5px; }
h1 { font-size: 24px; margin: 0 0 6px; font-weight: 700; letter-spacing: 1px; color: #1b2a3a; }
.sub { font-size: 12.5px; color: #84919c; margin: 0 0 24px; }
.field { display: block; margin-bottom: 16px; }
.field span { display: block; font-size: 12.5px; color: #4a5a6a; margin-bottom: 7px; }
.field input {
  width: 100%; height: 42px; padding: 0 13px; font-size: 14px; font-family: inherit;
  border: 1px solid #dfe6ee; border-radius: 9px; background: #fff; color: #1b2a3a; outline: none;
  transition: border-color .15s, box-shadow .15s;
}
.field input:focus { border-color: #5b9bd8; box-shadow: 0 0 0 4px rgba(91,155,216,.14); }
.err { background: #fdeaea; color: #b23b38; border: 1px solid #f3d2d0; border-radius: 8px; padding: 9px 12px; font-size: 12.5px; margin-bottom: 14px; }
.submit {
  width: 100%; height: 44px; border: 0; border-radius: 9px; cursor: pointer; font-size: 15px;
  font-family: inherit; letter-spacing: 4px; color: #fff;
  background: linear-gradient(135deg, #2f6fb3, #1e3a5f); transition: transform .12s;
}
.submit:hover { transform: translateY(-1px); }
.submit:disabled { opacity: .6; cursor: default; transform: none; }
.back { margin-top: 18px; text-align: center; font-size: 13px; color: #84919c; }
.back a { color: #2f6fb3; text-decoration: none; font-weight: 600; }
</style>
