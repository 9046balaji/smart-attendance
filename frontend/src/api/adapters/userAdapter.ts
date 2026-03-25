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

  return {
    id: requiredString(data, 'id', context),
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
