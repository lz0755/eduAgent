// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { routes } from '../../../src/routes'
import LoginView from '../../../src/shell/LoginView.vue'
import CoursePicker from '../../../src/shell/CoursePicker.vue'
import { useSession } from '../../../src/shell/session'

const a = { course_id: 'db', class_id: 'a', course_name: '数据库', class_name: '甲班',
  role: 'learner', permission_revision: 1 }
const me = { account_id: 'demo', memberships: [a], csrf_token: 'only-in-memory' }
const reply = (body: unknown, status = 200) => Response.json(body, {
  status, headers: { 'X-Trace-Id': 'component-0' }
})
const failure = (status: number) => reply({ code: 'ERROR', trace_id: 'component-0', retryable: true }, status)
function setup() {
  const router = createRouter({ history: createMemoryHistory(), routes })
  const pinia = createPinia()
  setActivePinia(pinia)
  return { attachTo: document.body, global: { plugins: [pinia, router] } }
}
const transport = vi.fn<typeof fetch>()
enableAutoUnmount(afterEach)
beforeEach(() => {
  transport.mockReset()
  vi.stubGlobal('fetch', transport)
})

it('账号字段为空时不写入，422 聚焦字段，修正后只接受 /me 身份', async () => {
  const options = setup()
  const session = useSession()
  transport.mockResolvedValueOnce(failure(401)).mockResolvedValueOnce(failure(422))
    .mockResolvedValueOnce(reply({ ok: true })).mockResolvedValueOnce(reply(me))
  await session.restore()
  const page = mount(LoginView, options)
  await page.get('form').trigger('submit')
  expect(page.get('[role=alert]').text()).toContain('请输入')
  expect(transport).toHaveBeenCalledTimes(1)
  await page.get('input').setValue('bad')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.get('input').element).toBe(document.activeElement)
  expect(page.get('[role=alert]').text()).toContain('核对账号')
  await page.get('input').setValue('demo')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(session.user?.account_id).toBe('demo')
  expect(transport).toHaveBeenCalledTimes(4)
})

it('登录被来源策略拒绝时保留追踪号并指引核对入口', async () => {
  const options = setup()
  const session = useSession()
  transport.mockResolvedValueOnce(failure(401)).mockResolvedValueOnce(reply({
    code: 'ORIGIN_DENIED', trace_id: 'component-0', retryable: false
  }, 403))
  await session.restore()
  const page = mount(LoginView, options)
  await page.get('input').setValue('demo')
  await page.get('form').trigger('submit')
  await flushPromises()
  expect(page.get('[role=alert]').text()).toContain('来源')
  expect(page.text()).not.toContain('核对账号')
  expect(session.issue).toMatchObject({ status: 403, trace: 'component-0' })
  expect(session.phase).toBe('guest')
})

it('无成员时不默认选课，只有根页可见', async () => {
  const options = setup()
  transport.mockResolvedValueOnce(reply({ ...me, memberships: [] }))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  expect(page.text()).toContain('暂无可选课程')
  expect(page.find('.course').exists()).toBe(false)
  expect(page.findAll('aside nav button').map(el => el.text())).toEqual(['我的课程'])
  expect(transport).toHaveBeenCalledTimes(1)
})

it('首次选课失败可恢复，先显示加载再展示空结果，错误区接收焦点', async () => {
  const options = setup()
  let finish!: (response: Response) => void
  transport.mockResolvedValueOnce(reply(me)).mockResolvedValueOnce(failure(503))
    .mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  await page.get('.course').trigger('click')
  await flushPromises()
  expect(page.get('[role=alert]').element).toBe(document.activeElement)
  await page.get('.retry').trigger('click')
  expect(page.text()).toContain('正在读取')
  finish(reply({ course_id: 'db', class_id: 'a', topics: [] }))
  await flushPromises()
  expect(page.text()).toContain('还没有知识点')
  expect(page.find('[role=alert]').exists()).toBe(false)
})

it('长标题中的标签只以文本显示，返回后立即清除', async () => {
  const options = setup()
  const title = '<img src=x onerror=alert(1)>' + '长'.repeat(150)
  transport.mockResolvedValueOnce(reply(me)).mockResolvedValueOnce(reply({
    course_id: 'db', class_id: 'a', topics: [{ topic_id: 't', title, required: true, prerequisites: [] }]
  }))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  await page.get('.course').trigger('click')
  await flushPromises()
  expect(page.text()).toContain(title)
  expect(page.find('img').exists()).toBe(false)
  await page.get('.back').trigger('click')
  expect(page.text()).not.toContain(title)
})

it('不同课程编号遇到同名同班时可区分，加载中切换聚焦标题并播报进度', async () => {
  const options = setup()
  const members = ['db-1', 'db-2'].map(course_id =>
    ({ ...a, course_name: '数据库系统', class_name: '甲班', course_id }))
  transport.mockResolvedValueOnce(reply({ ...me, memberships: members }))
    .mockReturnValueOnce(new Promise(() => {})).mockReturnValueOnce(new Promise(() => {}))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  expect(page.findAll('.course').map(el => el.text())).toEqual([
    expect.stringContaining('db-1'), expect.stringContaining('db-2')
  ])
  await page.get('.course').trigger('click')
  const selector = page.get('select')
  selector.element.focus()
  await selector.setValue(page.findAll('option')[1]!.element.value)
  await flushPromises()
  expect(transport.mock.calls.map(([url]) => url)).toEqual([
    '/api/me', '/api/courses/db-1/topics?class_id=a', '/api/courses/db-2/topics?class_id=a'
  ])
  expect(page.get('h1').element).toBe(document.activeElement)
  expect(page.get('[role=status]').element.closest('[aria-busy=true]')).toBeNull()
  expect(page.get('[role=status]').text()).toContain('正在读取')
})

it.each([500, 503])('%i 明确不可重试时说明服务故障，隐藏重试且不归咎选课', async status => {
  const options = setup()
  transport.mockResolvedValueOnce(reply(me)).mockResolvedValueOnce(reply({
    code: 'OFFLINE', trace_id: 'component-0', retryable: false
  }, status))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  await page.get('.course').trigger('click')
  await flushPromises()
  expect(page.find('.retry').exists()).toBe(false)
  expect(page.get('[role=alert]').text()).not.toContain('重试')
  expect(page.get('[role=alert]').text()).toContain('联系管理员')
  expect(page.text()).not.toContain('核对')
  expect(page.text()).toContain('返回课程列表')
})

it('选课前已有播报区，连续切班保持同一节点并更新班级名', async () => {
  const options = setup()
  const memberships = ['甲班', '乙班'].map(class_name => ({ ...a, class_name, class_id: class_name }))
  transport.mockResolvedValueOnce(reply({ ...me, memberships }))
    .mockReturnValueOnce(new Promise(() => {})).mockReturnValueOnce(new Promise(() => {}))
  await useSession().restore()
  const page = mount(CoursePicker, options)
  const live = page.get('[role=status]')
  expect(live.text()).toBe('')
  await page.get('.course').trigger('click')
  expect(live.text()).toContain('甲班')
  await page.get('select').setValue(page.findAll('option')[1]!.element.value)
  expect(live.text()).toContain('乙班')
  expect(page.get('[role=status]').element).toBe(live.element)
  expect(live.element.closest('[aria-busy]')).toBeNull()
})
