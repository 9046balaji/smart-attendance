import { useAuthStore } from '@/store/authStore'
import { ROLE_PAGES } from '@/utils/constants'
import type { AuthUser, Role } from '@/types/api'

type Page = typeof ROLE_PAGES.superadmin[number]

interface AuthHook {
  user: AuthUser | null
  role: Role | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (credentials: { username: string; password: string }) => Promise<void>
  logout: () => Promise<void>
  studentLogin: (studentId: string, dob: string) => Promise<void>
  canAccess: (page: Page) => boolean
  setUser: (user: AuthUser) => void
}

export const useAuth = (): AuthHook => {
  const store = useAuthStore()

  const canAccess = (page: Page): boolean => {
    if (!store.role) return false
    return (ROLE_PAGES as Record<Role, Page[]>)[store.role].includes(page)
  }

  return {
    user: store.user,
    role: store.role,
    isAuthenticated: store.isAuthenticated,
    isLoading: store.isLoading,
    login: store.login,
    logout: store.logout,
    studentLogin: store.studentLogin,
    canAccess,
    setUser: store.setUser,
  }
}