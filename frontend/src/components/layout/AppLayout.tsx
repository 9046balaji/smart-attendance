import { useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useMotionPresets } from '@/utils/motion';
import { Sidebar } from './Sidebar';
import { Header } from './Header';
import { CommandPalette } from '@/components/ui/CommandPalette';
import { ErrorBoundary } from '@/components/common/ErrorBoundary';
import { ApiHealthBanner } from '@/components/common/ApiHealthBanner';
import { useUIStore } from '@/store/uiStore';
import { useAuthStore } from '@/store/authStore';
import { applyTheme } from '@/utils/theme';
import { cn } from '@/utils/cn';

// Atmosphere behind the app shell. Both stops come from tokens, so it follows
// the theme without a JS branch and without hardcoded hexes.
const MeshBackground = () => (
  <div
    className="fixed inset-0 z-0 pointer-events-none"
    style={{
      background:
        'radial-gradient(ellipse at 18% -10%, var(--sc-accent-soft) 0%, transparent 55%),' +
        'radial-gradient(ellipse at 82% 110%, var(--sc-info-soft) 0%, transparent 55%),' +
        'var(--sc-ground)',
    }}
  />
);

/**
 * T5.2 — route transition.
 *
 * Previously the outgoing page was cut instantly and the incoming one faded in
 * with hardcoded timings. `AnimatePresence mode="wait"` lets the old page leave
 * before the new one enters, and the timings come from the motion tiers so
 * reduced-motion collapses them to opacity only.
 */
const AnimatedOutlet = () => {
  const location = useLocation();
  const { page } = useMotionPresets();

  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={location.pathname}
        variants={page}
        initial="hidden"
        animate="visible"
        exit="exit"
        className="h-full"
      >
        {/*
          Route-scoped boundary. Previously the only boundary sat above
          <Routes>, so a single page throwing (e.g. rendering an object as a
          React child) unmounted the sidebar and header, and never reset — the
          whole app stayed broken until a manual reload, while the network log
          showed a clean 200.

          Keyed on the pathname so navigating away clears the error.
        */}
        <ErrorBoundary variant="inline" resetKey={location.pathname}>
          <Outlet />
        </ErrorBoundary>
      </motion.div>
    </AnimatePresence>
  );
};

export const AppLayout = (): JSX.Element => {
  const { theme, setSidebarCollapsed } = useUIStore();
  const { checkAuth } = useAuthStore();

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  // main.tsx applies the theme before first paint and uiStore applies every
  // change; this only covers a store value set by something other than
  // setTheme (e.g. devtools time-travel).
  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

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
    <div className="relative h-screen max-h-screen overflow-hidden bg-ground text-content font-sans">
      {/* Background Mesh */}
      <MeshBackground />

      {/* Ctrl/Cmd+K over every route this role can reach */}
      <CommandPalette />

      {/* Main Layout Container */}
      <div className="relative z-10 flex h-full overflow-hidden bg-transparent">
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
          <div className={cn('flex-1 overflow-y-auto overflow-x-hidden relative')}>
            {/* Content Padding Container */}
            <div className="min-h-full p-s4 lg:p-s6">
              <AnimatedOutlet />
            </div>

            {/* Bottom fade so cut-off content reads as scrollable */}
            <div
              className="sticky bottom-0 left-0 right-0 h-s8 pointer-events-none"
              style={{ background: 'linear-gradient(to top, var(--sc-ground), transparent)' }}
            />
          </div>
        </motion.main>
      </div>
    </div>
  );
};

AppLayout.displayName = 'AppLayout';
