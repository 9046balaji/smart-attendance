import { useState, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronLeft, ChevronRight, Menu, ScanFace, Search, X } from 'lucide-react';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { canAccess } from '@/utils/roleGuard';
import { cn } from '@/utils/cn';
import { transitions } from '@/utils/motion';
import { NAV_GROUPS, STUDENT_PORTAL_ENTRY, type NavEntry, type NavGroup } from '@/config/navigation';

/**
 * Sidebar, rebuilt on the grouped navigation config.
 *
 * The previous version held its own flat 30-item list inline, which meant
 * nothing else could reuse it and admins scrolled a wall of undifferentiated
 * links. Items now come from src/config/navigation.ts, grouped into domains,
 * and the same source feeds the command palette.
 */

const Tooltip = ({ children, content }: { children: React.ReactNode; content: string }) => {
  const [show, setShow] = useState(false);
  return (
    <div className="relative" onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)}>
      {children}
      <AnimatePresence>
        {show && (
          <motion.span
            role="tooltip"
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -6 }}
            transition={transitions.micro}
            className="pointer-events-none absolute left-full top-1/2 z-50 ml-s3 -translate-y-1/2 whitespace-nowrap rounded-control border border-line bg-surface px-s3 py-s1 text-xs font-medium text-content shadow-e3"
          >
            {content}
          </motion.span>
        )}
      </AnimatePresence>
    </div>
  );
};

function NavItem({
  item,
  collapsed,
  onNavigate,
}: {
  item: NavEntry;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const Wrapper = collapsed ? Tooltip : 'div';
  return (
    <Wrapper content={item.label}>
      <NavLink
        to={item.path}
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            'group flex items-center gap-s3 rounded-control px-s3 py-s2 text-sm transition-colors duration-micro ease-out',
            collapsed && 'justify-center',
            isActive
              ? 'bg-accent-soft font-semibold text-accent'
              : 'text-content-2 hover:bg-surface-2 hover:text-content'
          )
        }
      >
        <item.icon aria-hidden="true" className="size-icon-control shrink-0" />
        {!collapsed && <span className="truncate">{item.label}</span>}
      </NavLink>
    </Wrapper>
  );
}

export const Sidebar = (): JSX.Element => {
  const { user, role: storeRole } = useAuthStore();
  const { sidebarCollapsed, toggleSidebar, setSidebarCollapsed } = useUIStore();
  const location = useLocation();
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const checkMobile = () => {
      const mobile = window.innerWidth < 1024;
      setIsMobile(mobile);
      if (mobile) setSidebarCollapsed(true);
    };
    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, [setSidebarCollapsed]);

  useEffect(() => {
    setIsMobileOpen(false);
  }, [location.pathname]);

  const effectiveRole = user?.role ?? storeRole;

  if (!effectiveRole) {
    return <aside className="hidden w-sidebar-collapsed shrink-0 lg:block" />;
  }

  // Empty groups are dropped entirely — a viewer should not see an
  // "Administration" heading with nothing under it.
  const groups: NavGroup[] = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => canAccess(effectiveRole, item.id)),
  })).filter((group) => group.items.length > 0);

  const showStudentPortal = canAccess(effectiveRole, STUDENT_PORTAL_ENTRY.id);

  const Brand = ({ collapsed }: { collapsed: boolean }) => (
    <div className={cn('flex h-header items-center border-b border-line px-s4', collapsed ? 'justify-center' : 'gap-s3')}>
      <span className="flex size-8 shrink-0 items-center justify-center rounded-control bg-accent">
        <ScanFace aria-hidden="true" className="size-icon-control text-accent-text" />
      </span>
      {!collapsed && (
        <span className="min-w-0">
          <span className="block truncate font-display text-sm font-bold leading-tight text-content">
            SmartClass
          </span>
          <span className="block truncate font-data text-2xs text-content-3">VFSTR</span>
        </span>
      )}
    </div>
  );

  const NavBody = ({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) => (
    <nav aria-label="Main navigation" className="flex-1 overflow-y-auto p-s3">
      {showStudentPortal && (
        <div className="mb-s3">
          <NavItem item={STUDENT_PORTAL_ENTRY} collapsed={collapsed} onNavigate={onNavigate} />
        </div>
      )}

      {groups.map((group, index) => (
        <div key={group.id} className={cn(index > 0 && 'mt-s4 border-t border-line-soft pt-s3')}>
          {!collapsed && <p className="eyebrow px-s3 pb-s2">{group.label}</p>}
          <div className="flex flex-col gap-0.5">
            {group.items.map((item) => (
              <NavItem key={item.id} item={item} collapsed={collapsed} onNavigate={onNavigate} />
            ))}
          </div>
        </div>
      ))}
    </nav>
  );

  return (
    <>
      {/* ── Mobile ── */}
      <AnimatePresence>
        {isMobileOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setIsMobileOpen(false)}
              className="fixed inset-0 z-40 lg:hidden"
              style={{ background: 'var(--sc-overlay)' }}
            />
            <motion.aside
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={transitions.transition}
              data-testid="sidebar"
              className="fixed left-0 top-0 z-50 flex h-full w-sidebar flex-col border-r border-line bg-surface shadow-e4 lg:hidden"
            >
              <div className="relative">
                <Brand collapsed={false} />
                <button
                  type="button"
                  onClick={() => setIsMobileOpen(false)}
                  aria-label="Close navigation"
                  className="absolute right-s3 top-1/2 -translate-y-1/2 rounded-control p-1 text-content-3 hover:text-content"
                >
                  <X aria-hidden="true" className="size-icon-control" />
                </button>
              </div>
              <NavBody collapsed={false} onNavigate={() => setIsMobileOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      {/* ── Desktop ── */}
      <motion.aside
        animate={{ width: sidebarCollapsed ? 76 : 260 }}
        transition={transitions.transition}
        data-testid="sidebar"
        className="sticky left-0 top-0 z-30 hidden h-full shrink-0 select-none flex-col border-r border-line bg-surface lg:flex"
      >
        <Brand collapsed={sidebarCollapsed} />
        <NavBody collapsed={sidebarCollapsed} />

        <div className="flex flex-col gap-s2 border-t border-line p-s3">
          {!sidebarCollapsed && (
            <>
              <div className="rounded-control bg-surface-2 px-s3 py-s2">
                <span className="inline-flex rounded-pill border border-accent-line bg-accent-soft px-s2 py-0.5 font-data text-2xs font-semibold uppercase text-accent">
                  {effectiveRole}
                </span>
                {user?.displayName && (
                  <p className="mt-s1 truncate text-xs font-medium text-content">{user.displayName}</p>
                )}
              </div>

              {/* Discoverability for the palette — it is the real navigation
                  for roles that can reach 30 pages. */}
              <p className="flex items-center gap-s2 px-s3 font-data text-2xs text-content-3">
                <Search aria-hidden="true" className="size-icon-inline" />
                Press
                <kbd className="rounded border border-line px-1">Ctrl</kbd>
                <kbd className="rounded border border-line px-1">K</kbd>
              </p>
            </>
          )}

          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand navigation' : 'Collapse navigation'}
            className={cn(
              'flex items-center gap-s2 rounded-control border border-line px-s3 py-s2 text-xs text-content-2 transition-colors duration-micro ease-out hover:border-line-strong hover:text-content',
              sidebarCollapsed && 'justify-center'
            )}
          >
            {sidebarCollapsed ? (
              <ChevronRight aria-hidden="true" className="size-icon-control" />
            ) : (
              <>
                <ChevronLeft aria-hidden="true" className="size-icon-control" />
                <span>Collapse</span>
              </>
            )}
          </button>
        </div>
      </motion.aside>

      {isMobile && !isMobileOpen && (
        <button
          type="button"
          onClick={() => setIsMobileOpen(true)}
          aria-label="Open navigation"
          className="fixed left-s4 top-s4 z-50 rounded-control border border-line bg-surface p-s2 text-accent shadow-e3 lg:hidden"
        >
          <Menu aria-hidden="true" className="size-icon-section" />
        </button>
      )}
    </>
  );
};

Sidebar.displayName = 'Sidebar';
