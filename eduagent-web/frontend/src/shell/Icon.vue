<script setup lang="ts">
const paths = {
  logo: 'M2 9 12 4l10 5-10 5L2 9Zm4 2v6q6 5 12 0v-6M22 9v7',
  book: 'M12 6C9 4 6 4 2 4v14c4 0 7 0 10 2 3-2 6-2 10-2V4c-4 0-7 0-10 2v14',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  back: 'M20 12H4l7 7m-7-7 7-7',
  check: 'm5 12 5 5L20 7',
  shield: 'M12 2C8 5 5 5 4 5v6q0 7 8 11 8-4 8-11V5q-4 0-8-3Zm-4 10 3 3 5-6',
  menu: 'M3 6h18M3 12h18M3 18h18',
  exit: 'M10 4H4v16h6m0-8h11m-5-5 5 5-5 5',
  close: 'm6 6 12 12m-12 0L18 6',
  refresh: 'M20 9a8 8 0 1 0 0 6m0-11v5h-5',
  layers: 'M2 7l10-5 10 5-10 5zm0 5 10 5 10-5M2 17l10 5 10-5',
  alert: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 7v6m0 3v.1',
  down: 'm6 9 6 6 6-6',
  database: 'M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6m-16 6a8 3 0 0 0 16 0'
}
defineProps<{ name: keyof typeof paths | 'learner' | 'teacher' }>()
</script>

<template>
  <svg v-if="name === 'learner' || name === 'teacher'" viewBox="0 0 72 72" aria-hidden="true" class="portrait">
    <circle cx="36" cy="36" r="36" :fill="name === 'learner' ? '#cbf2e7' : '#e0e8fc'"/>
    <clipPath :id="'head-' + name"><circle cx="36" cy="36" r="36"/></clipPath>
    <g :clip-path="'url(#head-' + name + ')'">
      <path v-if="name === 'teacher'" d="M16 53C22 35 9 10 36 10s17 26 22 43q-18 7-42 0" fill="#1c324e"/>
      <path d="M9 76q3-25 27-24t27 24" :fill="name === 'learner' ? '#169989' : '#637cbe'"/>
      <path d="M30 45v9l6 6 6-6v-9" fill="#f3a77d"/>
      <path d="M22 31q-8-1-3 8l4 1c4 15 22 15 26 0l4-1q5-9-3-8C52 6 19 7 22 31Z" fill="#ffd2aa"/>
      <path v-if="name === 'learner'" d="M21 35Q10 15 27 14C33 6 47 14 52 10q0 4-2 6 9 4 0 19l-4-11q-9 7-16 5l3-5q-8 1-12 11" fill="#1b344a"/>
      <path v-else d="M20 33q-1-21 16-20 14-1 16 19-11-2-16-12-4 10-16 13" fill="#1c324e"/>
      <g fill="#20334a"><circle cx="29" cy="35" r="1.5"/><circle cx="43" cy="35" r="1.5"/></g>
      <path d="M32 42q4 4 8 0" fill="none" stroke="#b15d4d" stroke-width="1.6" stroke-linecap="round"/>
      <path v-if="name === 'teacher'" d="M24 35a5 4 0 1 0 10 0 5 4 0 1 0-10 0m14 0a5 4 0 1 0 10 0 5 4 0 1 0-10 0m-4 0h4" fill="none" stroke="#1c324e" stroke-width="1.5"/>
      <path d="m30 52 6 7 6-7 5 2-5 10-6-4-6 4-5-10z" fill="#fff"/>
    </g>
  </svg>
  <svg v-else aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">
    <path :d="paths[name]" />
  </svg>
</template>
