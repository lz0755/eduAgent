import type { RouteRecordRaw } from 'vue-router'

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'home', meta: { title: '我的课程' }, component: () => import('./shell/HomeView.vue') },
  { path: '/:pathMatch(.*)*', name: 'missing', component: { render: () => null } }
]
