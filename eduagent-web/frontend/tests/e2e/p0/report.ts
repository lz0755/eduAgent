import type { FullConfig, FullResult, Reporter, Suite, TestCase, TestResult } from '@playwright/test/reporter'
import { createHash } from 'node:crypto'
import { mkdirSync, readdirSync, writeFileSync, existsSync, readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { checkpoint, jointDirectory, type Observation } from './traffic'

function git(...args: string[]) {
  try { return execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim() }
  catch { return null }
}
function buildDigest() {
  if (!existsSync('dist/index.html')) return null
  const sha = createHash('sha256')
  const files = readdirSync('dist', { recursive: true, encoding: 'utf8' })
    .map(path => path.replaceAll('\\', '/')).sort()
  for (const file of files.filter(name => /\.(?:html|js|css|map|json)$/.test(name))) {
    sha.update(file + '\0').update(readFileSync(join('dist', file)))
  }
  return sha.digest('hex')
}

export default class P0Reporter implements Reporter {
  dir: string
  mode: string
  id: string
  planned = 0
  cases: Array<Record<string, unknown>> = []
  browser: string | null = null
  constructor(options: { id: string, mode: string }) {
    this.id = options.id
    this.mode = options.mode
    this.dir = join('artifacts', 'P0', this.id)
  }
  onBegin(_: FullConfig, suite: Suite) {
    this.planned = suite.allTests().length
    mkdirSync(join(this.dir, 'ui'), { recursive: true })
    console.log('P0.1 evidence', this.dir)
  }
  onTestEnd(test: TestCase, result: TestResult) {
    const [size, role, sample] = test.titlePath().slice(-3)
    const evidence: string[] = []
    let http: unknown[] = []
    for (const attachment of result.attachments) {
      if (attachment.name === 'observations' && attachment.body) {
        const observations = JSON.parse(attachment.body.toString())
        this.browser = observations.browser
        http = observations.http
      }
      if (this.mode === 'mock' && attachment.contentType === 'image/png' && attachment.body) {
        const file = 'ui/' + test.id + '-' + attachment.name + '.png'
        writeFileSync(join(this.dir, file), attachment.body)
        evidence.push(file)
      }
    }
    const blocked = result.errors.some(err => err.message?.includes('BLOCKED'))
    const status = blocked ? 'BLOCKED' : result.status === 'passed' ? 'PASS'
      : result.status === 'skipped' ? 'NOT_RUN' : 'FAIL'
    this.cases.push({ case_id: this.mode === 'mock' ? 'F0-01' : 'J0-01', sample_id: test.id,
      role, viewport: size, mode: this.mode, action: sample?.split(' → ')[0],
      expected: sample?.split(' → ')[1], actual: result.status, status, http, evidence })
  }
  async onEnd(result: FullResult) {
    const passed = this.cases.filter(c => c.status === 'PASS').length
    const head = git('rev-parse', 'HEAD')
    const clean = git('status', '--porcelain', '--untracked-files=all', '--', '.') === ''
    const json = (name: string, data: object) =>
      writeFileSync(join(this.dir, name + '.json'), JSON.stringify(data, null, 2) + '\n')
    let audit = 'NOT_RUN'
    let runtime: string | null = null
    if (this.mode === 'api' && process.env.P0_JOINT_DIR) {
      let folder: string | undefined
      try {
        folder = jointDirectory()!
        if (result.status !== 'passed') {
          audit = 'BLOCKED'
        } else {
          if (passed !== this.planned || !existsSync(join(folder, 'restore-1280.done'))
            || !existsSync(join(folder, 'restore-390.done'))) throw Error('缺少完整撤权回归')
          const rows = this.cases.flatMap(c => c.http as Observation[])
          writeFileSync(join(folder, 'http.json'), JSON.stringify(rows), { flag: 'wx' })
          await checkpoint(folder, 'audit')
          const summary = JSON.parse(readFileSync(join(folder, 'audit.json'), 'utf8'))
          if (summary.fixture !== process.env.P0_FIXTURE_VERSION || summary.schema_sha256 !== process.env.SCHEMA_SHA256
            || summary.matched !== rows.length || summary.active_sessions !== 0 || summary.revoked_denials !== 2) {
            throw Error('审计计数不一致')
          }
          runtime = summary.runtime_sha
          json('audit', summary)
          audit = 'MATCHED'
        }
      } catch {
        audit = 'FAIL'
        console.error('J0-01 未能完成独立撤权及审计核验，请检查测试进程和本次目录')
      } finally {
        if (folder && audit !== 'MATCHED' && !existsSync(join(folder, 'abort'))) {
          writeFileSync(join(folder, 'abort'), '', { flag: 'wx' })
        }
      }
    }
    json('manifest', {
      task: 'P0.1', run_id: this.id, mode: this.mode, fe_sha: clean ? head : null,
      working_base: head, be_sha: this.mode !== 'api' ? null : process.env.P0_JOINT_DIR ? runtime : process.env.BE_SHA ?? null,
      contract_be_sha: this.mode === 'api' ? process.env.BE_SHA ?? null : null,
      schema_sha256: process.env.SCHEMA_SHA256 ?? null, contract_version: process.env.CONTRACT_VERSION ?? null,
      dist_sha256: buildDigest(), site: 'vite dev', browser: this.browser, os: process.platform,
      node: process.version, timezone: 'Asia/Shanghai', locale: 'zh-CN',
      sample_version: this.mode === 'mock' ? 'p0-local-1' : process.env.P0_FIXTURE_VERSION ?? null,
      lock_sha256: createHash('sha256').update(readFileSync('package-lock.json')).digest('hex'),
      viewports: [...new Set(this.cases.map(c => c.viewport))]
    })
    writeFileSync(join(this.dir, 'cases.jsonl'), this.cases.map(c => JSON.stringify(c)).join('\n') + '\n')
    json('results', { runner: audit === 'FAIL' ? 'failed' : result.status, audit,
      planned: this.planned, actual: this.cases.filter(c => c.status !== 'NOT_RUN').length, passed,
      failed: this.cases.filter(c => c.status === 'FAIL').map(c => c.sample_id),
      blocked: this.cases.filter(c => c.status === 'BLOCKED').map(c => c.sample_id),
      skipped: this.cases.filter(c => c.status === 'NOT_RUN').map(c => c.sample_id),
      F: this.mode !== 'mock' ? 'NOT_RUN' : passed < this.planned ? 'FAIL' : 'BLOCKED',
      J: this.mode !== 'api' ? 'NOT_RUN' : audit === 'FAIL' || this.cases.some(c => c.status === 'FAIL') ? 'FAIL' : 'BLOCKED',
      gate: 'NOT_RUN', scope: '仅浏览器分项。契约、构建、范围与配对审查另记。' })
    writeFileSync(join(this.dir, 'review.md'), [
      '# P0.1 浏览器运行记录', '', this.id, '',
      '执行 npm run test:e2e:' + this.mode + '，通过 ' + passed + ' / ' + this.planned + '。',
      '一次性测试库撤权及审计核对为 ' + audit + '。',
      '结果见 cases.jsonl。无人工签核。缺受信契约与配对证据时保留阻塞。',
      '关联 F0-01、J0-01、B0-01 至 B0-04。回退与修复记录见 docs/tasks/P0.1/milestone。', ''
    ].join('\n'))
    if (audit === 'FAIL') return { status: 'failed' as const }
  }
}
