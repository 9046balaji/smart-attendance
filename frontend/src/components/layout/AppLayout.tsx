import { useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { ApiHealthBanner } from '@/components/common/ApiHealthBanner';
import { useUIStore } from '@/store/uiStore';
import { useAuthStore } from '@/store/authStore';
import { cn } from '@/utils/cn';

// Page transition variants
const pageVariants = {
  initial: {
    opacity: 0,
    y: 15,
  },
  animate: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.35,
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
};

// Background mesh gradient component for ultra-premium dark theme
const MeshBackground = () => (
  <div
    className="fixed inset-0 z-0 pointer-events-none"
    style={{
      background: 'radial-gradient(ellipse at 20% 0%, rgba(6, 182, 212, 0.08) 0%, transparent 60%), radial-gradient(ellipse at 80% 100%, rgba(139, 92, 246, 0.08) 0%, transparent 60%), #0a0f1e',
    }}
  />
);

// Animated content wrapper
const AnimatedOutlet = () => {
  const location = useLocation();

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
  );
};

export const AppLayout = (): JSX.Element => {
  const { setSidebarCollapsed } = useUIStore();
  const { checkAuth } = useAuthStore();

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 1024) {
        setSidebarCollapsed(true);
      }
    };

    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, [setSidebarCollapsed]);

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#0a0f1e] text-slate-100 font-dmsans">
      {/* Background Mesh */}
      <MeshBackground />

      {/* Main Layout Container */}
      <div className="relative z-10 flex h-screen overflow-hidden bg-transparent">
        {/* Navigation Sidebar */}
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
          {/* Header */}
          <Header />

          {/* Global degraded-mode banner */}
          <ApiHealthBanner />

          {/* Content Area with Page Transitions */}
          <div
            className={cn(
              'flex-1 overflow-y-auto overflow-x-hidden relative',
              'scrollbar-thin scrollbar-track-transparent scrollbar-thumb-white/10'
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
                background: 'linear-gradient(to top, rgba(10, 15, 30, 0.8), transparent)',
              }}
            />
          </div>
        </motion.main>
      </div>

      {/* Global custom scrollbar for dark glass layout */}
      <style>{`
        ::-webkit-scrollbar {
          width: 6px;
          height: 6px;
        }
        ::-webkit-scrollbar-track {
          background: transparent;
        }
        ::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.15);
          border-radius: 4px;
        }
        ::-webkit-scrollbar-thumb:hover {
          background: rgba(6, 182, 212, 0.4);
        }
        * {
          scrollbar-width: thin;
          scrollbar-color: rgba(255, 255, 255, 0.15) transparent;
        }
      `}</style>
    </div>
  );
};

AppLayout.displayName = 'AppLayout';
