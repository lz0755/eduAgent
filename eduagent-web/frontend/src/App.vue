<script setup lang="ts">
import { onErrorCaptured, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useSession } from './shell/session'

const broken = ref(false)
const session = useSession()
const vFocus = { mounted: (el: HTMLElement) => el.focus() }
function failed() {
  session.hide()
  broken.value = true
  return false
}
onErrorCaptured(failed)
const stop = useRouter().onError(failed)
onUnmounted(stop)
</script>

<template>
  <main v-if="broken" class="center">
    <h1 v-focus tabindex="-1">页面加载失败</h1>
    <a href="/">重新打开工作台</a>
  </main>
  <main v-else-if="$route.name === 'missing'" class="center">
    <h1 v-focus tabindex="-1">页面未找到</h1>
    <RouterLink to="/">返回首页</RouterLink>
  </main>
  <RouterView v-else />
</template>
