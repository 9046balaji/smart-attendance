import { create } from 'zustand'
import { persist, devtools } from 'zustand/middleware'
import { applyTheme, applyDensity, type ThemeMode, type Density } from '@/utils/theme'

export type { ThemeMode } from '@/utils/theme'

interface UIState {
  sidebarCollapsed: boolean
  theme: ThemeMode
  density: Density
  activeAlerts: number
  notifications: Notification[]

  toggleSidebar: () => void
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleTheme: () => void
  setTheme: (theme: ThemeMode) => void
  setDensity: (density: Density) => void
  setActiveAlerts: (count: number) => void
  setAlerts: (count: number) => void
  incrementAlerts: () => void
  decrementAlerts: () => void
  addNotification: (notification: Notification) => void
  markNotificationAsRead: (id: string) => void
  clearNotifications: () => void
}

interface Notification {
  id: string
  message: string
  type: 'warning' | 'error' | 'info'
  timestamp: string
  read: boolean
}

export const useUIStore = create<UIState>()(
  devtools(
    persist(
      (set, get) => ({
        sidebarCollapsed: false,
        theme: 'dark',
        density: 'comfortable',
        activeAlerts: 0,
        notifications: [],
        
        toggleSidebar: () => set((state) => ({ 
          sidebarCollapsed: !state.sidebarCollapsed 
        })),
        
        setSidebarCollapsed: (collapsed: boolean) => set({ 
          sidebarCollapsed: collapsed 
        }),

        // Both theme setters route through applyTheme so the .dark class and
        // the [data-theme] attribute can never drift apart.
        toggleTheme: () => {
          const nextTheme: ThemeMode = get().theme === 'dark' ? 'light' : 'dark'
          applyTheme(nextTheme)
          set({ theme: nextTheme })
        },

        setTheme: (nextTheme: ThemeMode) => {
          applyTheme(nextTheme)
          set({ theme: nextTheme })
        },

        setDensity: (density: Density) => {
          applyDensity(density)
          set({ density })
        },
        
        setActiveAlerts: (count: number) => set({ 
          activeAlerts: count 
        }),

        setAlerts: (count: number) => set({
          activeAlerts: count
        }),
        
        incrementAlerts: () => set((state) => ({ 
          activeAlerts: state.activeAlerts + 1 
        })),
        
        decrementAlerts: () => set((state) => ({ 
          activeAlerts: Math.max(0, state.activeAlerts - 1) 
        })),
        
        addNotification: (notification: Notification) => set((state) => ({
          notifications: [notification, ...state.notifications].slice(0, 50),
        })),
        
        markNotificationAsRead: (id: string) => set((state) => ({
          notifications: state.notifications.map(n =>
            n.id === id ? { ...n, read: true } : n
          ),
        })),
        
        clearNotifications: () => set({ notifications: [] }),
      }),
      {
        name: 'ui-storage',
        partialize: (state) => ({
          sidebarCollapsed: state.sidebarCollapsed,
          theme: state.theme,
          density: state.density,
        }),
        // Storage is the source of truth on reload; re-apply it to the document
        // so a rehydrated theme survives without a second effect.
        onRehydrateStorage: () => (state) => {
          if (!state) return
          applyTheme(state.theme)
          applyDensity(state.density ?? 'comfortable')
        },
      }
    )
  )
)
