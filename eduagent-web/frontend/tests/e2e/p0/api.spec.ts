import { createHash } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { test, expect } from '@playwright/test'

// 只连接代理。用真实浏览器和两个独立会话，拒绝在无配对输入时写入。
for (const viewport of [{ width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test.describe(viewport.width + 'x' + viewport.height, () => {
    test.use({ viewport })
    for (const role of ['学员', '教师']) test.describe(role, () => {
      test('实连登录、切班、退出并刷新 → 同名课程按班隔离，注销后服务端拒绝旧会话', async ({ page, browser }, info) => {
        const http: string[] = []
        page.on('response', res => {
          if (new URL(res.url()).pathname.startsWith('/api/')) {
            const trace = res.headers()['x-trace-id'] ?? ''
            http.push([res.request().method(), res.status(), /^[\w.:-]{1,128}$/.test(trace) ? trace : 'no-trace'].join(' '))
          }
        })
        try {
          const handshake = page.waitForResponse(res => new URL(res.url()).pathname === '/api/me')
          const site = await page.goto('/')
          expect(site?.headers()['x-eduagent-mode']).toBe('api')
          await expect(page.getByText('模拟模式')).toHaveCount(0)
          const initial = await handshake
          if (initial.status() >= 500) {
            await expect(page.getByRole('alert')).toBeVisible()
            await expect(page.getByRole('button', { name: '重新核验' })).toBeVisible()
            await expect(page.locator('.course')).toHaveCount(0)
            throw Error('BLOCKED J0-01 本地 API 不可用，未登录或使用替身')
          }
          expect(initial.status()).toBe(401)
          const { SCHEMA_SHA256, CONTRACT_VERSION, BE_SHA, P0_LEARNER, P0_TEACHER, P0_CLASS_A,
            P0_CLASS_B, P0_MARKER_A, P0_MARKER_B } = process.env
          const account = role === '学员' ? P0_LEARNER : P0_TEACHER
          if (!SCHEMA_SHA256 || !CONTRACT_VERSION || !BE_SHA?.match(/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/)
            || !account || !P0_CLASS_A || !P0_CLASS_B || !P0_MARKER_A || !P0_MARKER_B
            || !existsSync('contracts/openapi.json') || !existsSync('contracts/contract.lock.json')) {
            throw Error('BLOCKED J0-01 缺发布包、配对版本或受控样例')
          }
          expect(createHash('sha256').update(readFileSync('contracts/openapi.json')).digest('hex')).toBe(SCHEMA_SHA256)
          expect(JSON.parse(readFileSync('contracts/contract.lock.json', 'utf8'))).toMatchObject({
            contract_version: CONTRACT_VERSION, schema_sha256: SCHEMA_SHA256
          })
          await page.getByLabel('演示账号').fill(account)
          await page.getByRole('button', { name: '进入工作台' }).click()
          await page.locator('.course').filter({ hasText: P0_CLASS_A }).filter({ hasText: role }).click()
          await expect(page.locator('.actor')).toContainText(role)
          await expect(page.locator('.topics')).toContainText(P0_MARKER_A)
          await expect(page.locator('.topics')).not.toContainText(P0_MARKER_B)
          const selector = page.getByLabel('切换课程和班级')
          const label = await selector.locator('option').filter({ hasText: P0_CLASS_B }).filter({ hasText: role }).innerText()
          await selector.selectOption({ label })
          await expect(page.locator('.topics')).toContainText(P0_MARKER_B)
          await expect(page.locator('.topics')).not.toContainText(P0_MARKER_A)
          if (viewport.width === 390) await page.getByRole('button', { name: '打开导航' }).click()
          await page.getByRole('button', { name: '退出登录' }).click()
          await expect(page.getByLabel('演示账号')).toBeVisible()
          const afterLogout = page.waitForResponse(res => new URL(res.url()).pathname === '/api/me')
          await page.reload()
          expect((await afterLogout).status()).toBe(401)
          await expect(page.getByLabel('演示账号')).toBeVisible()
          await expect(page.locator('.course, .topics, .actor')).toHaveCount(0)
          expect(http.filter(row => row.endsWith('no-trace'))).toEqual([])
          expect(new Set(http.map(row => row.split(' ')[2])).size).toBe(http.length)
          expect(http.map(row => row.split(' ').slice(0, 2).join(' '))).toEqual([
            'GET 401', 'POST 200', 'GET 200', 'GET 200', 'GET 200', 'DELETE 200', 'GET 401'
          ])
        } finally {
          await info.attach('observations', { body: JSON.stringify({ browser: browser.version(), http }),
            contentType: 'application/json' })
        }
      })
    })
  })
}
