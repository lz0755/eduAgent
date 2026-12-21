import { createHash } from 'node:crypto'
import { readFileSync, existsSync, mkdtempDisposableSync, readdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { Ajv2020 } from 'ajv/dist/2020'
import addFormats from 'ajv-formats'
import { expect, it, describe, vi } from 'vitest'
import { api } from '../../../src/shell/http'
import { identity, topicsFor, type Membership } from '../../../src/shell/types'
import { accounts, choices, syllabus } from '../../../mocks/p0/session'
import { classify, completeSuite, jointRun, matchesAudit, validTraces } from '../../e2e/p0/traffic'

const membership: Membership = { course_id: 'C/1', class_id: 'A & B', permission_revision: 3, role: 'teacher',
  course_name: '数据库', class_name: '甲班' }
const sample = { account_id: 'x', memberships: [membership], csrf_token: 'fake-test-only' }
const valid = { course_id: 'C/1', class_id: 'A & B', topics: [
  { topic_id: 'x', title: '事务', required: true, prerequisites: [] },
  { topic_id: 'y', title: '隔离', required: false, prerequisites: ['x'] }
] }
const signal = () => new AbortController().signal
describe('local | 手册约束及 P0.1 响应解析', () => {
  it('实连证据仅记录模板、班级别名与权限版本，保留异常请求', () => {
    const origin = 'http://127.0.0.1:15173'
    const label = (path: string) => classify(new URL(path, origin), { A: membership }, origin)
    expect(label('/api/courses/C%2F1/topics?class_id=A+%26+B')).toEqual({
      path: '/api/courses/{id}/topics', target: 'A', revision: 3
    })
    for (const path of ['/api', '/api?x', '/api/me?secret=x', '/api/api/me',
      'http://127.0.0.1:18000/me', 'http://127.0.0.1:18000/api/me', 'https://127.0.0.1:15173/api/sessions',
      'http://localhost:15173/api/courses/C%2F1/topics?class_id=A+%26+B',
      '/api/courses/C%2F1/topics?class_id=other', '/api/courses/C%2F1/topics?class_id=A+%26+B&x=x']) {
      expect(label(path)).toEqual({ path: 'unexpected' })
    }
    expect(label('/apix')).toBeNull()
  })
  it('完整对账要求两个视口各含一次学员、教师和双会话成功记录', () => {
    const all = ['1280x800', '390x844'].flatMap(viewport =>
      ['学员', '教师', '学员与教师'].map(role => ({ role, viewport, status: 'PASS' })))
    expect(completeSuite(all)).toBe(true)
    expect(completeSuite(all.filter(c => c.role === '学员与教师'))).toBe(false)
    expect(completeSuite([...all.slice(1), all[1]!])).toBe(false)
    expect(completeSuite([...all.slice(1), { ...all[0]!, status: 'BLOCKED' }])).toBe(false)
  })
  it('整次实连的追踪号不可缺失或跨用例复用', () => {
    const first = [{ trace: 't1' }, { trace: 't2' }]
    expect(validTraces([...first, { trace: 't3' }])).toBe(true)
    expect(validTraces([...first, { trace: 't1' }])).toBe(false)
    expect(validTraces([{ trace: 'no-trace' }])).toBe(false)
    expect(validTraces([])).toBe(false)
  })
  it('审计需要与就绪记录的契约、样例、运行提交和完整会话数一致', () => {
    const ready = { runtime_sha: 'a'.repeat(40), contract_version: 'v1', schema_sha256: 's', fixture: 'joint' }
    const summary = { ...ready, matched: 82, sessions: 8, active_sessions: 0, revoked_denials: 2 }
    expect(matchesAudit(summary, ready, 82)).toBe(true)
    for (const change of [{ contract_version: 'v2' }, { runtime_sha: 'b'.repeat(40) }, { runtime_sha: null },
      { fixture: 'other' }, { schema_sha256: 'x' }, { matched: 81 }, { sessions: 4 }, { active_sessions: 1 },
      { revoked_denials: 1 }]) {
      expect(matchesAudit({ ...summary, ...change }, ready, 82)).toBe(false)
    }
  })
  it('可消费两个角色的合成样例', () => {
    for (const { id, role } of choices) {
      const memberships = accounts.get(id)!
      expect(memberships).toHaveLength(2)
      for (const member of memberships) {
        expect(identity({ ...sample, memberships }).memberships[0]?.role).toBe(role)
        expect(topicsFor(member, syllabus(member)).length).toBeGreaterThan(0)
      }
    }
  })
  it('同源 GET 编码不透明编号，不携带身份和写凭据', async () => {
    const transport = vi.fn<typeof fetch>().mockResolvedValue(Response.json(valid, { headers: { 'X-Trace-Id': 'read-1' } }))
    vi.stubGlobal('fetch', transport)
    expect(await api.topics(membership, signal())).toEqual(valid.topics)
    const [url, options] = transport.mock.calls[0]!
    expect(url).toBe('/api/courses/C%2F1/topics?class_id=A+%26+B')
    expect(options).toMatchObject({ credentials: 'same-origin', method: 'GET', cache: 'no-store', redirect: 'error' })
    expect(new Headers(options?.headers).has('X-CSRF-Token')).toBe(false)
  })
  it('拒绝缺字段、错误枚举、空令牌和非法修订', () => {
    for (const bad of [{}, { ...sample, csrf_token: '' }, { ...sample, memberships: null },
      ...[{ role: 'admin' }, { permission_revision: '3' }, { permission_revision: 0 },
        { course_name: undefined }, { class_name: undefined }, { class_id: '' }, { course_id: '..' },
        { class_id: 'a'.repeat(101) }, { course_id: 'db\x7f' }]
        .map(change => ({ ...sample, memberships: [{ ...membership, ...change }] }))]) {
      expect(() => identity(bad)).toThrow()
    }
  })
  it('按 Unicode 码点计算编号长度，空白显示名回退到编号，仍要求两个名称字段', () => {
    const read = (id: string) => identity({ ...sample, memberships: [
      { ...membership, course_id: id, course_name: '', class_name: '  ' }
    ] }).memberships[0]
    const limit = '🧭'.repeat(100)
    expect(read(limit)).toMatchObject({ course_id: limit, course_name: limit, class_name: membership.class_id })
    expect(() => read(limit + '🧭')).toThrow()
  })
  it('拒绝跨班结果、孤立依赖和重复编号', () => {
    for (const diff of [{ class_id: 'other' }, { course_id: 'other' }, { topics: [valid.topics[1]] },
      { topics: [valid.topics[0], valid.topics[0]] }, { topics: [{}] },
      { topics: [{ ...valid.topics[0], required: undefined }] },
      { topics: [{ ...valid.topics[0], required: 'false' }] }]) {
      expect(() => topicsFor(membership, { ...valid, ...diff })).toThrow()
    }
  })
  it('登录和退出接受默认与显式成功回执，显式成功可忽略未来可选元数据', async () => {
    for (const body of [{}, { ok: true }, { ok: true, ttl: 3600 }]) {
      vi.stubGlobal('fetch', vi.fn().mockImplementation(async () =>
        Response.json(body, { headers: { 'X-Trace-Id': 'receipt' } })))
      await expect(api.login!('demo')).resolves.toBeUndefined()
      await expect(api.logout('local-only')).resolves.toBeUndefined()
    }
  })
  it('会话写入不能把错误体、只有元数据或假成功当作有效回执', async () => {
    for (const body of [{ ok: false }, { ok: 1 }, { ttl: 3600 }, { account_id: 'wrong' },
      { ok: true, code: 'DENIED' }, { ok: true, retryable: false }, { ok: true, trace_id: 'error' },
      { ok: true, fields: {} }, { ok: true, error: 'unexpected' }]) {
      vi.stubGlobal('fetch', vi.fn().mockImplementation(async () =>
        Response.json(body, { headers: { 'X-Trace-Id': 'receipt' } })))
      await expect(api.login!('demo')).rejects.toMatchObject({ issue: { invalidResponse: true } })
      await expect(api.logout('local-only')).rejects.toMatchObject({ issue: { invalidResponse: true } })
    }
  })
  it('拒绝 HTML、无追踪号、意外状态、错误追踪号和伪成功', async () => {
    const headers = { 'X-Trace-Id': 'h-1' }
    for (const res of [new Response('<html>', { headers }), Response.json(sample),
      Response.json(sample, { status: 202, headers }),
      Response.json({ code: 'DENIED', trace_id: 'h-2', retryable: false }, { status: 403, headers }),
      Response.json({ code: 'NO', trace_id: 'h-1', retryable: true }, { headers })]) {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(res))
      await expect(api.me(signal())).rejects.toThrow('接口响应异常')
    }
  })
  it('错误只展示安全指引及同一追踪号，断网分配本地操作号', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json({
      code: 'DENIED', trace_id: 'h-1', retryable: false, detail: 'never-render'
    }, { status: 403, headers: { 'X-Trace-Id': 'h-1' } })).mockRejectedValueOnce(Error('never-render')))
    await expect(api.me(signal())).rejects.toMatchObject({
      issue: { status: 403, trace: 'h-1', message: '当前身份无权访问，请重新核对课程。' }
    })
    await expect(api.me(signal())).rejects.toMatchObject({
      issue: { operation: expect.any(String), message: '服务连接失败，请检查网络后重试。' }
    })
  })
  it.each(['http.json', 'revoke-1280.request', 'CONTRACT_VERSION', 'SCHEMA_SHA256', 'fresh'])(
    '一次性目录首次接入校验就绪记录与中断残留 (%s)', input => {
      const temp = mkdtempDisposableSync(join(tmpdir(), 'p0-joint-test-'))
      try {
        vi.stubEnv('P0_JOINT_DIR', temp.path)
        vi.stubEnv('P0_JOINT_OWNER', undefined)
        vi.stubEnv('P0_FIXTURE_VERSION', 'p0-joint-1')
        vi.stubEnv('CONTRACT_VERSION', input === 'CONTRACT_VERSION' ? undefined : 'v1')
        vi.stubEnv('SCHEMA_SHA256', input === 'SCHEMA_SHA256' ? undefined : 'a'.repeat(64))
        const ready = { fixture: process.env.P0_FIXTURE_VERSION, schema_sha256: process.env.SCHEMA_SHA256,
          contract_version: process.env.CONTRACT_VERSION, runtime_sha: 'b'.repeat(40) }
        writeFileSync(join(temp.path, 'ready.json'), JSON.stringify(ready))
        if (input.includes('.')) writeFileSync(join(temp.path, input), '')
        const before = readdirSync(temp.path)
        if (input === 'fresh') {
          expect(jointRun('start')?.ready).toEqual(ready)
          expect(jointRun()?.folder).toBe(temp.path)
          expect(() => jointRun('start')).toThrow('BLOCKED')
        } else {
          expect(() => jointRun('start')).toThrow('BLOCKED')
          expect(() => jointRun()).toThrow('BLOCKED')
          expect(readdirSync(temp.path)).toEqual(before)
        }
      } finally {
        vi.unstubAllEnvs()
        temp.remove()
      }
    })
})

// 受保护发布清单必须独立于仓内镜像。缺件明确阻断，绝不合成 OpenAPI。
it('OpenAPI 3.1 发布字节、版本、四个操作和正反样例', () => {
  const specPath = 'contracts/openapi.json', lockPath = 'contracts/contract.lock.json'
  const version = process.env.CONTRACT_VERSION, sha = process.env.SCHEMA_SHA256
  if (!existsSync(specPath) || !existsSync(lockPath) || !version || !sha) {
    throw Error('BLOCKED P0.1 缺已发布镜像、配对锁或受信 CONTRACT_VERSION / SCHEMA_SHA256')
  }
  expect(sha).toMatch(/^[a-f0-9]{64}$/)
  expect(sha).not.toBe('0'.repeat(64))
  const bytes = readFileSync(specPath)
  expect(createHash('sha256').update(bytes).digest('hex')).toBe(sha)
  expect(JSON.parse(readFileSync(lockPath, 'utf8'))).toMatchObject({ contract_version: version, schema_sha256: sha })
  const doc = JSON.parse(bytes.toString('utf8'))
  expect(doc.openapi).toMatch(/^3\.1\./)
  expect(doc.info.version).toBe(version)
  const operations = Object.entries(doc.paths).flatMap(([path, item]) => Object.keys(item as object)
    .filter(m => ['get', 'post', 'delete', 'put', 'patch', 'options', 'head', 'trace'].includes(m))
    .map(m => m + ' ' + path))
  expect(operations.sort()).toEqual(['delete /sessions', 'get /courses/{id}/topics', 'get /me', 'post /sessions'])
  const ajv = new Ajv2020({ strict: false, validateFormats: true })
  addFormats(ajv)
  const validate = (schema: object, body: unknown, wanted = true) => {
    expect(schema).toBeDefined()
    const check = ajv.compile({ ...schema, components: doc.components })
    expect(check(body), JSON.stringify(check.errors)).toBe(wanted)
  }
  const sessions = doc.paths['/sessions']
  const input = sessions.post.requestBody.content['application/json'].schema
  expect(sessions.post.requestBody.required).toBe(true)
  expect(sessions.post.parameters).toContainEqual(
    expect.objectContaining({ name: 'Origin', in: 'header', required: true }))
  validate(input, { demo_account: choices[0].id })
  validate(input, {}, false)
  validate(input, { demo_account: null }, false)
  validate(input, { demo_account: choices[0].id, role: 'teacher' }, false)
  expect(sessions.delete.parameters).toEqual(expect.arrayContaining([
    expect.objectContaining({ name: expect.stringMatching(/^x-csrf-token$/i), in: 'header', required: true })
  ]))
  expect(doc.components.securitySchemes.APIKeyCookie).toMatchObject({
    type: 'apiKey', in: 'cookie', name: 'ea_session'
  })
  const errors = { 401: 'INVALID_SESSION', 422: 'INVALID_REQUEST', 500: 'INTERNAL_ERROR', 503: 'DEPENDENCY_UNAVAILABLE' }
  for (const [operation, success, failures] of [
    [sessions.post, { ok: true }, { ...errors, 401: 'INVALID_ACCOUNT', 403: 'ORIGIN_DENIED' }],
    [sessions.delete, { ok: true }, { ...errors, 403: 'CSRF_DENIED' }],
    [doc.paths['/me'].get, sample, errors],
    [doc.paths['/courses/{id}/topics'].get, valid, { ...errors, 404: 'NOT_FOUND' }]
  ] as const) {
    const responses = operation.responses
    expect(Object.keys(responses).sort()).toEqual(['200', ...Object.keys(failures)].sort())
    expect(operation.security ?? []).toEqual(operation === sessions.post ? [] : [{ APIKeyCookie: [] }])
    for (const status of Object.keys(responses)) {
      expect(responses[status].headers['X-Trace-Id']).toMatchObject({ required: true, schema: { type: 'string' } })
    }
    expect(responses[200].headers['Cache-Control'].schema.const).toBe('no-store')
    const schema = responses[200].content['application/json'].schema
    validate(schema, success)
    if (operation === sessions.post || operation === sessions.delete) {
      expect(responses[200].headers['Set-Cookie'].schema.type).toBe('string')
      validate(schema, {})
      validate(schema, { ok: false }, false)
      validate(schema, { ok: true, ttl: 3600 }, false) // 冻结版本的生产方不得提前发送扩展
    } else expect(responses[200].headers['Set-Cookie']).toBeUndefined()
    for (const [status, code] of Object.entries(failures)) {
      const fault = responses[status].content['application/json'].schema
      const value = { code, trace_id: 'synthetic-test', retryable: status === '503' }
      validate(fault, value)
      validate(fault, { ...value, fields: null })
      validate(fault, { ...value, fields: { request: 'invalid' } })
      validate(fault, { ...value, fields: { request: 1 } }, false)
      validate(fault, { code, retryable: 1 }, false)
    }
  }
  const me = doc.paths['/me'].get.responses[200].content['application/json'].schema
  const topics = doc.paths['/courses/{id}/topics'].get.responses[200].content['application/json'].schema
  for (const { id } of choices) {
    const memberships = accounts.get(id)!
    validate(me, { ...sample, account_id: id, memberships })
    for (const member of memberships) validate(topics, syllabus(member))
  }
  validate(me, { ...sample, csrf_token: null }, false)
  validate(me, { ...sample, memberships: [{ ...membership, role: 'admin' }] }, false)
  validate(me, { ...sample, memberships: [{ ...membership, permission_revision: 0 }] }, false)
  validate(topics, { ...valid, topics: [{ ...valid.topics[0], required: null }] }, false)
  const params = doc.paths['/courses/{id}/topics'].get.parameters
  expect(params).toEqual(expect.arrayContaining([
    expect.objectContaining({ name: 'id', in: 'path', required: true }),
    expect.objectContaining({ name: 'class_id', in: 'query', required: true })
  ]))
})

describe('local | 故障分类', () => {
  it.each([true, false])('服务器 500 按可重试标记提供指引 (%s)', async retryable => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(
      { code: 'INTERNAL_ERROR', trace_id: 'server', retryable },
      { status: 500, headers: { 'X-Trace-Id': 'server' } })))
    await expect(api.me(signal())).rejects.toMatchObject({
      issue: { status: 500, trace: 'server', retryable,
        message: expect.stringContaining(retryable ? '稍后重试' : '联系管理员') }
    })
  })
  it('缺追踪号保留本地编号，错误体 retryable 向上传递', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json({}))
      .mockResolvedValueOnce(Response.json({ code: 'INVALID', trace_id: 'no-retry', retryable: false },
        { status: 422, headers: { 'X-Trace-Id': 'no-retry' } })))
    await expect(api.me(signal())).rejects.toMatchObject({ issue: { operation: expect.any(String) } })
    await expect(api.me(signal())).rejects.toMatchObject({ issue: { retryable: false } })
  })
  it('响应头到达后读流超时仍可以重试', async () => {
    const res = Response.json({}, { headers: { 'X-Trace-Id': 'read-trace' } })
    vi.spyOn(res, 'json').mockRejectedValue(new DOMException('test', 'TimeoutError'))
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(res))
    await expect(api.me(signal())).rejects.toMatchObject({
      issue: { trace: 'read-trace', retryable: true, message: expect.stringContaining('超时') }
    })
  })
})
