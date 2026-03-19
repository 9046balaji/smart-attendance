import { Role } from '@/types/api'

export const ROLE_TABS: Record<Role, string[]> = {
  superadmin: ['overview', 'attendance', 'sessions', 'override', 'students', 'timetable', 'summary', 'devices', 'users', 'audit'],
  admin: ['overview', 'attendance', 'sessions', 'override', 'students', 'timetable', 'summary', 'devices'],
  faculty: ['overview', 'attendance', 'sessions', 'override', 'timetable', 'summary'],
  viewer: ['overview', 'attendance', 'summary']
}

export const canAccessPage = (role: Role, page: string) => {
  return ROLE_TABS[role]?.includes(page) || false
}