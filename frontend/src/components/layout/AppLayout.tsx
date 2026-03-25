import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Sidebar } from './Sidebar'
import { Header } from './Header'
import { ApiHealthBanner } from '@/components/common/ApiHealthBanner'
import { useUIStore } from '@/store/uiStore'
import { useAuthStore } from '@/store/authStore'
import { cn } from '@/utils/cn'

// Page transition variants
const pageVariants = {
  initial: {
    opacity: 0,
    y: 20,
  },
  animate: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.3,
      ease: [0.25, 0.1, 0.25, 1],
    },
  },
  exit: {
    opacity: 0,
    y: -10,
    transition: {
      duration: 0.2,
      ease: [0.25, 0.1, 0.25, 1],
    },
  },
}

// Background mesh gradient component
const MeshBackground = () => (
  <div 
    className="fixed inset-0 z-0 pointer-events-none"
    style={{
      background: `
        radial-gradient(ellipse at 20% 50%, rgba(0, 212, 255, 0.08) 0%, transparent 50%),
        radial-gradient(ellipse at 80% 20%, rgba(124, 58, 237, 0.08) 0%, transparent 50%),
        radial-gradient(ellipse at 40% 80%, rgba(0, 48, 135, 0.05) 0%, transparent 50%),
        #0a0f1e
      `,
    }}
  />
)

// Animated content wrapper
const AnimatedOutlet = () => {
  const location = useLocation()
  
  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={location.pathname}
        variants={pageVariants}
        initial="initial"
        animate="animate"
        exit="exit"
        className="h-full"
      >
        <Outlet />
      </motion.div>
    </AnimatePresence>
  )
}

// Main App Layout Component
export const AppLayout = (): JSX.Element => {
  const { setSidebarCollapsed } = useUIStore()
  const { checkAuth } = useAuthStore()
  
  // Check auth on mount
  useEffect(() => {
    checkAuth()
  }, [checkAuth])
  
  // Handle responsive sidebar on resize
  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 1024) {
        setSidebarCollapsed(true)
      }
    }
    
    handleResize()
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [setSidebarCollapsed])
  
  return (
    <div className="relative min-h-screen overflow-hidden">
      {/* Background */}
      <MeshBackground />
      
      {/* Main Layout Container */}
      <div className="relative z-10 flex h-screen overflow-hidden">
        {/* Sidebar - Fixed on desktop, overlay on mobile */}
        <Sidebar />
        
        {/* Main Content Area */}
        <motion.main
          className="flex-1 flex flex-col h-full overflow-hidden"
          layout
          transition={{
            type: 'spring',
            damping: 25,
            stiffness: 200,
          }}
        >
          {/* Header - Sticky */}
          <Header />

          {/* Global degraded-mode banner */}
          <ApiHealthBanner />
          
          {/* Content Area with Page Transitions */}
          <div 
            className={cn(
              "flex-1 overflow-y-auto overflow-x-hidden relative",
              "scrollbar-thin scrollbar-track-transparent scrollbar-thumb-white/10"
            )}
            style={{
              scrollbarWidth: 'thin',
            }}
          >
            {/* Content Padding Container */}
            <div className="min-h-full p-4 md:p-6 lg:p-8">
              <AnimatedOutlet />
            </div>
            
            {/* Bottom fade for scroll indication */}
            <div 
              className="sticky bottom-0 left-0 right-0 h-8 pointer-events-none"
              style={{
                background: 'linear-gradient(to top, rgba(10, 15, 30, 0.5), transparent)',
              }}
            />
          </div>
        </motion.main>
      </div>
      
      {/* Global styles for custom scrollbar */}
      <style>{`
        /* Custom scrollbar for webkit browsers */
        ::-webkit-scrollbar {
          width: 6px;
          height: 6px;
        }
        
        ::-webkit-scrollbar-track {
          background: transparent;
        }
        
        ::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.1);
          border-radius: 3px;
        }
        
        ::-webkit-scrollbar-thumb:hover {
          background: rgba(255, 255, 255, 0.2);
        }
        
        /* Firefox scrollbar */
        * {
          scrollbar-width: thin;
          scrollbar-color: rgba(255, 255, 255, 0.1) transparent;
        }
      `}</style>
    </div>
  )
}

AppLayout.displayName = 'AppLayout'
