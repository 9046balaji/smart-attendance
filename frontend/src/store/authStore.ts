import { create } from 'zustand'
import { persist, devtools } from 'zustand/middleware'
import { api } from '@/api/client'
import { setToken, clearToken } from '@/api/client'
import { adaptAccessToken, adaptAuthUser } from '@/api/adapters'
import { ENDPOINTS } from '@/api/endpoints'
import type { AuthUser, LoginCredentials } from '@/types/api'
import { track } from '@/utils/telemetry'

interface AuthState {
  user: AuthUser | null
  token: string | null
  role: Role | null
  isAuthenticated: boolean
  isLoading: boolean
  hasHydrated: boolean

  login: (credentials: LoginCredentials) => Promise<void>
  studentLogin: (studentId: string, dob: string) => Promise<void>
  logout: () => Promise<void>
  refreshToken: () => Promise<void>
  checkAuth: () => Promise<void>
  setUser: (user: AuthUser) => void
  setHasHydrated: (value: boolean) => void
}

type Role = AuthUser['role']

const decodeJwtRole = (token: string): Role | null => {
  try {
    const payloadPart = token.split('.')[1]
    if (!payloadPart) return null
    const base64 = payloadPart.replace(/-/g, '+').replace(/_/g, '/')
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
    const parsed = JSON.parse(atob(padded)) as { role?: Role }
    return parsed.role ?? null
  } catch {
    return null
  }
}

export const useAuthStore = create<AuthState>()(
  devtools(
    persist(
      (set, get) => ({
        user: null,
        token: null,
        role: null,
        isAuthenticated: false,
        isLoading: false,
        hasHydrated: false,

        login: async (credentials: LoginCredentials) => {
          set({ isLoading: true })
          try {
            const formData = new FormData()
            formData.append('username', credentials.username)
            formData.append('password', credentials.password)

            const response = await api.post(ENDPOINTS.AUTH.LOGIN, formData, {
              headers: { 'Content-Type': 'multipart/form-data' },
            })

            const access_token = adaptAccessToken(response.data, 'auth.login')
            set({ token: access_token })
            setToken(access_token)

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get(ENDPOINTS.AUTH.ME)
            const user = adaptAuthUser(userResponse.data, 'auth.me')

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
            const response = await api.post('/api/v1/student/login', {
              student_id: studentId,
              dob,
            })

            const access_token = adaptAccessToken(response.data, 'student.login')
            set({ token: access_token })
            setToken(access_token)

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get('/api/v1/student/me')
            const user = adaptAuthUser(userResponse.data, 'student.me')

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
          track('auth.logout')
          try {
            await api.post('/auth/logout')
          } catch {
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
          const { token, role } = get()
          if (!token) return
          
          try {
            api.defaults.headers.common.Authorization = `Bearer ${token}`
            const tokenRole = role ?? decodeJwtRole(token)
            const primaryEndpoint = tokenRole === 'student' ? '/api/v1/student/me' : ENDPOINTS.AUTH.ME
            let response

            try {
              response = await api.get(primaryEndpoint)
            } catch {
              // Fallback endpoint helps when persisted role is stale or missing.
              response = await api.get(primaryEndpoint === ENDPOINTS.AUTH.ME ? '/api/v1/student/me' : ENDPOINTS.AUTH.ME)
            }

            const user = adaptAuthUser(response.data, 'auth.me')
            set({
              user,
              role: user.role,
              isAuthenticated: true,
            })
          } catch {
            get().logout()
          }
        },

        refreshToken: async () => {
          try {
            const response = await api.post(ENDPOINTS.AUTH.REFRESH)
            const access_token = adaptAccessToken(response.data, 'auth.refresh')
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

        setHasHydrated: (value: boolean) => {
          set({ hasHydrated: value })
        },
      }),
      {
        name: 'auth-storage',
        partialize: (state) => ({
          token: state.token,
          role: state.role,
          isAuthenticated: state.isAuthenticated,
        }),
        onRehydrateStorage: () => (state) => {
          if (state?.token) {
            // Re-populate the dedicated access_token key so the request interceptor
            // can always find it via getToken(), regardless of how the page was opened.
            setToken(state.token)
            api.defaults.headers.common.Authorization = `Bearer ${state.token}`
            useAuthStore.setState({
              token: state.token,
              role: state.role ?? decodeJwtRole(state.token),
              isAuthenticated: true,
            })
          }
          state?.setHasHydrated(true)
        },
      }
    )
  )
)