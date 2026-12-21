import { existsSync, readFileSync, writeFileSync } from 'node:fs'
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
export function classify(url: URL, classes: Classes) {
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

// 只有显式指定本机测试目录时才参与撤权演练。目录由独立测试进程新建。
export function jointDirectory() {
  const folder = process.env.P0_JOINT_DIR
  if (!folder) return
  if (!isAbsolute(folder) || !existsSync(join(folder, 'ready.json'))) {
    throw Error('BLOCKED J0-01 一次性联调环境尚未就绪')
  }
  if (['abort', 'failed', 'audit.done'].some(file => existsSync(join(folder, file)))) {
    throw Error('BLOCKED J0-01 已结束的运行目录不能重复使用')
  }
  const ready = JSON.parse(readFileSync(join(folder, 'ready.json'), 'utf8'))
  if (ready.fixture !== 'p0-joint-1' || ready.schema_sha256 !== process.env.SCHEMA_SHA256
    || ready.contract_version !== process.env.CONTRACT_VERSION) {
    throw Error('BLOCKED J0-01 一次性联调环境与契约不匹配')
  }
  return folder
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
