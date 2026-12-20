import { beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useSession } from '../../../src/shell/session'

const classrooms = ['a', 'b'].map(class_id => ({
  course_id: 'db', course_name: '数据库系统', class_id, class_name: class_id === 'a' ? '甲班' : '乙班',
  role: 'learner' as const, permission_revision: 1
}))
const me = { account_id: 'u1', memberships: classrooms, csrf_token: 'unit-only' }
function response(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { 'X-Trace-Id': 'unit-1' } })
}
function topic(class_id: string) {
  return response({ course_id: 'db', class_id, topics: [
    { topic_id: class_id, title: class_id === 'a' ? '甲班专属' : '乙班专属', required: true, prerequisites: [] }
  ] })
}
function pending() {
  let resolve!: (response: Response) => void
  const promise = new Promise<Response>(done => { resolve = done })
  return { promise, resolve }
}
function network() {
  const transport = vi.fn<typeof fetch>().mockResolvedValueOnce(response(me))
  vi.stubGlobal('fetch', transport)
  return transport
}
beforeEach(() => setActivePinia(createPinia()))

it('同名课程切换到乙班后，忽略取消的甲班请求最后完成也不能回填', async () => {
  const first = pending()
  const transport = network().mockReturnValueOnce(first.promise).mockResolvedValueOnce(topic('b'))
  const session = useSession()
  await session.restore()
  const late = session.select(classrooms[0]!)
  await session.select(classrooms[1]!)
  expect(session.topics.map(t => t.title)).toEqual(['乙班专属'])
  first.resolve(topic('a'))
  await late
  expect(session.active?.class_id).toBe('b')
  expect(session.topics.map(t => t.title)).toEqual(['乙班专属'])
  expect(transport.mock.calls[1]![1]?.signal?.aborted).toBe(true)
})
function failure(status: number) {
  return response({ code: 'ERROR', trace_id: 'unit-1', retryable: false }, status)
}

it('同班重试丢弃迟到的 401 与加载状态', async () => {
  const first = pending()
  network().mockReturnValueOnce(first.promise).mockResolvedValueOnce(topic('a'))
  const session = useSession()
  await session.restore()
  const late = session.select(classrooms[0]!)
  await session.select(classrooms[0]!)
  first.resolve(failure(401))
  await late
  expect(session.phase).toBe('ready')
  expect(session.load).toBe('done')
  expect(session.issue).toBeNull()
})

it('切换账号后旧的知识点与旧的会话响应均无效', async () => {
  const first = pending(), second = pending()
  network().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    .mockResolvedValueOnce(response({ ...me, account_id: 'u2', memberships: [] }))
  const session = useSession()
  await session.restore()
  const topicRead = session.select(classrooms[0]!)
  const accountRead = session.restore()
  await session.restore()
  first.resolve(topic('a'))
  second.resolve(failure(401))
  await Promise.all([topicRead, accountRead])
  expect(session.user).toEqual({ account_id: 'u2', memberships: [] })
  expect(session.topics).toEqual([])
  expect(session.active).toBeNull()
})

it.each([401, 403, 404, 409])('HTTP %i 撤销原课程和身份', async status => {
  network().mockResolvedValueOnce(topic('a')).mockResolvedValueOnce(failure(status))
  const session = useSession()
  await session.restore()
  await session.select(classrooms[0]!)
  const operation = session.select(classrooms[1]!)
  expect(session.topics).toEqual([])
  await operation
  expect(session.user).toBeNull()
  expect(session.active).toBeNull()
  expect(session.phase).toBe(status === 401 ? 'guest' : 'blocked')
})

it('伪造教师身份和旧权限版本不会请求课程', async () => {
  const transport = network()
  const session = useSession()
  await session.restore()
  await session.select({ ...classrooms[0]!, role: 'teacher' })
  await session.select({ ...classrooms[0]!, permission_revision: 0 })
  expect(transport).toHaveBeenCalledTimes(1)
  expect(session.active).toBeNull()
})

it('写入期间禁止重复退出，失败后须先重新核验服务端会话', async () => {
  const result = pending()
  const transport = network().mockResolvedValueOnce(topic('a')).mockReturnValueOnce(result.promise)
  const session = useSession()
  await session.restore()
  await session.select(classrooms[0]!)
  const logout = session.logout()
  await session.logout()
  expect(session.user).toBeNull()
  expect(session.topics).toEqual([])
  expect(transport).toHaveBeenCalledTimes(3)
  const options = transport.mock.calls[2]![1]!
  expect(options.method).toBe('DELETE')
  expect(new Headers(options.headers).get('X-CSRF-Token') === me.csrf_token).toBe(true)
  result.resolve(failure(503))
  await logout
  expect(session.phase).toBe('blocked')
  expect(session.issue?.message).toContain('注销尚未确认')
})

it('登录回执丢失后只核验状态，不重放写请求', async () => {
  const transport = vi.fn<typeof fetch>().mockResolvedValueOnce(failure(401))
    .mockRejectedValueOnce(Error('offline')).mockResolvedValueOnce(response(me))
  vi.stubGlobal('fetch', transport)
  const session = useSession()
  await session.restore()
  await Promise.all([session.login('demo'), session.login('demo')])
  expect(session.phase).toBe('blocked')
  await session.recheck()
  expect(session.phase).toBe('ready')
  expect(transport.mock.calls.map(([url, opts]) => [url, opts?.method])).toEqual([
    ['/api/me', 'GET'], ['/api/sessions', 'POST'], ['/api/me', 'GET']
  ])
  expect(transport.mock.calls[1]![1]?.body).toBe('{"demo_account":"demo"}')
  expect(JSON.stringify(session.$state)).not.toContain(me.csrf_token)
})

it('恢复会话遇到 401 HTML 时阻止登录写入，提示格式异常并允许重新核验', async () => {
  const transport = vi.fn<typeof fetch>()
    .mockResolvedValueOnce(new Response('<html>hidden</html>', { status: 401 }))
    .mockResolvedValueOnce(failure(401))
  vi.stubGlobal('fetch', transport)
  const session = useSession()
  await session.restore()
  expect(session.phase).toBe('blocked')
  expect(session.issue?.message).toContain('接口响应异常')
  await session.login('demo')
  expect(transport).toHaveBeenCalledTimes(1)
  await session.restore()
  expect(session.phase).toBe('guest')
})

it('会话写入返回 422 但追踪号不一致时不得当作字段错误重新提交', async () => {
  vi.stubGlobal('fetch', vi.fn<typeof fetch>()
    .mockResolvedValueOnce(failure(401))
    .mockResolvedValueOnce(response({ code: 'ERROR', trace_id: 'wrong', retryable: false }, 422)))
  const session = useSession()
  await session.restore()
  await session.login('demo')
  expect(session.phase).toBe('blocked')
  expect(session.issue?.message).toContain('接口响应异常')
})

it.each(['queued', 'hidden'])('注销未确认，%s 自动核验不能刷新出旧课程', async event => {
  const result = pending()
  const transport = network().mockReturnValueOnce(result.promise).mockResolvedValueOnce(response(me))
  const s = useSession()
  await s.restore()
  const writing = s.logout()
  if (event === 'hidden') s.hide()
  else await s.restore()
  result.resolve(failure(503))
  await writing
  if (event === 'hidden') await s.restore()
  expect(s.phase).toBe('blocked')
  expect(s.issue?.message).toContain('注销尚未确认')
  expect(s.user).toBeNull()
  expect(transport).toHaveBeenCalledTimes(2)
  await s.recheck()
  expect(s.phase).toBe('ready')
})

it('登录返回 200 后的 401 保留错误与追踪号', async () => {
  vi.stubGlobal('fetch', vi.fn<typeof fetch>().mockResolvedValueOnce(failure(401))
    .mockResolvedValueOnce(response({})).mockResolvedValueOnce(failure(401)))
  const s = useSession()
  await s.restore()
  expect(s.issue).toBeNull()
  await s.login('demo')
  expect(s.phase).toBe('guest')
  expect(s.issue).toMatchObject({ status: 401, trace: 'unit-1' })
})

it.each([401, 403, 503])('跨班迟到的 %i 不能影响新班级', async status => {
  const late = pending()
  network().mockReturnValueOnce(late.promise).mockResolvedValueOnce(topic('b'))
  const s = useSession()
  await s.restore()
  const a = s.select(classrooms[0]!)
  await s.select(classrooms[1]!)
  late.resolve(failure(status))
  await a
  expect(s.topics[0]?.title).toBe('乙班专属')
  expect(s.issue).toBeNull()
  expect(s.load).toBe('done')
})
