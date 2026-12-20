import { defineConfig } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const command = process.argv.slice(2).join(' ')
const matches = (name: string) => command.includes('--project=' + name)
  || command.includes('--project ' + name) || command.includes(name + '.spec.ts')
  || process.env.npm_lifecycle_event === 'test:e2e:' + name
const selected = ['api', 'mock'].filter(matches)
const mode = selected[0] ?? process.env.P0_E2E_MODE
if (selected.length > 1 || (mode !== 'mock' && mode !== 'api')) throw Error('请明确选择 --project=mock 或 --project=api')
process.env.P0_E2E_MODE = mode
const baseURL = 'http://127.0.0.1:5173'
const id = process.env.P0_E2E_RUN ??= mode + '-' + new Date().toISOString().replace(/[:.]/g, '-') + '-' + randomUUID().slice(0, 6)
if (!/^(mock|api)-[\w.-]+$/.test(id) || !id.startsWith(mode + '-')) throw Error('无效运行号')
export default defineConfig({
  testDir: 'tests/e2e',
  projects: [{ name: mode, testMatch: '**/' + mode + '.spec.ts' }],
  webServer: { command: 'npm run dev:' + mode, url: baseURL, reuseExistingServer: false, timeout: 30000 },
  use: { baseURL, browserName: 'chromium', locale: 'zh-CN', timezoneId: 'Asia/Shanghai',
    serviceWorkers: 'block', trace: 'off', screenshot: 'off', video: 'off', actionTimeout: 5000 },
  timeout: 20000,
  retries: 0,
  workers: mode === 'api' ? 1 : 2,
  outputDir: 'test-results/' + id,
  preserveOutput: 'never',
  reporter: [['line'], ['./tests/e2e/p0/report.ts', { id, mode }]]
})
