import { ROLES, ROLE_PAGES } from '@/utils/constants'
import type { Role } from '@/types/api'

export const canAccess = (role: string, page: string): boolean => {
  const allowedPages = ROLE_PAGES[role as Role]
  return allowedPages ? allowedPages.includes(page) : false
}

export const getAccessiblePages = (role: string): string[] => {
  return ROLE_PAGES[role as Role] || []
}

export const getAllowedRolesForPage = (page: string): Role[] => {
  const roles = (Object.keys(ROLE_PAGES) as Role[]).filter((role) => ROLE_PAGES[role].includes(page))
  return roles
}

export const isAdminRole = (role: string): boolean => {
  return ['superadmin', 'admin'].includes(role)
}

export const isSuperAdmin = (role: string): boolean => {
  return role === 'superadmin'
}

export const getRoleLabel = (role: string): string => {
  return ROLES[role as keyof typeof ROLES]?.label || role
}

export const getRoleColor = (role: string): string => {
  return ROLES[role as keyof typeof ROLES]?.color || 'bg-gray-500'
}