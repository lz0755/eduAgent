<script setup lang="ts">
import { onErrorCaptured, ref } from 'vue'
import { useSession } from './shell/session'

const broken = ref(false)
const session = useSession()
onErrorCaptured(() => {
  session.hide()
  broken.value = true
  return false
})
</script>

<template>
  <main v-if="broken" class="center">
    <h1>页面加载失败</h1>
    <a href="/">重新打开工作台</a>
  </main>
  <main v-else-if="$route.name === 'missing'" class="center">
    <h1>页面未找到</h1>
    <RouterLink to="/">返回首页</RouterLink>
  </main>
  <RouterView v-else />
</template>
