// P0 消费方假设见 milestone/设计.md，正式版须由发布包验证。
export type Role = 'learner' | 'teacher'
export interface Membership {
  course_id: string
  class_id: string
  role: Role
  permission_revision: number
  course_name?: string
  class_name?: string
}
export interface Identity {
  account_id: string
  memberships: Membership[]
  csrf_token: string
}
export interface Topic {
  topic_id: string
  title: string
  prerequisites: string[]
}

export const roleText: Record<Role, string> = { learner: '学员', teacher: '教师' }
export function keyOf(m: Membership) {
  return JSON.stringify([m.course_id, m.class_id, m.role, m.permission_revision])
}
export function labelOf(m: Membership) {
  return [m.course_name ?? m.course_id, m.class_name ?? m.class_id, roleText[m.role]].join(' · ')
}
export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
function text(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}
function identifier(value: unknown): value is string {
  return text(value) && value !== '.' && value !== '..' && !/[\x00-\x1f]/.test(value)
}
function member(value: unknown): Membership {
  if (!record(value) || !identifier(value.course_id) || !identifier(value.class_id)
    || (value.role !== 'learner' && value.role !== 'teacher')
    || typeof value.permission_revision !== 'number' || !Number.isSafeInteger(value.permission_revision)
    || value.permission_revision < 0
    || (value.course_name !== undefined && !text(value.course_name))
    || (value.class_name !== undefined && !text(value.class_name))) throw Error()
  const { course_id, class_id, course_name, class_name, role, permission_revision } = value
  return { course_id, class_id, course_name, class_name, role, permission_revision }
}
export function identity(value: unknown): Identity {
  if (!record(value) || !identifier(value.account_id) || !Array.isArray(value.memberships)
    || !text(value.csrf_token) || !/^[!-~]+$/.test(value.csrf_token)) throw Error()
  const memberships = value.memberships.map(member)
  if (new Set(memberships.map(keyOf)).size !== memberships.length) throw Error()
  return { account_id: value.account_id, memberships, csrf_token: value.csrf_token }
}
export function topicsFor(m: Membership, value: unknown): Topic[] {
  if (!record(value) || value.course_id !== m.course_id || value.class_id !== m.class_id
    || !Array.isArray(value.topics)) throw Error()
  const topics: Topic[] = value.topics.map((row: unknown) => {
    if (!record(row) || !identifier(row.topic_id) || !text(row.title)
      || !Array.isArray(row.prerequisites) || !row.prerequisites.every(identifier)) throw Error()
    return { topic_id: row.topic_id, title: row.title, prerequisites: row.prerequisites }
  })
  const ids = new Set(topics.map(t => t.topic_id))
  if (ids.size !== topics.length || topics.some(t =>
    t.prerequisites.some(p => p === t.topic_id || !ids.has(p)))) throw Error()
  return topics
}
