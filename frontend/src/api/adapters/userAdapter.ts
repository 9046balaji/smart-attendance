import { z } from 'zod';
import type {
  AuthUser,
  Role,
  User,
} from '@/types/api';

const ROLE_VALUES = ['superadmin', 'admin', 'faculty', 'viewer', 'student'] as const;

const UserSchema = z.object({
  id: z.string().or(z.object({ id: z.string() }).transform(v => v.id)).or(z.object({ student_id: z.string() }).transform(v => v.student_id)).or(z.object({ user_id: z.string() }).transform(v => v.user_id)).catch(() => String(Math.random())),
  username: z.string().optional(),
  email: z.string().optional().nullable().transform(v => v || undefined),
  displayName: z.string().optional(),
  full_name: z.string().optional(),
  name: z.string().optional(),
  role: z.string().optional(),
  is_active: z.boolean().optional().default(true),
  department: z.string().optional().nullable().transform(v => v || undefined),
  permissions: z.array(z.string()).optional(),
}).transform((data) => {
  const displayName = data.displayName ?? data.full_name ?? data.name ?? data.username ?? 'User';
  const roleValue = data.role ? String(data.role).toLowerCase() : '';
  const role: Role = ROLE_VALUES.includes(roleValue as Role) ? (roleValue as Role) : 'viewer';

  return {
    id: data.id,
    username: data.username ?? displayName,
    email: data.email,
    displayName,
    role,
    is_active: data.is_active,
    department: data.department,
    permissions: data.permissions ?? [],
  } as User;
});

export function adaptUser(raw: unknown): User {
  return UserSchema.parse(raw);
}

export function adaptUsers(raw: unknown): User[] {
  return z.array(UserSchema).catch([]).parse(raw);
}

export function adaptAuthUser(raw: unknown): AuthUser {
  return adaptUser(raw);
}

export function adaptAccessToken(raw: unknown): string {
  const schema = z.object({ access_token: z.string() });
  return schema.parse(raw).access_token;
}

export function adaptStudentAuthUser(raw: unknown): AuthUser {
  const StudentAuthSchema = z.object({
    id: z.string().optional(),
    student_id: z.string().optional(),
    name: z.string().optional(),
    full_name: z.string().optional(),
    displayName: z.string().optional(),
    username: z.string().optional(),
    is_active: z.boolean().optional().default(true),
    department: z.string().optional().nullable().transform(v => v || undefined),
  }).transform((data) => {
    const id = data.student_id ?? data.id ?? 'STU-UNKNOWN';
    const name = data.name ?? data.full_name ?? data.displayName ?? 'Student';
    return {
      id,
      username: data.username ?? id,
      displayName: name,
      role: 'student' as Role,
      is_active: data.is_active,
      department: data.department,
      permissions: [],
    } as AuthUser;
  });

  return StudentAuthSchema.parse(raw);
}
