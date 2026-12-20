import { defineConfig } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const mode = process.env.npm_lifecycle_event === 'test:e2e:api' ? 'api' : 'mock'
const baseURL = 'http://127.0.0.1:5173'
const id = mode + '-' + new Date().toISOString().replace(/[:.]/g, '-') + '-' + randomUUID().slice(0, 6)
export default defineConfig({
  testDir: 'tests/e2e',
  projects: [{ name: mode, testMatch: '**/' + mode + '.spec.ts' }],
  webServer: { command: 'npm run dev:' + mode, url: baseURL, reuseExistingServer: false, timeout: 30000 },
  use: { baseURL, browserName: 'chromium', locale: 'zh-CN', timezoneId: 'Asia/Shanghai',
    serviceWorkers: 'block', trace: 'off', screenshot: 'off', video: 'off', actionTimeout: 5000 },
  timeout: 20000,
  retries: 0,
  workers: 2,
  outputDir: 'test-results/' + id,
  preserveOutput: 'never',
  reporter: [['line'], ['./tests/e2e/p0/report.ts', { id, mode }]]
})
