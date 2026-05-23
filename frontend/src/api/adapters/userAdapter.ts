import type {
  AuthUser,
  Role,
  StaffMeResponse,
  StaffUserResponse,
  StudentMeResponse,
  User,
} from '@/types/api'
import {
  optionalBoolean,
  optionalString,
  optionalStringArray,
  requiredString,
  toObject,
} from './utils'

const ROLE_VALUES = ['superadmin', 'admin', 'faculty', 'viewer', 'student'] as const satisfies readonly Role[]

function normalizeRole(rawRole: unknown): Role {
  const value = rawRole == null ? '' : String(rawRole)
  return (ROLE_VALUES.includes(value as Role) ? value : 'viewer') as Role
}

function normalizeDisplayName(raw: Record<string, unknown>): string {
  const candidate =
    optionalString(raw, 'displayName') ??
    optionalString(raw, 'full_name') ??
    optionalString(raw, 'name') ??
    optionalString(raw, 'username')

  return candidate || 'User'
}

export function adaptUser(raw: unknown, context = 'user'): User {
  const data = toObject(raw, context)
  const displayName = normalizeDisplayName(data)

  // Accept student_id, user_id, or id — whichever the backend returns
  const id =
    optionalString(data, 'id') ??
    optionalString(data, 'student_id') ??
    optionalString(data, 'user_id') ??
    requiredString(data, 'id', context) // still throw with a clear message if truly absent

  return {
    id,
    username: optionalString(data, 'username') ?? displayName,
    email: optionalString(data, 'email'),
    displayName,
    role: normalizeRole(data.role),
    is_active: optionalBoolean(data, 'is_active') ?? true,
    department: optionalString(data, 'department'),
    permissions: optionalStringArray(data, 'permissions'),
  }
}

export function adaptUsers(raw: unknown, context = 'users'): User[] {
  if (!Array.isArray(raw)) {
    throw new Error(`${context}: expected an array response`)
  }
  return raw.map((entry, index) => adaptUser(entry, `${context}[${index}]`))
}

export function adaptAuthUser(
  raw: StaffMeResponse | StudentMeResponse | StaffUserResponse | unknown,
  context = 'auth user'
): AuthUser {
  const user = adaptUser(raw, context)
  return {
    id: user.id,
    username: user.username,
    email: user.email,
    displayName: user.displayName,
    role: user.role,
    is_active: user.is_active,
    department: user.department,
    permissions: user.permissions,
  }
}

export function adaptAccessToken(raw: unknown, context = 'auth token response'): string {
  const data = toObject(raw, context)
  return requiredString(data, 'access_token', context)
}

/**
 * Dedicated normaliser for student /me responses.
 * The student login endpoint uses different field names (student_id, full_name)
 * and the role is always 'student'.
 */
export function adaptStudentAuthUser(
  raw: unknown,
  context = 'student auth user'
): AuthUser {
  const data = toObject(raw, context)
  const id =
    optionalString(data, 'student_id') ??
    optionalString(data, 'id') ??
    requiredString(data, 'student_id', context) // clear error message
  const name =
    optionalString(data, 'name') ??
    optionalString(data, 'full_name') ??
    optionalString(data, 'displayName') ??
    'Student'
  return {
    id,
    username: optionalString(data, 'username') ?? id,
    displayName: name,
    role: 'student', // trust the login endpoint, not the field
    is_active: optionalBoolean(data, 'is_active') ?? true,
    department: optionalString(data, 'department'),
    permissions: [],
  }
}
