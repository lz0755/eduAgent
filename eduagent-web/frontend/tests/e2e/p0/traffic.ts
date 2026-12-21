import { randomUUID } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { isAbsolute, join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import type { Membership, Role } from '../../../src/shell/types'

export type Target = 'A' | 'B'
export type Classes = Partial<Record<Target, Membership>>
export interface Observation {
  role: Role
  method: string
  path: string
  status: number
  trace: string
  target?: Target
  revision?: number
}

// 仅记录固定路径模板与本次 /me 返回的班级别名。未知请求也要参与序列校验。
export function classify(url: URL, classes: Classes, origin: string) {
  if (url.origin !== origin) return { path: 'unexpected' }
  if (!/^\/api(?:\/|$)/.test(url.pathname)) return null
  if (!url.search && ['/api/me', '/api/sessions'].includes(url.pathname)) return { path: url.pathname }
  const params = url.searchParams
  for (const target of ['A', 'B'] as const) {
    const member = classes[target]
    if (member && url.pathname === '/api/courses/' + encodeURIComponent(member.course_id) + '/topics'
      && params.size === 1 && params.get('class_id') === member.class_id) {
      return { path: '/api/courses/{id}/topics', target, revision: member.permission_revision }
    }
  }
  return { path: 'unexpected' }
}

export function describeRequest(row: Observation) {
  return [row.method, row.path, row.target, row.status].filter(x => x !== undefined).join(' ')
}

export function validTraces(rows: Pick<Observation, 'trace'>[]) {
  return rows.length > 0 && rows.every(r => r.trace && r.trace !== 'no-trace')
    && new Set(rows.map(r => r.trace)).size === rows.length
}

// Playwright 按筛选结果计算计划数，不能用它证明完整联调覆盖了所有组合。
export function completeSuite(cases: Record<string, unknown>[]) {
  return cases.length === 6 && ['1280x800', '390x844'].every(viewport =>
    ['学员', '教师', '学员与教师'].every(role =>
      cases.some(c => c.viewport === viewport && c.role === role && c.status === 'PASS')))
}

type Ready = { fixture: string, schema_sha256: string, contract_version: string, runtime_sha: string }

export function matchesAudit(summary: Record<string, unknown>, ready: Ready, count: number) {
  return summary.fixture === ready.fixture && summary.schema_sha256 === ready.schema_sha256
    && summary.contract_version === ready.contract_version && summary.runtime_sha === ready.runtime_sha
    && summary.matched === count && summary.sessions === 8 && summary.active_sessions === 0
    && summary.revoked_denials === 2
}

// 只有显式指定本机测试目录时才参与撤权演练。目录由独立测试进程新建。
export function jointRun(phase: 'start' | 'check' = 'check') {
  if (phase === 'start') delete process.env.P0_JOINT_OWNER
  const folder = process.env.P0_JOINT_DIR
  if (!folder) return
  if (!isAbsolute(folder) || !existsSync(join(folder, 'ready.json'))) {
    throw Error('BLOCKED J0-01 一次性联调环境尚未就绪')
  }
  if (['abort', 'failed', 'audit.done'].some(file => existsSync(join(folder, file)))) {
    throw Error('BLOCKED J0-01 已结束的运行目录不能重复使用')
  }
  let ready: Ready
  try { ready = JSON.parse(readFileSync(join(folder, 'ready.json'), 'utf8')) }
  catch { throw Error('BLOCKED J0-01 无法读取联调就绪记录') }
  if (ready?.fixture !== 'p0-joint-1' || ready.fixture !== process.env.P0_FIXTURE_VERSION
    || !process.env.CONTRACT_VERSION?.trim() || !/^[a-f0-9]{64}$/.test(process.env.SCHEMA_SHA256 ?? '')
    || ready.schema_sha256 !== process.env.SCHEMA_SHA256 || ready.contract_version !== process.env.CONTRACT_VERSION
    || typeof ready.runtime_sha !== 'string' || !/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(ready.runtime_sha)) {
    throw Error('BLOCKED J0-01 联调环境缺少运行提交或与契约、样例不匹配')
  }
  // 首次接入时只应存在后端原子发布的 ready.json。工作进程继承本次标识，禁止接管中断的旧目录。
  const marker = join(folder, 'browser.run')
  try {
    if (phase === 'start') {
      if (readdirSync(folder).some(name => name !== 'ready.json')) throw Error()
      const owner = randomUUID()
      writeFileSync(marker, owner + ' ' + ready.runtime_sha, { flag: 'wx' })
      process.env.P0_JOINT_OWNER = owner
    } else if (!process.env.P0_JOINT_OWNER
      || readFileSync(marker, 'utf8') !== process.env.P0_JOINT_OWNER + ' ' + ready.runtime_sha) throw Error()
  } catch { throw Error('BLOCKED J0-01 联调目录已被使用或无法确认本次运行') }
  return { folder, ready }
}

export async function checkpoint(folder: string, name: string) {
  writeFileSync(join(folder, name + '.request'), '', { flag: 'wx' })
  const end = Date.now() + 10000
  while (!existsSync(join(folder, name + '.done'))) {
    if (Date.now() > end || existsSync(join(folder, 'failed'))) {
      throw Error('J0-01 联调方未确认 ' + name)
    }
    await sleep(100)
  }
}
