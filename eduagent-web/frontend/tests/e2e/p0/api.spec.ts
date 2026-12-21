import { createHash } from 'node:crypto'
import { existsSync, readFileSync } from 'node:fs'
import { test, expect, type Browser, type Page, type Response, type TestInfo } from '@playwright/test'
import { identity, roleText, type Role } from '../../../src/shell/types'
import { checkpoint, classify, describeRequest, jointRun, validTraces,
  type Classes, type Observation, type Target } from './traffic'

const env = process.env
const labels = { A: env.P0_CLASS_A!, B: env.P0_CLASS_B! }
const markers = { A: env.P0_MARKER_A!, B: env.P0_MARKER_B! }
const accounts = { learner: env.P0_LEARNER!, teacher: env.P0_TEACHER! }
const topic = 'GET /api/courses/{id}/topics '
const first = ['GET /api/me 401', 'POST /api/sessions 200', 'GET /api/me 200', topic + 'A 200', topic + 'B 200']
const last = ['DELETE /api/sessions 200', 'GET /api/me 401']
const me = (response: Response) => new URL(response.url()).pathname === '/api/me'

test.beforeEach(() => {
  if (env.P0_FIXTURE_VERSION !== 'p0-joint-1' || !env.SCHEMA_SHA256 || !env.CONTRACT_VERSION
    || !env.BE_SHA?.match(/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/)
    || [accounts, labels, markers].some(pair => Object.values(pair).some(v => !v) || new Set(Object.values(pair)).size !== 2)
    || !existsSync('contracts/openapi.json') || !existsSync('contracts/contract.lock.json')) {
    throw Error('BLOCKED J0-01 缺发布包、配对版本或受控样例')
  }
  expect(createHash('sha256').update(readFileSync('contracts/openapi.json')).digest('hex')).toBe(env.SCHEMA_SHA256)
  expect(JSON.parse(readFileSync('contracts/contract.lock.json', 'utf8'))).toMatchObject({
    contract_version: env.CONTRACT_VERSION, schema_sha256: env.SCHEMA_SHA256
  })
  jointRun()
})

class Workspace {
  readonly http: Observation[] = []
  classes: Classes = {}

  constructor(readonly page: Page, readonly role: Role, origin: string) {
    page.on('response', res => {
      const url = new URL(res.url())
      const route = classify(url, this.classes, origin)
      if (!route) return
      const headers = res.headers()
      const trace = headers['x-trace-id'] ?? ''
      this.http.push({
        role, method: res.request().method(), ...route, status: res.status(),
        trace: /^[\w.:-]{1,128}$/.test(trace) ? trace : 'no-trace'
      })
    })
  }

  async layout() {
    expect(await this.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(await this.page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  }

  async list(response: Response, revoked = false) {
    expect(response.status()).toBe(200)
    const user = identity(await response.json())
    expect(user.account_id === accounts[this.role]).toBe(true)
    const slots: Target[] = revoked ? ['A'] : ['A', 'B']
    expect(user.memberships.length).toBe(slots.length)
    const cards = this.page.locator('.course')
    await expect(cards).toHaveCount(slots.length)
    this.classes = {}
    for (const slot of slots) {
      const member = user.memberships.find(m => m.role === this.role && m.class_name === labels[slot])
      if (!member) throw Error('缺少期望的班级与角色 ' + slot)
      this.classes[slot] = member
      const card = cards.filter({ hasText: labels[slot] }).filter({ hasText: roleText[this.role] })
      await expect(card.locator('strong')).toHaveText(member.course_name)
    }
    if (!revoked) {
      const { A, B } = this.classes
      expect(A!.course_name === B!.course_name).toBe(true)
      expect(A!.class_id !== B!.class_id).toBe(true)
    } else await expect(cards).not.toContainText(labels.B)
    await expect(this.page.locator('.topics')).toHaveCount(0)
    expect((await this.page.context().cookies()).some(c => c.name === 'ea_session' && c.httpOnly)).toBe(true)
    await this.layout()
  }

  async login(negative = false) {
    const page = this.page
    const handshake = page.waitForResponse(me)
    const site = await page.goto('/')
    expect(site?.headers()['x-eduagent-mode']).toBe('api')
    await expect(page.getByText('模拟模式')).toHaveCount(0)
    const initial = await handshake
    if (initial.status() >= 500) {
      await expect(page.getByRole('alert')).toBeVisible()
      await expect(page.getByRole('button', { name: '重新核验' })).toBeVisible()
      await expect(page.locator('.course')).toHaveCount(0)
      throw Error('BLOCKED J0-01 本地 API 不可用')
    }
    expect(initial.status()).toBe(401)
    const input = page.getByLabel('演示账号')
    const submit = page.getByRole('button', { name: '进入工作台' })
    if (negative) {
      await input.fill('p0-unregistered-sample')
      await submit.click()
      await expect(page.getByRole('alert')).toContainText('核对账号')
      await expect(page.getByRole('alert')).toContainText(this.http.at(-1)!.trace)
      await expect(page.locator('.course, .actor')).toHaveCount(0)
      await this.layout()
    }
    await input.fill(accounts[this.role])
    const signed = page.waitForResponse(me)
    await submit.click()
    await this.list(await signed)
  }

  async select(slot: Target, fromList = false, denied = false) {
    const page = this.page
    if (fromList) await page.locator('.course').filter({ hasText: labels[slot] }).click()
    else {
      const menu = page.getByLabel('切换课程和班级')
      const label = await menu.locator('option').filter({ hasText: labels[slot] })
        .filter({ hasText: roleText[this.role] }).innerText()
      await menu.selectOption({ label })
    }
    if (denied) {
      await expect(page.getByRole('alert')).toContainText('内容不可用')
      await expect(page.getByRole('alert')).toContainText(this.http.at(-1)!.trace)
      await expect(page.locator('.workspace, .actor, .course, .topics')).toHaveCount(0)
      const next = page.waitForResponse(me)
      await page.getByRole('button', { name: '重新核验' }).click()
      await this.list(await next, true)
      return
    }
    await expect(page.locator('.actor')).toContainText(roleText[this.role])
    await expect(page.locator('.topics')).toContainText(markers[slot])
    await expect(page.locator('.topics')).not.toContainText(markers[slot === 'A' ? 'B' : 'A'])
    await this.layout()
  }

  async refresh() {
    const next = this.page.waitForResponse(me)
    await this.page.reload()
    await this.list(await next)
  }

  async logout() {
    const page = this.page
    if (page.viewportSize()?.width === 390) await page.getByRole('button', { name: '打开导航' }).click()
    await page.getByRole('button', { name: '退出登录' }).click()
    await expect(page.getByLabel('演示账号')).toBeVisible()
    const guest = page.waitForResponse(me)
    await page.reload()
    expect((await guest).status()).toBe(401)
    await expect(page.getByLabel('演示账号')).toBeVisible()
    await expect(page.locator('.course, .topics, .actor')).toHaveCount(0)
    expect((await page.context().cookies()).some(c => c.name === 'ea_session')).toBe(false)
    await this.layout()
  }
}

async function record(info: TestInfo, browser: Browser, ...sessions: Workspace[]) {
  const http = sessions.flatMap(s => s.http)
  await info.attach('observations', { body: JSON.stringify({ browser: browser.version(), http }),
    contentType: 'application/json' })
}

for (const viewport of [{ width: 1280, height: 800 }, { width: 390, height: 844 }]) {
  test.describe(viewport.width + 'x' + viewport.height, () => {
    test.use({ viewport })
    for (const role of ['learner', 'teacher'] as const) test.describe(roleText[role], () => {
      test('实连切班、登录态刷新与注销 → 同名课按班隔离，刷新重读身份，退出后返回登录页',
        async ({ page, browser, baseURL }, info) => {
          const session = new Workspace(page, role, new URL(baseURL!).origin)
          try {
            await session.login()
            await session.select('A', true)
            await session.select('B')
            await session.refresh()
            await session.logout()
            expect(session.http.map(describeRequest)).toEqual([...first, 'GET /api/me 200', ...last])
            expect(validTraces(session.http)).toBe(true)
          } finally { await record(info, browser, session) }
        })
    })

    test.describe('学员与教师', () => {
      test('未登记账号与双会话切班 → 拒绝无效登录，两个会话各自核验权限', async ({ page, browser, baseURL }, info) => {
        test.setTimeout(45000)
        const folder = jointRun()?.folder
        const origin = new URL(baseURL!).origin
        const other = await browser.newContext({ viewport, baseURL, serviceWorkers: 'block',
          locale: 'zh-CN', timezoneId: 'Asia/Shanghai' })
        const student = new Workspace(page, 'learner', origin)
        const teacher = new Workspace(await other.newPage(), 'teacher', origin)
        try {
          await Promise.all([student.login(true), teacher.login()])
          for (const [index, slot] of (['A', 'B', 'A'] as const).entries()) {
            await Promise.all([student.select(slot, index === 0), teacher.select(slot, index === 0)])
          }
          const before = teacher.classes.B!.permission_revision
          const learnerRevision = student.classes.B!.permission_revision
          if (folder) await checkpoint(folder, 'revoke-' + viewport.width)
          await Promise.all([student.select('B'), teacher.select('B', false, !!folder)])
          if (folder) {
            await teacher.select('A', true)
            await checkpoint(folder, 'restore-' + viewport.width)
          }
          await student.refresh()
          expect(student.classes.B!.permission_revision).toBe(learnerRevision)
          await student.select('B', true)
          await student.logout()
          // 学员退出不能影响另一个真实会话，教师只能使用重新核验后的权限版本。
          await teacher.refresh()
          expect(teacher.classes.B!.permission_revision).toBe(before + (folder ? 2 : 0))
          await teacher.select('B', true)
          await teacher.logout()
          const suffix = ['GET /api/me 200', topic + 'B 200', ...last]
          const common = [...first, topic + 'A 200']
          expect(student.http.map(describeRequest)).toEqual([
            'GET /api/me 401', 'POST /api/sessions 401', ...common.slice(1), topic + 'B 200', ...suffix])
          expect(teacher.http.map(describeRequest)).toEqual([
            ...common, ...(folder ? [topic + 'B 404', 'GET /api/me 200', topic + 'A 200'] : [topic + 'B 200']), ...suffix])
          expect(validTraces([...student.http, ...teacher.http])).toBe(true)
        } finally {
          await other.close()
          await record(info, browser, student, teacher)
        }
      })
    })
  })
}
