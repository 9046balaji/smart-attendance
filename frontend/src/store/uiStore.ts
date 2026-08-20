import { create } from 'zustand'
import { persist, devtools } from 'zustand/middleware'

export type ThemeMode = 'dark' | 'light'

interface UIState {
  sidebarCollapsed: boolean
  theme: ThemeMode
  activeAlerts: number
  notifications: Notification[]
  
  toggleSidebar: () => void
  setSidebarCollapsed: (collapsed: boolean) => void
  toggleTheme: () => void
  setTheme: (theme: ThemeMode) => void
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
        activeAlerts: 0,
        notifications: [],
        
        toggleSidebar: () => set((state) => ({ 
          sidebarCollapsed: !state.sidebarCollapsed 
        })),
        
        setSidebarCollapsed: (collapsed: boolean) => set({ 
          sidebarCollapsed: collapsed 
        }),

        toggleTheme: () => {
          const nextTheme = get().theme === 'dark' ? 'light' : 'dark'
          if (typeof document !== 'undefined') {
            if (nextTheme === 'dark') {
              document.documentElement.classList.add('dark')
              document.documentElement.classList.remove('light')
            } else {
              document.documentElement.classList.remove('dark')
              document.documentElement.classList.add('light')
            }
          }
          set({ theme: nextTheme })
        },

        setTheme: (nextTheme: ThemeMode) => {
          if (typeof document !== 'undefined') {
            if (nextTheme === 'dark') {
              document.documentElement.classList.add('dark')
              document.documentElement.classList.remove('light')
            } else {
              document.documentElement.classList.remove('dark')
              document.documentElement.classList.add('light')
            }
          }
          set({ theme: nextTheme })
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
        }),
      }
    )
  )
)
