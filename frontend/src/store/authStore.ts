import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { User, AuthResponse } from '@/types/api'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'

interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (data: AuthResponse) => void;
  logout: () => void;
  refreshToken: () => Promise<void>;
  checkAuth: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      token: null,
      isAuthenticated: false,
      login: (data) => set({ user: data.user, token: data.access_token, isAuthenticated: true }),
      logout: () => {
        localStorage.removeItem('auth-storage')
        set({ user: null, token: null, isAuthenticated: false })
      },
      refreshToken: async () => {
        try {
          const res = await api.post(ENDPOINTS.AUTH.REFRESH)
          set({ token: res.data.access_token })
        } catch (error) {
          get().logout()
          throw error
        }
      },
      checkAuth: () => {
        const state = get()
        if (!state.token) {
          set({ isAuthenticated: false, user: null })
        }
      }
    }),
    {
      name: 'auth-storage',
    }
  )
)