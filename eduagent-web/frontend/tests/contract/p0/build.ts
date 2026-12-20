import { preview } from 'vite'
import { readdirSync, readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import assert from 'node:assert/strict'

const files = readdirSync('dist', { recursive: true, encoding: 'utf8' })
  .map(file => file.replaceAll('\\', '/')).sort()
const assets = files.filter(file => /\.(?:html|js|css|map|json)$/.test(file))
assert(assets.includes('index.html') && assets.some(file => file.endsWith('.js')))
const forbidden = /mock-(?:zhou|lin|peer|other|unassigned|revoked)|周同学|林老师|模拟模式|演示账号|演示身份|edu_mock|demo_account|UNREGISTERED_REQUEST|synthetic-|租户乙独有内容|本地虚构数据|127\.0\.0\.1:8000/
const hash = createHash('sha256')
for (const file of assets) {
  const bytes = readFileSync(join('dist', file))
  assert(!forbidden.test(bytes.toString()), '生产包存在开发专用内容 ' + file)
  hash.update(file + '\0').update(bytes)
}
const server = await preview({ preview: { port: 0 }, logLevel: 'silent' })
try {
  const url = server.resolvedUrls!.local[0]!
  const home = await fetch(url)
  assert.equal(home.status, 200)
  assert.match(await home.text(), /id="app"/)
  const missing = await fetch(new URL('/assets/absent.js', url))
  assert.equal(missing.status, 404, '静态资源缺失必须保留 404')
  if (process.argv.includes('--browser')) await browserChecks(url)
} finally {
  await server.close()
}
console.log('静态制品检查通过', assets.length, hash.digest('hex'))

// 只用于 F 的生产静态包故障注入，不在 J 入口注册。
async function browserChecks(url: string) {
  const { chromium } = await import('@playwright/test')
  const browser = await chromium.launch()
  try {
    for (const viewport of [{ width: 1280, height: 800 }, { width: 390, height: 844 }]) {
      const page = await browser.newPage({ viewport })
      page.setDefaultTimeout(4000)
      const trace = 't'.repeat(128)
      const headers = { 'X-Trace-Id': trace }
      let status = 503
      await page.route('**/api/me', route => route.fulfill({
        status, headers, json: status === 200
          ? { account_id: 'test', memberships: [], csrf_token: 'preview-only' }
          : { code: 'UNAVAILABLE', trace_id: trace, retryable: status === 503 }
      }))
      for (status of [503, 401, 403]) {
        await page.goto(url)
        const message = status === 401 ? page.locator('h1') : page.getByRole('alert')
        await message.waitFor()
        await page.waitForFunction(() => document.activeElement?.matches('h1,[role=alert]'))
        assert(await message.evaluate(el => el === document.activeElement))
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
        assert.doesNotMatch(await page.locator('body').innerText(), forbidden)
      }
      status = 200
      await page.getByRole('button', { name: '重新核验' }).click()
      await page.getByRole('heading', { name: '我的课程' }).waitFor()
      let finish!: () => void
      const wait = new Promise<void>(done => { finish = done })
      await page.route('**/api/sessions', async route => {
        await wait
        await route.abort()
      })
      if (viewport.width === 390) await page.getByRole('button', { name: '打开导航' }).click()
      await page.getByRole('button', { name: '退出登录' }).click()
      await page.getByText('正在退出…').waitFor()
      finish()
      await page.getByText(/服务器注销尚未确认/).waitFor()
      assert(await page.getByRole('alert').evaluate(el => el === document.activeElement))
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      await page.close()

      const missing = await browser.newPage({ viewport })
      await missing.route('**/HomeView-*.js', route => route.abort())
      await missing.goto(url)
      await missing.getByRole('heading', { name: '页面加载失败' }).waitFor({ timeout: 4000 })
      assert(await missing.getByRole('link', { name: '重新打开工作台' }).isVisible())
      await missing.close()
      console.log('生产预览 503 / 401 / 403 / 注销失败 / 懒加载失败', viewport.width, viewport.height)
    }
  } finally {
    await browser.close()
  }
}
