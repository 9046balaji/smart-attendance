import { create } from 'zustand'
import { persist, devtools } from 'zustand/middleware'
import { api } from '@/api/client'
import { setToken, clearToken } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import type { AuthUser, LoginCredentials } from '@/types/api'

type AuthUserApi = Partial<AuthUser> & {
  full_name?: string
}

const normalizeAuthUser = (raw: AuthUserApi): AuthUser => {
  const name = (raw.name ?? raw.full_name ?? raw.username ?? 'User').toString().trim() || 'User'
  return {
    id: String(raw.id ?? ''),
    username: String(raw.username ?? name),
    email: raw.email,
    name,
    role: (raw.role ?? 'viewer') as AuthUser['role'],
    is_active: raw.is_active ?? true,
    department: raw.department,
    permissions: raw.permissions,
  }
}

interface AuthState {
  user: AuthUser | null
  token: string | null
  role: Role | null
  isAuthenticated: boolean
  isLoading: boolean

  login: (credentials: LoginCredentials) => Promise<void>
  studentLogin: (studentId: string, dob: string) => Promise<void>
  logout: () => Promise<void>
  refreshToken: () => Promise<void>
  checkAuth: () => Promise<void>
  setUser: (user: AuthUser) => void
}

type Role = AuthUser['role']

export const useAuthStore = create<AuthState>()(
  devtools(
    persist(
      (set, get) => ({
        user: null,
        token: null,
        role: null,
        isAuthenticated: false,
        isLoading: false,

        login: async (credentials: LoginCredentials) => {
          set({ isLoading: true })
          try {
            const formData = new FormData()
            formData.append('username', credentials.username)
            formData.append('password', credentials.password)

            const response = await api.post<{ access_token: string }>(ENDPOINTS.AUTH.LOGIN, formData, {
              headers: { 'Content-Type': 'multipart/form-data' },
            })

            const { access_token } = response.data
            set({ token: access_token })
            setToken(access_token)

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get<AuthUserApi>(ENDPOINTS.AUTH.ME)
            const user = normalizeAuthUser(userResponse.data)

            set({
              user,
              role: user.role,
              isAuthenticated: true,
              isLoading: false,
            })
          } catch (error) {
            set({ isLoading: false })
            throw error
          }
        },

        studentLogin: async (studentId: string, dob: string) => {
          set({ isLoading: true })
          try {
            const response = await api.post<{ access_token: string }>('/api/v1/student/login', {
              student_id: studentId,
              dob,
            })

            const { access_token } = response.data
            set({ token: access_token })
            setToken(access_token)

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get<AuthUserApi>('/api/v1/student/me')
            const user = normalizeAuthUser(userResponse.data)

            set({
              user,
              role: user.role,
              isAuthenticated: true,
              isLoading: false,
            })
          } catch (error) {
            set({ isLoading: false })
            throw error
          }
        },

        logout: async () => {
          try {
            await api.post('/auth/logout')
          } catch (error) {
            // Ignore logout errors
          } finally {
            api.defaults.headers.common.Authorization = ''
            set({
              user: null,
              token: null,
              role: null,
              isAuthenticated: false,
              isLoading: false,
            })
            clearToken()
          }
        },

        checkAuth: async () => {
          const { token } = get()
          if (!token) return
          
          try {
            api.defaults.headers.common.Authorization = `Bearer ${token}`
            const response = await api.get<AuthUserApi>(ENDPOINTS.AUTH.ME)
            const user = normalizeAuthUser(response.data)
            set({
              user,
              role: user.role,
              isAuthenticated: true,
            })
          } catch (error) {
            get().logout()
          }
        },

        refreshToken: async () => {
          try {
            const response = await api.post<{ access_token: string }>(ENDPOINTS.AUTH.REFRESH)
            const { access_token } = response.data
            set({ token: access_token })
            setToken(access_token)
            api.defaults.headers.common.Authorization = `Bearer ${access_token}`
          } catch (error) {
            throw error
          }
        },

        setUser: (user: AuthUser) => {
          set({ user, role: user.role, isAuthenticated: !!user })
        },
      }),
      {
        name: 'auth-storage',
        partialize: (state) => ({ token: state.token }),
      }
    )
  )
)