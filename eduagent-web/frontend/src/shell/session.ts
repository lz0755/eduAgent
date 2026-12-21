import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { api, problem, type Issue } from './http'
import { keyOf, type Identity, type Membership, type Topic } from './types'

type Phase = 'checking' | 'guest' | 'signingIn' | 'ready' | 'signingOut' | 'blocked' | 'hidden'
type Load = 'idle' | 'loading' | 'done' | 'failed'

// 取消只节约网络。即使传输层没有遵守 signal，旧任务也无法提交任何结果。
function reader() {
  let current: AbortController | undefined
  function clear() {
    current?.abort()
    current = undefined
  }
  function start() {
    clear()
    const ticket = new AbortController()
    current = ticket
    return { signal: ticket.signal, latest: () => current === ticket }
  }
  return { clear, start }
}

export const useSession = defineStore('session', () => {
  const phase = ref<Phase>('checking')
  const user = shallowRef<Omit<Identity, 'csrf_token'> | null>(null)
  const active = shallowRef<Membership | null>(null)
  const topics = shallowRef<Topic[]>([])
  const load = ref<Load>('idle')
  const issue = shallowRef<Issue | null>(null)
  const authRead = reader()
  const topicRead = reader()
  let csrf = ''
  let epoch = 0
  let writing = false
  let covered = false
  let pendingNotice: Issue | null = null
  let justSignedIn = false

  function clearCourse() {
    epoch++
    topicRead.clear()
    active.value = null
    topics.value = []
    load.value = 'idle'
    issue.value = null
  }
  function reset(next: Phase, notice: Issue | null = null) {
    clearCourse()
    authRead.clear()
    user.value = null
    csrf = ''
    phase.value = next
    issue.value = notice
  }

  async function restore() {
    covered = false
    if (writing) return
    if (pendingNotice) {
      reset('blocked', pendingNotice)
      return
    }
    reset('checking')
    const read = authRead.start()
    try {
      const me = await api.me(read.signal)
      if (!read.latest()) return
      justSignedIn = false
      csrf = me.csrf_token
      user.value = { account_id: me.account_id, memberships: me.memberships }
      phase.value = 'ready'
    } catch (error) {
      if (!read.latest()) return
      const fault = problem(error)
      if (!fault.invalidResponse && fault.status === 401) {
        reset('guest', justSignedIn ? { ...fault, message: '登录会话未生效，请重新登录。' } : null)
        justSignedIn = false
      } else reset('blocked', fault)
    }
  }

  let updates: BroadcastChannel | undefined
  function synchronize(verify: () => void) {
    if (typeof BroadcastChannel === 'undefined') return
    updates = new BroadcastChannel('eduagent-session')
    updates.onmessage = verify
    return () => {
      updates?.close()
      updates = undefined
    }
  }

  async function changeSession(action: 'login' | 'logout', account = '') {
    if ((action === 'login' && !api.login) || writing || (action === 'login' ? phase.value !== 'guest' : phase.value !== 'ready')) return
    const token = csrf
    const login = action === 'login'
    writing = true
    reset(login ? 'signingIn' : 'signingOut')
    let succeeded = false
    try {
      if (login) await api.login!(account)
      else await api.logout(token)
      succeeded = true
      justSignedIn = login
    } catch (error) {
      const fault = problem(error)
      if (login && !fault.invalidResponse && [401, 403, 422].includes(fault.status ?? 0)) {
        const message = fault.status === 403
          ? '登录来源未获允许，请从指定的工作台地址进入。'
          : '登录未成功，请核对账号。'
        reset('guest', { ...fault, message })
      } else {
        const recovery = login ? '登录结果尚未确认，请核验会话后再操作。'
          : '本地内容已隐藏，服务器注销尚未确认。请重新核验会话。'
        // 未确认的写入独立于页面代次，自动恢复不能让旧会话再次可见。
        pendingNotice = { ...fault, message: (fault.invalidResponse ? '接口响应异常。' : '') + recovery }
        reset('blocked', pendingNotice)
      }
    } finally {
      writing = false
    }
    if (succeeded || pendingNotice) updates?.postMessage('check')
    if (covered || !succeeded) return
    if (login) await restore()
    else reset('guest')
  }

  async function recheck() {
    if (writing) return
    pendingNotice = null
    await restore()
  }

  async function select(target: Membership) {
    if (phase.value !== 'ready') return
    const member = user.value?.memberships.find(m => keyOf(m) === keyOf(target))
    if (!member) return
    clearCourse()
    active.value = member
    load.value = 'loading'
    const owner = epoch
    const read = topicRead.start()
    const current = () => owner === epoch && read.latest()
    try {
      const rows = await api.topics(member, read.signal)
      if (!current()) return
      topics.value = rows
      load.value = 'done'
    } catch (error) {
      if (!current()) return
      const fault = problem(error)
      if (fault.invalidResponse) reset('blocked', fault)
      else if (fault.status === 401) reset('guest', fault)
      else if ([403, 404, 409].includes(fault.status ?? 0)) reset('blocked', fault)
      else {
        load.value = 'failed'
        issue.value = fault
      }
    }
  }
  function hide() {
    covered = true
    reset('hidden')
  }
  return {
    phase, user, active, load, topics, issue, select, restore, recheck, hide, clearCourse, synchronize,
    login: (account: string) => changeSession('login', account),
    logout: () => changeSession('logout')
  }
})
