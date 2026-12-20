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
} finally {
  await server.close()
}
console.log('静态制品检查通过', assets.length, hash.digest('hex'))
