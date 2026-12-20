import { identity, record, topicsFor, type Membership } from './types'

export interface Issue {
  message: string
  status?: number
  retryable?: boolean
  invalidResponse?: boolean
  trace?: string
  operation?: string
}
const messages: Record<number, string> = {
  401: '会话已失效，请重新登录。',
  403: '当前身份无权访问，请重新核对课程。',
  404: '内容不可用，请重新选择课程。',
  409: '信息已更新，请重新核对身份与班级。',
  422: '请核对输入后再试。',
  503: '服务暂时不可用，请稍后重试。'
}
export class ApiFault extends Error {
  constructor(readonly issue: Issue) { super(issue.message) }
}
export function problem(error: unknown): Issue {
  return error instanceof ApiFault ? error.issue : { message: '操作未完成，请重新核验。' }
}
type Options = { signal?: AbortSignal } & (
  { method: 'GET' } | { method: 'POST', body: string } | { method: 'DELETE', csrf: string }
)

async function request<T>(path: string, options: Options, decode: (data: unknown) => T): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (options.method === 'DELETE') headers.set('X-CSRF-Token', options.csrf)
  if (options.method === 'POST') headers.set('Content-Type', 'application/json')
  const timeout = AbortSignal.timeout(12000)
  const signal = options.signal ? AbortSignal.any([timeout, options.signal]) : timeout
  const operation = crypto.randomUUID()
  let response: Response
  try {
    response = await fetch('/api' + path, {
      signal, method: options.method, headers, credentials: 'same-origin',
      cache: 'no-store', redirect: 'error',
      body: options.method === 'POST' ? options.body : undefined
    })
  } catch {
    throw new ApiFault({ operation, retryable: true, message: timeout.aborted
      ? '请求超时，请稍后重试。' : '服务连接失败，请检查网络后重试。' })
  }

  const { status } = response
  const traceId = response.headers.get('X-Trace-Id') ?? ''
  const trace = /^[a-zA-Z0-9._:-]{1,128}$/.test(traceId) ? traceId : undefined
  if (status >= 500 && !trace) {
    throw new ApiFault({ status, operation, retryable: true, message: messages[503]! })
  }
  try {
    if (!trace || response.headers.get('Content-Type')?.split(';')[0]?.trim().toLowerCase() !== 'application/json') {
      throw Error()
    }
    const data: unknown = await response.json()
    if (status === 200) return decode(data)
    if (status < 400 || !record(data) || data.trace_id !== trace
      || typeof data.code !== 'string' || !data.code.trim() || typeof data.retryable !== 'boolean') throw Error()
    const message = status === 503 && !data.retryable
      ? '服务暂时不可用，请联系管理员。'
      : messages[status] ?? (data.retryable ? '请求未完成，请稍后重试。' : '请求未完成，请核对当前选择。')
    throw new ApiFault({ status, trace, retryable: data.retryable, message })
  } catch (error) {
    if (error instanceof ApiFault) throw error
    const timedOut = timeout.aborted || (error instanceof Error && error.name === 'TimeoutError')
    if (timedOut || error instanceof TypeError || (error instanceof Error && error.name === 'AbortError')) {
      throw new ApiFault({ status, trace, operation: trace ? undefined : operation, retryable: true,
        message: timedOut ? '请求超时，请稍后重试。' : '服务连接失败，请检查网络后重试。' })
    }
    throw new ApiFault({ status, trace, operation: trace ? undefined : operation,
      invalidResponse: true, message: '接口响应异常，已停止显示相关数据。' })
  }
}

function receipt(data: unknown) {
  // Receipt 允许省略默认值 ok，显式提供时只能为 true。
  if (!record(data) || Object.keys(data).some(key => key !== 'ok') || ('ok' in data && data.ok !== true)) {
    throw Error()
  }
}
export const api = {
  me: (signal: AbortSignal) => request('/me', { method: 'GET', signal }, identity),
  login: import.meta.env.DEV ? (account: string) => request('/sessions', {
    method: 'POST', body: JSON.stringify({ demo_account: account })
  }, receipt) : undefined,
  logout: (csrf: string) => request('/sessions', { method: 'DELETE', csrf }, receipt),
  topics: (m: Membership, signal: AbortSignal) =>
    request('/courses/' + encodeURIComponent(m.course_id) + '/topics?' +
      new URLSearchParams({ class_id: m.class_id }), { method: 'GET', signal }, data => topicsFor(m, data))
}
