<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useSession } from './session'
import { roleText } from './types'
import Icon from './Icon.vue'

const session = useSession()
const choices = __DEMO_CHOICES__
const account = ref(choices[0]?.id ?? '')
const field = ref<HTMLInputElement>()
const error = ref('')
const notice = ref<HTMLElement>()
const heading = ref<HTMLElement>()
watch(() => session.phase, async phase => {
  if (phase === 'guest' && !session.issue) {
    await nextTick()
    heading.value?.focus()
  }
}, { immediate: true })
watch(() => session.issue, async issue => {
  if (issue) {
    await nextTick()
    if (session.phase === 'guest' && field.value) field.value.focus()
    else notice.value?.focus()
  }
}, { immediate: true })
function submit() {
  if (!account.value.trim()) {
    error.value = '请输入演示账号。'
    field.value?.focus()
    return
  }
  error.value = ''
  void session.login(account.value.trim())
}
</script>

<template>
  <main class="entry">
    <section class="art" aria-label="EduAgent 智能教学平台">
      <div class="brand"><span><Icon name="logo" /></span>EduAgent<small>智能教学平台</small></div>
      <svg class="campus" viewBox="0 0 600 520" aria-hidden="true">
        <defs>
          <linearGradient id="sky" x2="0" y2="1">
            <stop stop-color="#57dbcb" stop-opacity=".5"/><stop offset="1" stop-color="#70ffe0" stop-opacity="0"/>
          </linearGradient>
          <linearGradient id="paper" x2="1" y2=".2">
            <stop stop-color="#effff2"/><stop offset=".76" stop-color="#c1f9e6"/><stop offset="1" stop-color="#75cec7"/>
          </linearGradient>
          <linearGradient id="leaf" x2="0" y2="1">
            <stop stop-color="#81efd1"/><stop offset="1" stop-color="#219590"/>
          </linearGradient>
          <g id="tree">
            <path d="M0-100Q-50-17 0-15 50-17 0-100" fill="url(#leaf)"/>
            <path d="M0-70V0m0-48 11-12M0-32l-13-15" stroke="#126c73" stroke-width="3" fill="none"/>
          </g>
          <g id="window">
            <path d="M0 0v-24a7 7 0 0 1 14 0V0" fill="#145a6d"/>
            <path d="M7-30V0M0-20h14" stroke="#67bdb6" stroke-width="2"/>
          </g>
          <g id="wing">
            <path d="M0 0h107v105H0" fill="#85d4c7"/>
            <path d="m-9 0 20-24h96V0" fill="#1a727d"/>
            <path d="M-4 0h111M0 52h107" stroke="#d2ffea" stroke-width="6"/>
            <g v-for="i in 4" :key="i" :transform="'translate(' + (i*23-12) + ' 43)'">
              <use href="#window"/><use href="#window" y="50"/>
            </g>
          </g>
          <path id="star" d="M0-10Q1-1 9 0 1 1 0 10-1 1-9 0-1-1 0-10" fill="#a2ffe1"/>
        </defs>
        <circle cx="300" cy="271" r="201" fill="url(#sky)"/>
        <circle cx="300" cy="271" r="220" stroke="#9fffe5" fill="none" opacity=".16" stroke-dasharray="3 8"/>
        <circle cx="397" cy="150" r="46" fill="#fff2bf"/>
        <g fill="#9fffe5">
          <circle v-for="i in 44" :key="i" :cx="i*131%540+30" :cy="i*i*83%293+28" :r="i%3*.6+.5" opacity=".65"/>
        </g>
        <use href="#star" x="109" y="144"/><use href="#star" x="435" y="64"/>
        <use href="#star" x="508" y="195"/><use href="#star" x="72" y="304"/>
        <path d="M55 296q85-136 194-19 149-127 294 17v59H55" fill="#19787d" opacity=".65"/>
        <path d="M38 233q82-70 134-87c51-18 51 34 21 30s-34-52 58-99" fill="none" stroke="#aff4de" stroke-width="2" stroke-dasharray="5 7"/>
        <path d="m209 68 90-24-36 65-13-25z" fill="#e3ffed"/>
        <path d="m250 84 49-40-60 34-2 24z" fill="#51ccba"/>
        <path d="m237 102 16-12-3-6z" fill="#199892"/>
        <path d="M110 170h48m-34-9h61m256 47h86m-52-10h33" stroke="#b5f8df" stroke-width="3" opacity=".6" stroke-linecap="round"/>
        <path d="M37 382q139-54 263 30 124-84 263-30l8 26q-112-16-252 69h-38Q141 392 29 408Z" fill="#147d82"/>
        <path d="M32 396q125-35 268 57 143-92 268-57" stroke="#54d4be" fill="none" stroke-width="6"/>
        <path d="M44 357q145-48 256 41 111-89 256-41l4 33q-117-22-260 65Q157 368 40 390Z" fill="#77cfc2"/>
        <path d="M46 380q130-28 254 61 124-89 254-61" stroke="#d4fff0" fill="none" stroke-width="3"/>
        <path d="M53 342q145-38 247 48v49Q175 340 44 370Z" fill="url(#paper)"/>
        <path d="M547 342q-145-38-247 48v49q125-99 256-69Z" fill="#d8ffec"/>
        <path d="M79 343q100-51 221-18 121-33 221 18-96-10-221 57-111-63-221-57" fill="#4cb7a7"/>
        <use href="#wing" x="135" y="236"/>
        <use href="#wing" transform="translate(465 236) scale(-1 1)"/>
        <path d="M276 185v-46l24-22 24 22v46" fill="#c9fbe1"/>
        <path d="M269 141l31-42 31 42Z" fill="#22717a"/>
        <path d="M300 103V66" stroke="#adffe3" stroke-width="3"/>
        <path d="M302 66q11-5 31 3l-11 7 11 8q-13-6-31-2" fill="#ffbe75"/>
        <path d="M215 216h170v125H215Z" fill="#216876"/>
        <path d="M283 340v-48a17 17 0 0 1 34 0v48Z" fill="#103a51"/>
        <path d="M300 276v64m-16-44h32" stroke="#4aa19f" stroke-width="3"/>
        <g v-for="x in [219,248,335,364]" :key="x" :transform="'translate(' + x + ' 226)'">
          <path d="M0 0h17v111H0" fill="#d5fae4"/>
          <path d="M11 0h6v111h-6" fill="#78cbbd"/>
          <path d="M-4 8h25M-4 108h25" stroke="#f6ffe7" stroke-width="7"/>
        </g>
        <path d="M203 215l97-64 97 64v11H203" fill="#c8ffe2"/>
        <path d="m213 212 87-53 87 53Z" fill="#399695"/>
        <path d="m196 215 104-67 104 67" stroke="#66d2be" stroke-width="9" fill="none"/>
        <circle cx="300" cy="191" r="16" fill="#ffedb9"/>
        <path d="M300 180v11l8 4" stroke="#184958" stroke-width="3" fill="none"/>
        <path d="M208 341h184m-191 9h198m-205 9h212" stroke="#b8f1d2" stroke-width="8"/>
        <path d="M270 363h60l-30 31" fill="#b8f1d2"/>
        <use href="#tree" transform="translate(123 348) scale(1.2)"/>
        <use href="#tree" transform="translate(161 354) scale(.8)"/>
        <use href="#tree" transform="translate(456 350) scale(1.3)"/>
        <use href="#tree" transform="translate(495 344) scale(.9)"/>
        <path d="M423 395l51-15 3 58-27-8-20 23Z" fill="#ffb56a"/>
        <use href="#star" x="536" y="447"/><use href="#star" x="116" y="432"/>
      </svg>
    </section>

    <section class="access">
      <form class="login" @submit.prevent="submit" novalidate>
        <template v-if="session.phase === 'blocked'">
          <h1>需要重新核验会话</h1>
          <p ref="notice" tabindex="-1" role="alert" class="error">
            {{ session.issue?.message }} <slot />
          </p>
          <button type="button" class="primary" @click="session.recheck"><Icon name="refresh" />重新核验</button>
        </template>
        <template v-else-if="session.phase === 'guest' || session.phase === 'signingIn'">
          <h1 ref="heading" tabindex="-1">欢迎回来</h1>
          <p>{{ choices.length ? '选择演示身份，进入教学工作台。' : '使用本地演示账号登录教学工作台。' }}</p>
          <fieldset v-if="choices.length" :disabled="session.phase === 'signingIn'">
            <legend>选择身份</legend>
            <label v-for="choice in choices" :key="choice.id" class="person">
              <input v-model="account" type="radio" name="account" :value="choice.id" />
              <Icon :name="choice.role" />
              <strong>{{ roleText[choice.role] }}</strong>
              <span>{{ choice.name }}</span>
              <i><Icon v-if="account === choice.id" name="check" /></i>
            </label>
          </fieldset>
          <label v-else class="field">演示账号
            <input ref="field" v-model="account" autocomplete="off" placeholder="输入本地演示账号"
              :aria-invalid="!!error || !!session.issue" :aria-describedby="error || session.issue ? 'login-error' : undefined"
              :disabled="session.phase === 'signingIn'" @input="error = ''" />
          </label>
          <p v-if="error || session.issue" id="login-error" ref="notice" role="alert" tabindex="-1" class="error">
            {{ error || session.issue?.message }} <slot v-if="!error" />
          </p>
          <button class="primary" type="submit" :disabled="session.phase === 'signingIn'">
            {{ session.phase === 'signingIn' ? '正在登录…' : '进入工作台' }} <Icon name="arrow" />
          </button>
          <small v-if="choices.length"><Icon name="shield" />仅使用本地虚构数据</small>
        </template>
        <h1 v-else role="status">{{ session.phase === 'signingOut' ? '正在退出…' : '正在核验会话…' }}</h1>
      </form>
    </section>
  </main>
</template>
