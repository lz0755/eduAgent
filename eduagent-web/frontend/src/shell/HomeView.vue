<script setup lang="ts">
import { defineAsyncComponent, onMounted, onUnmounted } from 'vue'
import CoursePicker from './CoursePicker.vue'
import { useSession } from './session'

const session = useSession()
const LoginView = import.meta.env.DEV ? defineAsyncComponent(() => import('./LoginView.vue')) : null
const simulation = import.meta.env.DEV && import.meta.env.MODE === 'mock' ? '模拟模式' : ''
let disconnect: (() => void) | undefined

function cover() { session.hide() }
function verify() {
  if (document.hidden) cover()
  else void session.restore()
}
function restored(event: PageTransitionEvent) {
  if (event.persisted) verify()
}
onMounted(() => {
  void session.restore()
  document.addEventListener('visibilitychange', verify)
  window.addEventListener('pagehide', cover)
  window.addEventListener('pageshow', restored)
  window.addEventListener('popstate', verify)
  disconnect = session.synchronize(verify)
})
onUnmounted(() => {
  document.removeEventListener('visibilitychange', verify)
  window.removeEventListener('pagehide', cover)
  window.removeEventListener('pageshow', restored)
  window.removeEventListener('popstate', verify)
  disconnect?.()
  session.hide()
})
</script>

<template>
  <div v-if="simulation" class="simulation">{{ simulation }}</div>
  <main v-if="!LoginView && session.phase !== 'ready'" class="center">
    <h1>EduAgent · 教学工作台</h1>
    <p v-if="session.issue" role="alert">
      {{ session.issue.message }}
      <small v-if="session.issue.trace">追踪号 {{ session.issue.trace }}</small>
      <small v-else-if="session.issue.operation">无服务端追踪号，本地操作号 {{ session.issue.operation }}</small>
    </p>
    <p v-else-if="session.phase === 'guest'">请先通过学校的登录入口建立会话。</p>
    <p v-else role="status">正在核验会话…</p>
    <button v-if="session.phase === 'guest' || session.phase === 'blocked'" class="primary" @click="session.restore">重新核验</button>
  </main>
  <component v-else :is="session.phase === 'ready' ? CoursePicker : LoginView">
    <small v-if="session.issue?.trace">追踪号 {{ session.issue.trace }}</small>
    <small v-else-if="session.issue?.operation">无服务端追踪号，本地操作号 {{ session.issue.operation }}</small>
  </component>
</template>
