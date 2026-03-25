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
          const { token } = get()
          if (!token) return
          
          try {
            api.defaults.headers.common.Authorization = `Bearer ${token}`
            const response = await api.get(ENDPOINTS.AUTH.ME)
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
      }),
      {
        name: 'auth-storage',
        partialize: (state) => ({ token: state.token }),
      }
    )
  )
)