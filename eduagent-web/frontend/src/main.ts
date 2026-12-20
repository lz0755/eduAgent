import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { routes } from './routes'
import './shell/style.css'

const router = createRouter({ history: createWebHistory(), routes })
router.afterEach(to => {
  document.title = String(to.meta.title ?? '页面未找到') + ' · EduAgent'
})
const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
