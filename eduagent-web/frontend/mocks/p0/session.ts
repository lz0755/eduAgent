import { randomUUID } from 'node:crypto'
import type { Connect } from 'vite'
import type { Identity, Membership, Role, Topic } from '../../src/shell/types.ts'

export const choices = [
  { id: 'mock-zhou', name: '周同学', role: 'learner' },
  { id: 'mock-lin', name: '林老师', role: 'teacher' }
] as const

const a = { course_id: 'db-a', class_id: 'a1', course_name: '数据库系统', class_name: '甲班' }
const b = { ...a, course_id: 'db/2', class_id: 'a2', class_name: '乙班' }
const foreign = { ...a, course_id: 'db-b', class_id: 'b1' }

function membership(course: typeof a, role: Role): Membership {
  return { ...course, role, permission_revision: 1 }
}
export const accounts = new Map<string, Membership[]>([
  [choices[0].id, [membership(a, 'learner'), membership(b, 'learner')]],
  [choices[1].id, [membership(b, 'teacher'), membership(a, 'teacher')]],
  ['mock-peer', [membership(a, 'learner')]],
  ['mock-other', [membership(foreign, 'learner')]],
  ['mock-unassigned', []],
  ['mock-revoked', []]
])

const lessons: Record<string, string[]> = {
  a1: ['关系模型基础', '关系代数', 'SQL 查询与连接', '函数依赖', '关系模式规范化'],
  a2: ['事务的基本概念', '并发控制', '事务隔离级别', '死锁与恢复'],
  b1: ['租户乙独有内容']
}
export function syllabus(member: Membership) {
  const topics: Topic[] = (lessons[member.class_id] ?? []).map((title, index) => ({
    title, topic_id: 't' + index, prerequisites: index === 0 ? [] : ['t' + (index - 1)]
  }))
  return { course_id: member.course_id, class_id: member.class_id, topics }
}

export function middleware(): Connect.NextHandleFunction {
  const sessions = new Map<string, Identity>()
  return async (req, res, next) => {
    const { pathname, searchParams } = new URL(req.url ?? '/', 'http://127.0.0.1')
    const trace_id = 'synthetic-' + randomUUID()
    function reply(status: number, data: unknown) {
      res.writeHead(status, {
        'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'X-Trace-Id': trace_id
      })
      res.end(JSON.stringify(data))
    }
    const fail = (status: number, code: string) => reply(status, { code, trace_id, retryable: false })
    const sid = req.headers.cookie?.match(/(?:^|;\s*)edu_mock=([^;]+)/)?.[1] ?? ''
    const session = sessions.get(sid)
    if (pathname === '/api/sessions' && req.method === 'POST') {
      if (req.headers.origin !== 'http://' + req.headers.host) return fail(403, 'DENIED')
      try {
        let body = ''
        for await (const chunk of req) {
          body += chunk
          if (body.length > 1024) return fail(422, 'INVALID_INPUT')
        }
        const data = JSON.parse(body)
        const memberships = accounts.get(data.demo_account)
        if (Object.keys(data).length !== 1 || !memberships) return fail(422, 'INVALID_ACCOUNT')
        const key = randomUUID()
        sessions.delete(sid)
        sessions.set(key, { account_id: data.demo_account, memberships, csrf_token: randomUUID() })
        res.setHeader('Set-Cookie', 'edu_mock=' + key + '; HttpOnly; SameSite=Strict; Path=/api')
        return reply(200, {})
      } catch { return fail(422, 'INVALID_INPUT') }
    }
    if (pathname === '/api/me' && req.method === 'GET') {
      return session ? reply(200, session) : fail(401, 'NO_SESSION')
    }
    if (pathname === '/api/sessions' && req.method === 'DELETE') {
      if (!session) return fail(401, 'NO_SESSION')
      if (req.headers['x-csrf-token'] !== session.csrf_token) return fail(403, 'DENIED')
      sessions.delete(sid)
      res.setHeader('Set-Cookie', 'edu_mock=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/api')
      return reply(200, {})
    }
    const match = /^\/api\/courses\/([^/]+)\/topics$/.exec(pathname)
    if (match && req.method === 'GET') {
      if (!session) return fail(401, 'NO_SESSION')
      let requested: string
      try { requested = decodeURIComponent(match[1]!) }
      catch { return fail(422, 'INVALID_INPUT') }
      const member = session.memberships.find(m => m.course_id === requested
        && m.class_id === searchParams.get('class_id'))
      if (!member || [...searchParams.keys()].join(',') !== 'class_id') return fail(403, 'DENIED')
      return reply(200, syllabus(member))
    }
    next()
  }
}
