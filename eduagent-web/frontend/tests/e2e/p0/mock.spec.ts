import { expect, test, type Page, type TestInfo } from '@playwright/test'

const views = [{ width: 1280, height: 800 }, { width: 390, height: 844 }]
const traffic = new WeakMap<Page, string[]>()
const topics = '**/api/courses/*/topics?*'
test.beforeEach(async ({ page }) => {
  const http: string[] = []
  traffic.set(page, http)
  page.on('response', res => {
    const url = new URL(res.url())
    if (url.pathname.startsWith('/api/')) {
      http.push([res.request().method(), url.pathname, res.status(), res.headers()['x-trace-id']].join(' '))
    }
  })
  const response = await page.goto('/')
  expect(response?.headers()['x-eduagent-mode']).toBe('mock')
  await expect(page.getByText('模拟模式')).toBeVisible()
  await expect(page.getByRole('button', { name: '进入工作台' })).toBeVisible()
})
test.afterEach(async ({ browser, page }, info) => {
  const http = traffic.get(page) ?? []
  await info.attach('observations', { body: JSON.stringify({ browser: browser.version(), http }), contentType: 'application/json' })
  expect(http.filter(row => row.includes('unhandled-'))).toEqual([])
})
async function layout(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  const buttons = page.locator('button:visible, select:visible')
  for (const button of await buttons.all()) {
    const box = await button.boundingBox()
    if (box) expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width + 1)
  }
}
async function screenshot(page: Page, info: TestInfo, name: string) {
  await layout(page)
  await info.attach(name, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
}
async function login(page: Page, role = '学员') {
  await page.getByText(role, { exact: true }).click()
  await page.getByRole('button', { name: '进入工作台' }).click()
  await expect(page.getByRole('heading', { name: '我的课程' })).toBeVisible()
}
async function fault(page: Page, status: number) {
  await page.route(topics, route => route.fulfill({ status, headers: { 'X-Trace-Id': 'synthetic-fault' },
    json: { code: 'ERROR', trace_id: 'synthetic-fault', retryable: status === 503, detail: 'hidden-error' }
  }), { times: 1 })
}

for (const viewport of views) test.describe(viewport.width + 'x' + viewport.height, () => {
  test.use({ viewport })
  for (const role of ['学员', '教师']) test.describe(role, () => {
    test('选择身份、切班、刷新与退出 → 只见本班知识点，退出后无课程', async ({ page, context }, info) => {
      await screenshot(page, info, 'login')
      await page.keyboard.press('Tab')
      await expect(page.locator('input:checked')).toBeFocused()
      if (role === '教师') await page.keyboard.press('ArrowRight')
      await expect(page.getByRole('radio', { name: new RegExp(role) })).toBeChecked()
      await page.keyboard.press('Tab')
      await page.keyboard.press('Shift+Tab')
      await page.keyboard.press('Tab')
      await page.keyboard.press('Enter')
      await expect(page.locator('.course')).toHaveCount(2)
      await expect(page.locator('.course').first()).toContainText(role)
      await expect(page.locator('nav:visible button')).toHaveCount(viewport.width === 390 ? 0 : 1)
      await screenshot(page, info, 'classes')
      expect((await context.cookies()).some(c => c.name === 'edu_mock' && c.httpOnly)).toBe(true)
      await page.getByRole('button', { name: /甲班/ }).press('Space')
      await expect(page.getByRole('heading', { name: '关系模型基础' })).toBeVisible()
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · ' + role })
      await expect(page.getByText('事务隔离级别', { exact: true })).toBeVisible()
      await expect(page.locator('body')).not.toContainText('关系模型基础')
      await screenshot(page, info, 'topics')
      await page.reload()
      await expect(page.locator('.course')).toHaveCount(2)
      if (viewport.width === 390) {
        const menu = page.getByRole('button', { name: '打开导航' })
        await menu.press('Enter')
        await expect(page.getByRole('dialog')).toBeVisible()
        await page.keyboard.press('Escape')
        await expect(menu).toBeFocused()
        await menu.press('Space')
      }
      await page.getByRole('button', { name: '退出登录' }).click()
      await expect(page.getByText('欢迎回来')).toBeVisible()
      await expect(page.getByRole('heading', { name: '欢迎回来' })).toBeFocused()
      expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
      expect(traffic.get(page)?.filter(row => row.startsWith('GET /api/me '))).toHaveLength(3)
      expect(traffic.get(page)?.filter(row => row.startsWith('POST /api/sessions 200'))).toHaveLength(1)
      expect(traffic.get(page)?.filter(row => row.startsWith('DELETE /api/sessions 200'))).toHaveLength(1)
      await expect(page.locator('.course')).toHaveCount(0)
    })

    test('首次选课 503、重试与过期 → 错误聚焦，重试恢复，401 清空旧内容', async ({ page }, info) => {
      await login(page, role)
      await fault(page, 503)
      await page.getByRole('button', { name: /甲班/ }).click()
      await expect(page.getByRole('alert')).toBeFocused()
      await expect(page.getByRole('alert')).not.toContainText('hidden-error')
      await screenshot(page, info, 'retry')
      await page.getByText('重新加载').click()
      await expect(page.getByRole('heading', { name: '关系模型基础' })).toBeVisible()
      await fault(page, 401)
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · ' + role })
      await expect(page.getByText(/会话已失效/)).toBeVisible()
      await expect(page.locator('body')).not.toContainText('关系模型基础')
      await expect(page.locator('.actor')).toHaveCount(0)
    })

    test('从甲班切到已撤权乙班 → 立即清空并按核验后的甲班恢复', async ({ page }) => {
      await login(page, role)
      await page.getByRole('button', { name: /甲班/ }).click()
      await expect(page.locator('.topics')).toContainText('关系模型基础')
      await fault(page, 404)
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · ' + role })
      await expect(page.getByRole('alert')).toBeFocused()
      await expect(page.getByRole('alert')).toContainText('内容不可用')
      await expect(page.locator('.workspace, .actor, .topics')).toHaveCount(0)
      await expect(page.locator('body')).not.toContainText('关系模型基础')
      await page.route('**/api/me', async route => {
        const response = await route.fetch()
        const user = await response.json()
        user.memberships = user.memberships.filter((m: { class_id: string }) => m.class_id === 'a1')
        await route.fulfill({ response, json: user })
      }, { times: 1 })
      await page.getByRole('button', { name: '重新核验' }).click()
      await expect(page.locator('.course')).toHaveCount(1)
      await expect(page.locator('.course')).toContainText('甲班')
      await page.locator('.course').click()
      await expect(page.locator('.topics')).toContainText('关系模型基础')
      await expect(page.getByLabel('切换课程和班级').locator('option')).toHaveCount(1)
    })

    test('撤权及过期深链 → 无旧摘要、无未来路由或业务调用', async ({ page }) => {
      await login(page, role)
      await fault(page, 403)
      await page.locator('.course').first().click()
      await expect(page.getByRole('alert')).toContainText('无权访问')
      await expect(page.locator('.workspace')).toHaveCount(0)
      const count = traffic.get(page)!.length
      await page.goto('/courses/db-a/materials')
      await expect(page.getByRole('heading', { name: '页面未找到' })).toBeVisible()
      expect(traffic.get(page)).toHaveLength(count)
      await expect(page.getByRole('heading')).toBeFocused()
      await page.goBack()
      await expect(page.locator('.course')).toHaveCount(2)
      await expect(page.locator('li')).toHaveCount(0)
      let requests = 0
      page.on('request', r => { if (new URL(r.url()).pathname.startsWith('/api/')) requests++ })
      await page.goForward()
      await expect(page.getByRole('heading', { name: '页面未找到' })).toBeVisible()
      expect(requests).toBe(0)
    })
  })

  test.describe('学员', () => {
    test('甲班迟到、乙班先到 → 无甲班标题、辅助文本或加载残留', async ({ page }) => {
      await login(page)
      let finish!: () => void
      const wait = new Promise<void>(resolve => { finish = resolve })
      const started = page.waitForRequest(req => req.url().endsWith('class_id=a1'))
      await page.route('**/topics?class_id=a1', async route => {
        const response = await route.fetch()
        await wait
        await route.fulfill({ response })
      })
      await page.getByRole('button', { name: /甲班/ }).click()
      await started
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · 学员' })
      await expect(page.getByRole('heading', { name: '事务的基本概念' })).toBeVisible()
      finish()
      await page.unrouteAll({ behavior: 'wait' })
      await expect(page.locator('.topics')).not.toContainText(/关系模型|正在读取/)
      await expect(page.locator('.topics')).toContainText('事务的基本概念')
    })

    for (const status of [401, 403, 503]) test('甲班迟到 ' + status + ' → 乙班数据和身份不变', async ({ page }) => {
      await login(page)
      let finish!: () => void
      const wait = new Promise<void>(resolve => { finish = resolve })
      await page.route('**/topics?class_id=a1', async route => {
        await wait
        await route.fulfill({ status, headers: { 'X-Trace-Id': 'synthetic-late' },
          json: { code: 'OLD', trace_id: 'synthetic-late', retryable: false } })
      })
      const started = page.waitForRequest(req => req.url().endsWith('class_id=a1'))
      await page.getByRole('button', { name: /甲班/ }).click()
      await started
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · 学员' })
      await expect(page.locator('.topics')).toContainText('事务的基本概念')
      finish()
      await page.unrouteAll({ behavior: 'wait' })
      await expect(page.getByRole('alert')).toHaveCount(0)
      await expect(page.locator('.topics')).toContainText('事务的基本概念')
      await expect(page.locator('.actor')).toContainText('学员')
    })

    test('恢复会话 503 → 提示可重试，重新核验后进入选课', async ({ page }) => {
      await login(page)
      await page.route('**/api/me', route => route.fulfill({ status: 503,
        headers: { 'X-Trace-Id': 'synthetic-unavailable' },
        json: { code: 'UNAVAILABLE', trace_id: 'synthetic-unavailable', retryable: true }
      }), { times: 1 })
      await page.reload()
      await expect(page.getByRole('alert')).toBeFocused()
      await page.getByRole('button', { name: '重新核验' }).click()
      await expect(page.locator('.course')).toHaveCount(2)
    })

    for (const code of [404, 409]) test('选课返回 ' + code + ' → 清空视图并要求核验', async ({ page }) => {
      await login(page)
      await fault(page, code)
      await page.locator('.course').first().click()
      await expect(page.getByRole('alert')).toContainText(code === 404 ? '内容不可用' : '信息已更新')
      await expect(page.locator('.workspace')).toHaveCount(0)
      await expect(page.getByRole('button', { name: '重新核验' })).toBeVisible()
    })

    test('超长纯文本与空知识点 → 不执行标签，无横向滚动，空态可返回', async ({ page }) => {
      await login(page)
      const marker = '<img src=x onerror=alert(1)>' + 'a'.repeat(180)
      await page.route(topics, async route => {
        const class_id = new URL(route.request().url()).searchParams.get('class_id')
        await route.fulfill({ headers: { 'X-Trace-Id': 'synthetic-long' }, json: {
          course_id: class_id === 'a1' ? 'db-a' : 'db/2', class_id,
          topics: class_id === 'a1' ? [{ title: marker, topic_id: 't', required: true, prerequisites: [] }] : []
        } })
      })
      await page.getByRole('button', { name: /甲班/ }).click()
      await expect(page.locator('h3')).toHaveText(marker)
      await expect(page.locator('img')).toHaveCount(0)
      await layout(page)
      await page.getByLabel('切换课程和班级').selectOption({ label: '数据库系统 · 乙班 · 学员' })
      await expect(page.getByRole('status')).toContainText('还没有知识点')
      await page.getByText('返回课程').click()
      await expect(page.locator('.course')).toHaveCount(2)
    })

    test('另一标签页退出 → 本页重新核验，不广播凭据或保留旧内容', async ({ page, context }) => {
      await login(page)
      await page.locator('.course').first().click()
      await expect(page.locator('.topics')).toContainText('关系模型基础')
      const next = await context.newPage()
      await next.goto('/')
      await expect(next.locator('.course')).toHaveCount(2)
      if (viewport.width === 390) await next.getByRole('button', { name: '打开导航' }).click()
      await next.getByRole('button', { name: '退出登录' }).click()
      await expect(next.getByText('欢迎回来')).toBeVisible()
      await page.bringToFront()
      await expect(page.getByText('欢迎回来')).toBeVisible()
      await expect(page.locator('body')).not.toContainText('关系模型基础')
    })

    test('会话接口误返 HTML → 隐藏登录操作，核验后才恢复', async ({ page }) => {
      await page.route('**/api/me', route => route.fulfill({
        status: 401, contentType: 'text/html', body: '<html>unsafe-proxy-text</html>'
      }), { times: 1 })
      await page.reload()
      await expect(page.getByRole('alert')).toContainText('接口响应异常')
      await expect(page.getByRole('button', { name: '进入工作台' })).toHaveCount(0)
      await expect(page.locator('body')).not.toContainText('unsafe-proxy-text')
      await layout(page)
      await page.getByRole('button', { name: '重新核验' }).click()
      await expect(page.getByRole('button', { name: '进入工作台' })).toBeVisible()
      expect(traffic.get(page)?.filter(row => row.startsWith('POST'))).toHaveLength(0)
    })

    test('退出请求失败 → 遮蔽课程，等待用户核验且不重放写入', async ({ page }) => {
      await login(page)
      await page.route('**/api/sessions', route => route.abort('failed'))
      if (viewport.width === 390) await page.getByRole('button', { name: '打开导航' }).click()
      await page.getByRole('button', { name: '退出登录' }).click()
      await expect(page.getByRole('alert')).toContainText('服务器注销尚未确认')
      await expect(page.locator('.workspace')).toHaveCount(0)
      await page.getByRole('button', { name: '重新核验' }).click()
      await expect(page.locator('.course')).toHaveCount(2)
      expect(traffic.get(page)?.filter(row => row.startsWith('GET /api/me '))).toHaveLength(3)
    })

    test('本地改角色、遮蔽与撤权 → 不越班，恢复页面先核验成员关系', async ({ page }) => {
      await login(page)
      await page.evaluate(() => localStorage.setItem('role', 'teacher'))
      await page.reload()
      await expect(page.locator('.course').first()).toContainText('学员')
      const forged = await page.evaluate(async () => (await fetch('/api/sessions', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ demo_account: 'mock-zhou', role: 'teacher' })
      })).status)
      expect(forged).toBe(422)
      const status = await page.evaluate(async () => (await fetch('/api/courses/db-b/topics?class_id=b1')).status)
      expect(status).toBe(404)
      await page.locator('.course').first().click()
      await expect(page.locator('.topics')).toContainText('关系模型基础')
      await expect(page.locator('.actor')).toContainText('学员')
      await page.route('**/api/me', route => route.fulfill({ headers: { 'X-Trace-Id': 'synthetic-revoke' },
        json: { account_id: 'new', memberships: [], csrf_token: 'local-only' } }))
      await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pagehide')))
      await expect(page.locator('.workspace')).toHaveCount(0)
      await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
      await expect(page.getByText(/暂无可选课程/)).toBeVisible()
      await expect(page.locator('body')).not.toContainText(/关系模型基础|租户乙独有内容/)
    })
  })
})
