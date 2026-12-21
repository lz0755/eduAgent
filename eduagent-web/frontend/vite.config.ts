import { readdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'
import { randomUUID } from 'node:crypto'
import { defineConfig, type Plugin, type ProxyOptions } from 'vite'
import vue from '@vitejs/plugin-vue'

export const apiPattern = '^/api(?=/|[?]|$)'
export const apiProxy: Record<string, ProxyOptions> = {
  [apiPattern]: {
    target: 'http://127.0.0.1:8000',
    changeOrigin: false,
    rewrite(path) {
      const url = path.replace(new RegExp(apiPattern), '')
      return url.startsWith('?') ? '/' + url : url || '/'
    }
  }
}

async function mockServer(): Promise<Plugin> {
  const root = resolve('mocks')
  const paths = readdirSync(root, { recursive: true, encoding: 'utf8' })
    .filter(p => /^p\d+[/\\][\w-]+\.ts$/.test(p)).sort()
  const modules = await Promise.all(paths.map(p => import(pathToFileURL(resolve(root, p)).href)))
  return {
    name: 'development-fixtures',
    config: () => ({ define: { __DEMO_CHOICES__: JSON.stringify(modules.flatMap(m => m.choices ?? [])) } }),
    configureServer(server) {
      for (const module of modules) server.middlewares.use(module.middleware())
      server.middlewares.use((req, res, next) => {
        if (!new RegExp(apiPattern).test(req.url ?? '')) return next()
        const trace_id = 'unhandled-' + randomUUID()
        res.writeHead(501, { 'Content-Type': 'application/json', 'X-Trace-Id': trace_id })
        res.end(JSON.stringify({ code: 'UNREGISTERED_REQUEST', retryable: false, trace_id }))
      })
    }
  }
}

// 资源缺失时禁止 SPA 把入口 HTML 当成 JS 或 CSS 返回。
const assetGuard: Plugin = {
  name: 'asset-not-found',
  configurePreviewServer(server) {
    server.middlewares.use('/assets', (req, _res, next) => {
      req.headers.accept = 'application/octet-stream'
      next()
    })
  }
}

const productionGuard: Plugin = {
  name: 'production-module-check',
  apply: 'build',
  generateBundle() {
    for (const file of this.getModuleIds()) {
      if (/\/(mocks|tests|contracts)\//.test(file.replaceAll('\\', '/'))) this.error('开发文件进入静态构建')
    }
  }
}

export default defineConfig(async ({ command, mode, isPreview }) => {
  const mock = mode === 'mock'
  if (mock && (command !== 'serve' || isPreview)) throw Error('模拟样例只允许在开发服务器运行')
  if (command === 'serve' && !isPreview && !mock && mode !== 'api') throw Error('请选择 dev:mock 或 dev:api')
  const site = { host: '127.0.0.1', port: 5173, strictPort: true }
  const joint = mode === 'api' && process.env.P0_E2E_MODE === 'api' && process.env.P0_JOINT_DIR
  const proxy = joint ? { [apiPattern]: { ...apiProxy[apiPattern], target: 'http://127.0.0.1:18000' } } : apiProxy
  return {
    plugins: [vue(), assetGuard, productionGuard, ...(mock ? [await mockServer()] : [])],
    define: mock ? {} : { __DEMO_CHOICES__: '[]' },
    server: { ...site, proxy: mock ? undefined : proxy, headers: { 'X-EduAgent-Mode': mode } },
    preview: { ...site, proxy: apiProxy }
  }
})
