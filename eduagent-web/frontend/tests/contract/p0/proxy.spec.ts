import { createServer } from 'node:http'
import { once } from 'node:events'
import { createServer as vite, type ViteDevServer } from 'vite'
import { describe, expect, it } from 'vitest'
import { apiPattern, apiProxy } from '../../../vite.config'
import { routes } from '../../../src/routes'

async function serve(server: ViteDevServer) {
  const http = server.httpServer!
  http.listen(0, '127.0.0.1')
  await once(http, 'listening')
  const address = http.address()
  if (!address || typeof address === 'string') throw Error()
  return new URL('http://127.0.0.1:' + address.port)
}

describe('local | 根页与同源代理', () => {
  it('只开放根页，未来路由无入口', () => {
    expect(routes.map(route => route.path)).toEqual(['/', '/:pathMatch(.*)*'])
    expect(routes.filter(r => r.meta?.title).map(r => r.name)).toEqual(['home'])
  })

  it('仅去掉一次前缀，保留查询与相邻名称', () => {
    const proxy = apiProxy[apiPattern]!
    expect(proxy.target).toBe('http://127.0.0.1:8000')
    expect(proxy.changeOrigin).toBe(false)
    expect(proxy.rewrite!('/api/api/me?a=1')).toBe('/api/me?a=1')
    expect(proxy.rewrite!('/api')).toBe('/')
    expect(proxy.rewrite!('/api?x')).toBe('/?x')
    expect(new RegExp(apiPattern).test('/apix')).toBe(false)
  })

  it('模拟登录区分非法输入、来源拒绝与合法格式的未登记账号', async () => {
    const server = await vite({ mode: 'mock', logLevel: 'silent', server: { hmr: false },
      optimizeDeps: { noDiscovery: true } })
    try {
      const site = await serve(server)
      async function rejected(body: string, origin: string | undefined, status: number, code: string) {
        const headers = new Headers({ 'Content-Type': 'application/json' })
        if (origin) headers.set('Origin', origin)
        const res = await fetch(new URL('/api/sessions', site), { method: 'POST', headers, body })
        expect(res.status).toBe(status)
        expect(res.headers.has('set-cookie')).toBe(false)
        expect(await res.json()).toMatchObject({ code, trace_id: res.headers.get('x-trace-id'), retryable: false })
      }
      for (const origin of [undefined, 'http://localhost:3000']) {
        for (const body of ['{', '{}']) await rejected(body, origin, 422, 'INVALID_REQUEST')
        await rejected('{"demo_account":"mock-zhou"}', origin, 403, 'ORIGIN_DENIED')
      }
      for (const demo_account of ['.', '..', ' ', '🧭'.repeat(100)]) {
        await rejected(JSON.stringify({ demo_account }), site.origin, 401, 'INVALID_ACCOUNT')
      }
      for (const demo_account of ['', '🧭'.repeat(101), 'a\x7f']) {
        await rejected(JSON.stringify({ demo_account }), site.origin, 422, 'INVALID_REQUEST')
      }
    } finally {
      await server.close()
    }
  })

  it('模拟进程显式拒绝未登记请求、跨班读取与缺失的退出凭据', async () => {
    const server = await vite({ mode: 'mock', logLevel: 'silent', server: { hmr: false },
      optimizeDeps: { noDiscovery: true } })
    try {
      const site = await serve(server)
      const unknown = await fetch(new URL('/api/unregistered', site))
      expect(unknown.status).toBe(501)
      expect(await unknown.json()).toMatchObject({ code: 'UNREGISTERED_REQUEST' })
      const guest = await fetch(new URL('/api/courses/db-a/topics', site))
      expect(guest.status).toBe(401)
      expect(await guest.json()).toMatchObject({ code: 'INVALID_SESSION' })
      const invalid = await fetch(new URL('/api/sessions', site), { method: 'POST',
        headers: { Origin: site.origin, 'Content-Type': 'application/json' },
        body: JSON.stringify({ demo_account: 'not-an-account' }) })
      expect(invalid.status).toBe(401)
      expect(await invalid.json()).toMatchObject({ code: 'INVALID_ACCOUNT' })
      const login = await fetch(new URL('/api/sessions', site), { method: 'POST',
        headers: { Origin: site.origin, 'Content-Type': 'application/json' },
        body: JSON.stringify({ demo_account: 'mock-peer' }) })
      expect(login.status).toBe(200)
      expect(await login.json()).toEqual({ ok: true })
      const cookie = login.headers.get('set-cookie')!.split(';')[0]!
      const denied = await fetch(new URL('/api/courses/db-a/topics?class_id=a2', site), { headers: { cookie } })
      expect(denied.status).toBe(404)
      expect(await denied.json()).toEqual({
        code: 'NOT_FOUND', retryable: false, trace_id: denied.headers.get('X-Trace-Id')
      })
      for (const query of ['', '?class_id=a1&class_id=a2', '?class_id=a1&role=teacher']) {
        const bad = await fetch(new URL('/api/courses/db-a/topics' + query, site), { headers: { cookie } })
        expect(bad.status).toBe(422)
        expect(await bad.json()).toMatchObject({ code: 'INVALID_REQUEST' })
      }
      const malformed = await fetch(new URL('/api/courses/%zz/topics?class_id=a1', site), { headers: { cookie } })
      expect(malformed.status).toBe(422)
      const logout = await fetch(new URL('/api/sessions', site), { method: 'DELETE', headers: { cookie } })
      expect(logout.status).toBe(403)
      expect(await logout.json()).toMatchObject({ code: 'CSRF_DENIED' })
      const wrong = await fetch(new URL('/api/sessions', site), { method: 'DELETE',
        headers: { cookie, 'X-CSRF-Token': 'synthetic-wrong' } })
      expect(wrong.status).toBe(403)
      expect(await wrong.json()).toMatchObject({ code: 'CSRF_DENIED' })
      expect((await fetch(new URL('/api/me', site), { headers: { cookie } })).status).toBe(200)
      const current = await fetch(new URL('/api/sessions', site), { method: 'POST',
        headers: { Origin: site.origin, 'Content-Type': 'application/json' },
        body: JSON.stringify({ demo_account: 'mock-zhou' }) })
      const encoded = await fetch(new URL('/api/courses/db%2F2/topics?class_id=a2', site), {
        headers: { cookie: current.headers.get('set-cookie')!.split(';')[0]! }
      })
      expect(encoded.status).toBe(200)
      expect(await encoded.json()).toMatchObject({ course_id: 'db/2', class_id: 'a2' })
    } finally {
      await server.close()
    }
  })

  it('透传会话写入、注销、来源、追踪头与 404，不经 HTML 回退或重复发送', async () => {
    const writes: string[] = []
    const body = JSON.stringify({ demo_account: 'proxy-sample' })
    const cookie = 'test_session=synthetic'
    const upstream = createServer(async (req, res) => {
      if (req.url === '/sessions') {
        let received = ''
        for await (const chunk of req) received += chunk
        writes.push(req.method!)
        const login = req.method === 'POST'
        const correct = login
          ? received === body && req.headers['content-type'] === 'application/json' && !req.headers['x-csrf-token']
          : req.method === 'DELETE' && !received && req.headers.cookie === cookie
            && req.headers['x-csrf-token'] === 'synthetic-write'
        res.writeHead(correct && req.headers.origin === 'http://' + req.headers.host ? 200 : 400, {
          'Content-Type': 'application/json', 'X-Trace-Id': 'proxy-write',
          'Set-Cookie': (login ? cookie : 'test_session=; Max-Age=0') + '; HttpOnly; Path=/'
        })
        return res.end(JSON.stringify({ ok: true }))
      }
      res.writeHead(404, { 'Content-Type': 'application/json', 'X-Trace-Id': 'proxy-test' })
      res.end(JSON.stringify({ url: req.url, origin: req.headers.origin, host: req.headers.host }))
    })
    upstream.listen(0, '127.0.0.1')
    await once(upstream, 'listening')
    const address = upstream.address()
    if (!address || typeof address === 'string') throw Error()
    const server = await vite({
      configFile: false, logLevel: 'silent', optimizeDeps: { noDiscovery: true },
      server: { host: '127.0.0.1', hmr: false, proxy: {
        [apiPattern]: { ...apiProxy[apiPattern], target: 'http://127.0.0.1:' + address.port }
      } }
    })
    try {
      const site = await serve(server)
      const url = new URL('/api/sessions', site)
      const post = await fetch(url, { method: 'POST', body,
        headers: { Origin: site.origin, 'Content-Type': 'application/json' } })
      expect(post.status).toBe(200)
      expect(post.headers.get('set-cookie')).toBe(cookie + '; HttpOnly; Path=/')
      expect(post.headers.get('x-trace-id')).toBe('proxy-write')
      const remove = await fetch(url, { method: 'DELETE',
        headers: { Origin: site.origin, Cookie: cookie, 'X-CSRF-Token': 'synthetic-write' } })
      expect(remove.status).toBe(200)
      expect(remove.headers.get('set-cookie')).toContain('Max-Age=0')
      expect(writes).toEqual(['POST', 'DELETE'])
      const res = await fetch(new URL('/api/missing?x=1', site), { headers: { Origin: new URL(site).origin } })
      expect(res.status).toBe(404)
      expect(res.headers.get('content-type')).toBe('application/json')
      expect(res.headers.get('x-trace-id')).toBe('proxy-test')
      expect(await res.json()).toEqual({ url: '/missing?x=1', origin: new URL(site).origin, host: new URL(site).host })
    } finally {
      await server.close()
      upstream.close()
    }
  })
})
