<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { auth } from '../api/client'

const router = useRouter()
const route = useRoute()

const phone = ref('13800000002')
const password = ref('123456')
const loading = ref(false)
const error = ref('')

async function quickLogin() {
  phone.value = '13800000001'
  password.value = '123456'
  await submit()
}

async function submit() {
  if (loading.value) return
  error.value = ''
  if (!phone.value.trim() || !password.value) {
    error.value = '请输入手机号和密码'
    return
  }
  loading.value = true
  try {
    const d = await auth.login(phone.value.trim(), password.value)
    auth.save(d.token, d.user)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(target)
  } catch (e) {
    error.value = e.message || '登录失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (auth.token()) router.replace('/')
})
</script>

<template>
  <div class="login">
    <!-- 左：品牌区 -->
    <aside class="brand">
      <div class="brand-inner">
        <div class="mark">
          <span class="logo">管</span>
          <span class="name">管道体检平台</span>
        </div>

        <h1>
          城市管道体检<br />
          <em>一眼看清哪根该换</em>
        </h1>
        <p class="lead">
          五类管道 · 一套标准 · 自动评分 · 报告可追溯
        </p>

        <ul class="points">
          <li><b>标准即规则</b><span>维度权重、4·3·2·1 判定线、一票否决，全部可配置、可追溯</span></li>
          <li><b>录入即出分</b><span>逐项选档，提交立刻算综合分与四级结论</span></li>
          <li><b>说话即办事</b><span>内置智能体：一句话生成报告、播报结论、按标准答疑</span></li>
        </ul>

        <div class="foot">Demo v1.3 · 数据仅用于演示</div>
      </div>
      <div class="glow g1" />
      <div class="glow g2" />
    </aside>

    <!-- 右：表单区 -->
    <main class="panel">
      <div class="form">
        <h2>登录</h2>
        <p class="sub">使用手机号 + 密码进入工作台</p>

        <label class="field">
          <span>手机号</span>
          <input v-model="phone" type="text" inputmode="numeric" placeholder="11 位手机号"
                 autocomplete="username" @keyup.enter="submit" />
        </label>

        <label class="field">
          <span>密码</span>
          <input v-model="password" type="password" placeholder="至少 6 位"
                 autocomplete="current-password" @keyup.enter="submit" />
        </label>

        <div v-if="error" class="err">{{ error }}</div>

        <button class="submit" :disabled="loading" @click="submit">
          {{ loading ? '登录中…' : '登 录' }}
        </button>

        <button class="quick" :disabled="loading" @click="quickLogin">
          一键进入演示系统
        </button>

        <div class="register-link">还没有账号？<router-link to="/register">立即注册</router-link></div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.login { display: grid; grid-template-columns: 1.05fr 1fr; height: 100vh; overflow: hidden; }

/* ---------------- 左侧品牌 ---------------- */
.brand {
  position: relative; overflow: hidden; color: #fff;
  background: radial-gradient(1200px 600px at 10% 0%, #1e4a78 0%, #12263c 45%, #0c1a2a 100%);
  display: flex; align-items: center;
}
.brand::after {
  content: ''; position: absolute; inset: 0;
  background-image: linear-gradient(rgba(255,255,255,.045) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(255,255,255,.045) 1px, transparent 1px);
  background-size: 44px 44px;
  mask-image: radial-gradient(circle at 30% 40%, #000 0%, transparent 78%);
  pointer-events: none;
}
.brand-inner { position: relative; z-index: 2; padding: 0 64px; max-width: 560px; }

.mark { display: flex; align-items: center; gap: 10px; margin-bottom: 46px; }
.logo {
  width: 34px; height: 34px; border-radius: 9px; display: grid; place-items: center;
  background: linear-gradient(135deg, #4c8fd4, #2f6fb3); font-weight: 700; font-size: 15px;
  box-shadow: 0 6px 18px rgba(47,111,179,.45);
}
.name { font-size: 14px; letter-spacing: 1.5px; color: rgba(255,255,255,.86); }

.brand h1 {
  font-size: 40px; line-height: 1.28; margin: 0 0 16px; font-weight: 700; letter-spacing: -.5px;
}
.brand h1 em { font-style: normal; color: #7fb4e6; }
.lead { font-size: 14px; color: rgba(255,255,255,.62); margin: 0 0 40px; letter-spacing: .5px; }

.points { list-style: none; padding: 0; margin: 0 0 52px; }
.points li { display: flex; gap: 12px; margin-bottom: 20px; }
.points li::before {
  content: ''; flex: 0 0 6px; width: 6px; height: 6px; margin-top: 8px;
  border-radius: 50%; background: #4c8fd4; box-shadow: 0 0 0 4px rgba(76,143,212,.16);
}
.points b { display: block; font-size: 13.5px; font-weight: 600; margin-bottom: 3px; }
.points span { font-size: 12.5px; color: rgba(255,255,255,.55); line-height: 1.6; }

.foot { font-size: 11.5px; color: rgba(255,255,255,.32); letter-spacing: .5px; }

.glow { position: absolute; border-radius: 50%; filter: blur(70px); opacity: .5; z-index: 1; }
.g1 { width: 420px; height: 420px; right: -140px; top: -120px; background: #1c6bb8; }
.g2 { width: 360px; height: 360px; left: -120px; bottom: -140px; background: #2f6fb3; opacity: .3; }

/* ---------------- 右侧表单 ---------------- */
.panel { display: grid; place-items: center; background: #f7f9fc; }
.form { width: 100%; max-width: 360px; padding: 0 8px; }
.form h2 { font-size: 26px; margin: 0 0 6px; font-weight: 700; letter-spacing: 1px; }
.sub { font-size: 13px; color: var(--c-ink-3); margin: 0 0 30px; }

.field { display: block; margin-bottom: 18px; }
.field span { display: block; font-size: 12.5px; color: var(--c-ink-2); margin-bottom: 7px; }
.field input {
  width: 100%; height: 44px; padding: 0 14px; font-size: 14px; font-family: inherit;
  border: 1px solid #dfe6ee; border-radius: 9px; background: #fff; color: var(--c-ink);
  outline: none; transition: border-color .15s, box-shadow .15s;
}
.field input:focus { border-color: #5b9bd8; box-shadow: 0 0 0 4px rgba(91,155,216,.14); }

.err {
  background: #fdeaea; color: #b23b38; border: 1px solid #f3d2d0;
  border-radius: 8px; padding: 9px 12px; font-size: 12.5px; margin-bottom: 14px;
}

.submit {
  width: 100%; height: 46px; border: 0; border-radius: 9px; cursor: pointer;
  font-size: 15px; font-family: inherit; letter-spacing: 4px; color: #fff;
  background: linear-gradient(135deg, #2f6fb3, #1e3a5f);
  box-shadow: 0 8px 20px rgba(30,58,95,.24); transition: transform .12s, box-shadow .12s;
}
.submit:hover { transform: translateY(-1px); box-shadow: 0 10px 24px rgba(30,58,95,.3); }
.submit:disabled { opacity: .6; cursor: default; transform: none; }

.quick {
  width: 100%; height: 42px; margin-top: 10px; border: 1px solid #b9cee4; border-radius: 9px;
  cursor: pointer; font-size: 13px; font-family: inherit; color: #2f6fb3; background: #eef5fd;
  transition: background .14s, border-color .14s;
}
.quick:hover { background: #e2eefb; border-color: #5b9bd8; }
.quick:disabled { opacity: .6; cursor: default; }

.register-link { margin-top: 22px; text-align: center; font-size: 13px; color: var(--c-ink-3); }
.register-link a { color: #2f6fb3; text-decoration: none; font-weight: 600; }

@media (max-width: 980px) {
  .login { grid-template-columns: 1fr; }
  .brand { display: none; }
}
</style>
