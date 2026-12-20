<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useSession } from './session'
import { keyOf, labelOf, roleText, type Membership } from './types'
import Icon from './Icon.vue'

const s = useSession()
const navigation = useRouter().getRoutes().filter(route => route.meta.title)
const drawer = ref<HTMLDialogElement>()
const opener = ref<HTMLButtonElement>()
const heading = ref<HTMLElement>()
const error = ref<HTMLElement>()
const titles = computed(() => new Map(s.topics.map(t => [t.topic_id, t.title])))
const displayName = computed(() => __DEMO_CHOICES__.find(d => d.id === s.user?.account_id)?.name ?? s.user?.account_id)
const members = computed(() => s.user?.memberships ?? [])
const collisions = computed(() => {
  const seen = new Set<string>()
  const duplicate = new Set<string>()
  for (const member of members.value) {
    const label = labelOf(member)
    if (seen.has(label)) duplicate.add(label)
    seen.add(label)
  }
  return duplicate
})
function suffix(member: Membership) {
  return collisions.value.has(labelOf(member)) ? ' · ' + member.course_id + ' / ' + member.class_id : ''
}
const announcement = computed(() => {
  const member = s.active
  if (!member) return ''
  const course = labelOf(member) + suffix(member)
  if (s.load === 'loading') return course + '，正在读取知识点…'
  if (s.load === 'done') return course + (s.topics.length
    ? '，已加载 ' + s.topics.length + ' 个知识点' : '，这个班级还没有知识点。')
  return ''
})
function change(event: Event) {
  const key = (event.target as HTMLSelectElement).value
  const member = members.value.find(m => keyOf(m) === key)
  if (member) void s.select(member)
}
let navigating = false
function drawerClosed() {
  if (navigating) heading.value?.focus()
  else opener.value?.focus()
  navigating = false
}
function showList() {
  navigating = !!drawer.value?.open
  if (navigating) drawer.value?.close()
  s.clearCourse()
  void nextTick(() => heading.value?.focus())
}
onMounted(() => heading.value?.focus())
watch([() => s.load, () => s.active], async ([state]) => {
  await nextTick()
  if (state === 'failed') error.value?.focus()
  else if (state === 'loading') heading.value?.focus()
})
</script>

<template>
  <div class="workspace">
    <aside>
      <div class="brand"><span><Icon name="logo" /></span>EduAgent</div>
      <nav aria-label="工作台">
        <button v-for="item in navigation" :key="item.path" aria-current="page" @click="showList">
          <Icon name="book" />{{ item.meta.title }}
        </button>
      </nav>
      <button class="exit" @click="s.logout"><Icon name="exit" />退出登录</button>
    </aside>
    <dialog ref="drawer" aria-label="工作台导航" @close="drawerClosed">
      <button class="icon-button" autofocus aria-label="关闭导航" @click="drawer?.close()"><Icon name="close" /></button>
      <nav aria-label="工作台">
        <button v-for="item in navigation" :key="item.path" aria-current="page" @click="showList">
          <Icon name="book" />{{ item.meta.title }}
        </button>
      </nav>
      <button class="exit" @click="s.logout"><Icon name="exit" />退出登录</button>
    </dialog>
    <header class="bar">
      <button class="icon-button mobile" ref="opener" aria-label="打开导航" aria-haspopup="dialog"
        @click="drawer?.showModal()"><Icon name="menu" /></button>
      <span class="desktop">教学工作台</span>
      <span class="actor">
        <strong v-if="s.active">{{ roleText[s.active.role] }}</strong>
        <span>{{ displayName }}</span>
      </span>
    </header>
    <main class="content">
      <div class="switch-row" v-if="s.active">
        <button class="back" @click="showList"><Icon name="back" />返回课程</button>
        <label>
          <select aria-label="切换课程和班级" :value="keyOf(s.active)" @change="change">
            <option v-for="m in members" :key="keyOf(m)" :value="keyOf(m)">{{ labelOf(m) }}{{ suffix(m) }}</option>
          </select>
          <Icon name="down" />
        </label>
      </div>
      <h1 tabindex="-1" ref="heading">{{ s.active ? (s.active.course_name ?? s.active.course_id) : '我的课程' }}</h1>
      <p role="status" class="sr-only" aria-live="polite" aria-atomic="true">{{ announcement }}</p>
      <template v-if="!s.active">
        <p v-if="!members.length" role="status" class="empty">当前账号暂无可选课程，请联系任课教师确认班级。</p>
        <template v-else>
          <p class="subtitle">请选择课程和班级，查看对应的知识点。</p>
          <div class="courses">
            <button v-for="m in members" :key="keyOf(m)" class="course" @click="s.select(m)">
              <span class="course-cover">
                <Icon name="book" /><span>{{ roleText[m.role] }}</span>
                <Icon name="layers" />
              </span>
              <strong>{{ m.course_name ?? m.course_id }}</strong>
              <span class="course-meta">{{ m.class_name ?? m.class_id }}{{ suffix(m) }}<Icon name="arrow" /></span>
            </button>
          </div>
        </template>
      </template>
      <template v-else>
        <p class="subtitle">{{ s.active.class_name ?? s.active.class_id }} · {{ roleText[s.active.role] }}{{ suffix(s.active) }}</p>
        <section class="topics" :aria-busy="s.load === 'loading'">
          <h2><Icon name="layers" />课程知识点</h2>
          <p class="empty" v-if="s.load === 'loading'">正在读取知识点…</p>
          <div v-else-if="s.load === 'failed'" class="error">
            <p ref="error" tabindex="-1" role="alert">{{ s.issue?.message }}<slot /></p>
            <p v-if="s.issue?.retryable === false">请返回课程列表核对选择。</p>
            <button v-else class="retry" @click="s.select(s.active)"><Icon name="refresh" />重新加载</button>
          </div>
          <p v-else-if="!s.topics.length" class="empty">这个班级还没有知识点。</p>
          <template v-else>
            <ol>
              <li v-for="(topic, i) in s.topics" :key="topic.topic_id">
                <span>{{ String(i + 1).padStart(2, '0') }}</span>
                <div><h3>{{ topic.title }}</h3>
                  <p>{{ topic.prerequisites.length ? '前置知识 · ' + topic.prerequisites.map(id => titles.get(id)).join('、') : '无前置知识要求' }}</p>
                </div>
              </li>
            </ol>
          </template>
        </section>
      </template>
    </main>
  </div>
</template>
