import { useMemo } from 'react'
import { ROLES, ROLE_PAGES, VIEWER_BLOCKED_FIELDS } from '@/utils/constants'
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

// P2-15: Field-level and row-level role-based masking rules
export const canViewField = (role: string, field: string): boolean => {
  if (role === 'viewer') {
    return !VIEWER_BLOCKED_FIELDS.includes(field)
  }
  return true
}

export const canViewStudentRows = (role: string, page: string): boolean => {
  // Viewer can access aggregate dashboards but not detailed list records
  if (role === 'viewer' && ['students', 'attendance', 'override'].includes(page)) {
    return false
  }
  return true
}

export const useViewerPIIFilter = <T extends Record<string, unknown>>(data: T[] | undefined, role: string): T[] => {
  return useMemo(() => {
    if (!data) return []
    if (role !== 'viewer') return data

    return data.map((item) => {
      const copy = { ...item }
      VIEWER_BLOCKED_FIELDS.forEach((field) => {
        if (field in copy) {
          copy[field as keyof T] = '●●●●●●●●' as T[keyof T]
        }
      });
      return copy
    })
  }, [data, role])
}