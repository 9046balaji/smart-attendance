import { create } from 'zustand'
import { persist, devtools } from 'zustand/middleware'
import { api } from '@/api/client'
import { setToken, clearToken, setRefreshToken, clearRefreshToken } from '@/api/client'
import { adaptAccessToken, adaptAuthUser, adaptStudentAuthUser } from '@/api/adapters'
import { ENDPOINTS } from '@/api/endpoints'
import type { AuthUser, LoginCredentials } from '@/types/api'
import { track } from '@/utils/telemetry'
import { decodeTokenRole, isTokenExpired } from '@/utils/jwt'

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
  checkAuth: () => Promise<void>
  setUser: (user: AuthUser) => void
  setHasHydrated: (value: boolean) => void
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

            const access_token = adaptAccessToken(response.data)
            const refresh_token = response.data?.refresh_token
            set({ token: access_token })
            setToken(access_token)
            if (refresh_token) {
              setRefreshToken(refresh_token)
            }

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get(ENDPOINTS.AUTH.ME)
            let user;
            try {
              user = adaptAuthUser(userResponse.data)
            } catch (err) {
              console.error('[AuthStore] Failed to adapt user profile:', err, userResponse.data);
              throw new Error('Incompatible user profile data received from server');
            }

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
            const response = await api.post(ENDPOINTS.STUDENT_PORTAL.LOGIN, {
              student_id: studentId,
              dob,
            })

            const access_token = adaptAccessToken(response.data)
            const refresh_token = response.data?.refresh_token as string | undefined
            set({ token: access_token })
            setToken(access_token)
            if (refresh_token) {
              setRefreshToken(refresh_token)
            }

            api.defaults.headers.common.Authorization = `Bearer ${access_token}`

            const userResponse = await api.get(ENDPOINTS.STUDENT_PORTAL.ME)
            let user;
            try {
              user = adaptStudentAuthUser(userResponse.data)
            } catch (err) {
              console.error('[AuthStore] Failed to adapt student profile:', err, userResponse.data);
              throw new Error('Incompatible student profile data received from server');
            }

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
          track('auth.logout');
          const { role } = get();
          const logoutUrl = role === 'student'
            ? '/api/v1/student/logout'
            : ENDPOINTS.AUTH.LOGOUT;

          // 1. Immediately and synchronously clear token storage & HTTP Authorization header
          clearToken();
          clearRefreshToken();
          api.defaults.headers.common.Authorization = '';

          // 2. Synchronously reset Zustand store state
          set({
            user: null,
            token: null,
            role: null,
            isAuthenticated: false,
            isLoading: false,
          });

          // 3. Dispatch global auth:logout event for listeners
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new Event('auth:logout'));
          }

          // 4. Best-effort backend notification (non-blocking)
          try {
            await api.post(logoutUrl);
          } catch {
            // Ignore server-side logout errors
          }
        },

        checkAuth: async () => {
          const { token, role } = get()
          if (!token) return

          // Check local token expiry before making network calls
          if (isTokenExpired(token)) {
            get().logout()
            return
          }
          
          try {
            api.defaults.headers.common.Authorization = `Bearer ${token}`
            const tokenRole = role ?? (decodeTokenRole(token) as Role | null)
            const isStudentSession = tokenRole === 'student'
            const primaryEndpoint = isStudentSession
              ? ENDPOINTS.STUDENT_PORTAL.ME
              : ENDPOINTS.AUTH.ME

            let response
            try {
              response = await api.get(primaryEndpoint)
            } catch {
              // Do not fall back to the wrong role's endpoint.
              // Student hitting /auth/me => 401 => infinite logout loop.
              if (isStudentSession) {
                get().logout()
                return
              }
              // Staff: try student endpoint only if role was genuinely ambiguous
              response = await api.get(ENDPOINTS.STUDENT_PORTAL.ME)
            }

            let user;
            try {
              user = isStudentSession
                ? adaptStudentAuthUser(response.data)
                : adaptAuthUser(response.data);
            } catch (err) {
              console.error('[AuthStore] Data adaptation failed during checkAuth:', err, response.data);
              get().logout();
              return;
            }
            set({
              user,
              role: user.role,
              isAuthenticated: true,
            })
          } catch {
            get().logout()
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
              role: state.role ?? (decodeTokenRole(state.token) as Role | null),
              isAuthenticated: true,
            })
          }
          state?.setHasHydrated(true)
        },
      }
    )
  )
)