import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { Camera, ChevronRight, PanelLeft, PanelLeftClose, ShieldCheck } from 'lucide-react';
import type { PortalSection } from '../../types';

/**
 * T7.2 — the student portal's sidebar, lifted out of StudentPortal.tsx.
 *
 * StudentPortal was 839 lines and this navigation was ~100 of them, inlined as
 * a `renderSidebarNav(collapsed)` closure over eight pieces of component state.
 * A closure is not a component: it re-runs on every parent render, cannot be
 * memoised, and cannot be read or tested on its own.
 *
 * The JSX is unchanged — this is a move, not a redesign. Its dependencies are
 * now explicit props, which is the point: what the sidebar needs is visible in
 * one signature instead of being inferred from the enclosing scope.
 */

export interface PortalSidebarProps {
  collapsed?: boolean;
  activeSection: PortalSection;
  onSelectSection: (section: PortalSection) => void;
  sectionButtonClass: (isActive: boolean) => string;
  isSidebarOpen: boolean;
  setIsSidebarOpen: (open: boolean) => void;
  studentName?: string;
  studentRoll?: string;
  /** Opens the face-enrolment wizard. */
  onOpenFaceWizard: () => void;
  navCategories: Array<{
    title?: string;
    items: Array<{ id: PortalSection; label: string; icon: ReactNode }>;
  }>;
}

export function PortalSidebar({
  collapsed = false,
  activeSection,
  onSelectSection,
  sectionButtonClass,
  isSidebarOpen,
  setIsSidebarOpen,
  studentName,
  studentRoll,
  onOpenFaceWizard,
  navCategories,
}: PortalSidebarProps): JSX.Element {
  return (

    <div className="flex flex-col h-full bg-white/90 dark:bg-[#0a0f1e]/95 backdrop-blur-2xl border-r border-slate-200 dark:border-white/10 p-3 space-y-4">
      {/* Sidebar Header Brand */}
      <div className="flex items-center justify-between px-2 py-2 border-b border-slate-200 dark:border-white/10">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-400 p-0.5 shadow-md shadow-indigo-500/20">
            <div className="w-full h-full bg-white dark:bg-[#070a14] rounded-[10px] flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-cyan-400" />
            </div>
          </div>
          {!collapsed && (
            <div>
              <h3 className="text-xs font-bold font-sora text-slate-900 dark:text-white tracking-tight">SMARTCLASS AI</h3>
              <p className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">Student Intelligence</p>
            </div>
          )}
        </div>

        {/* Toggle Button Inside Sidebar Header */}
        <button
          type="button"
          onClick={() => setIsSidebarOpen(!isSidebarOpen)}
          className="hidden xl:flex items-center justify-center w-7 h-7 rounded-lg text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
          title={isSidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        >
          {isSidebarOpen ? <PanelLeftClose className="w-4 h-4" /> : <PanelLeft className="w-4 h-4" />}
        </button>
      </div>

      {/* Navigation Links Grouped by Category */}
      <nav className="flex-1 space-y-4 overflow-y-auto scrollbar-thin scrollbar-thumb-slate-300 dark:scrollbar-thumb-white/10 pr-1">
        {navCategories.map((cat, catIdx) => (
          <div key={catIdx} className="space-y-1">
            {!collapsed && (
              <p className="px-3 text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                {cat.title}
              </p>
            )}
            {cat.items.map((item) => {
              const isActive = activeSection === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectSection(item.id)}
                  title={item.label}
                  className={sectionButtonClass(isActive)}
                >
                  <div className="shrink-0">{item.icon}</div>
                  {!collapsed && <span className="truncate">{item.label}</span>}
                  {isActive && !collapsed && (
                    <motion.div
                      layoutId="studentNavActive"
                      className="absolute left-0 top-1.5 bottom-1.5 w-1 bg-cyan-400 rounded-r-full"
                    />
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Quick Face Onboarding Wizard Trigger */}
      {!collapsed && (
        <div className="p-3 rounded-2xl bg-gradient-to-r from-indigo-500/10 to-cyan-500/10 border border-cyan-500/20 text-xs font-mono space-y-2">
          <div className="font-bold font-sora text-slate-900 dark:text-white flex items-center gap-1.5">
            <Camera className="w-4 h-4 text-cyan-400" /> Face Biometrics
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">SCRFD AI Recognition Profile</p>
          <button
            type="button"
            onClick={() => onOpenFaceWizard()}
            className="w-full py-1.5 rounded-lg bg-gradient-to-r from-indigo-500 to-cyan-500 text-white font-sora font-semibold text-[11px] cursor-pointer hover:opacity-90 transition-opacity shadow-xs"
          >
            Update Photo Embeddings
          </button>
        </div>
      )}

      {/* Student Profile Quick Tile */}
      {!collapsed && (
        <div className="pt-3 border-t border-slate-200 dark:border-white/10">
          <button
            type="button"
            onClick={() => onSelectSection('mentor')}
            className="w-full p-2.5 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-white/10 flex items-center justify-between text-xs font-mono text-slate-700 dark:text-slate-300 hover:border-cyan-500/40 cursor-pointer transition-all shadow-xs"
          >
            <div className="flex items-center gap-2.5 truncate">
              <div className="w-8 h-8 rounded-lg bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 flex items-center justify-center font-sora font-bold text-xs shrink-0">
                {(studentName ?? "").charAt(0) || 'S'}
              </div>
              <div className="text-left truncate">
                <div className="text-slate-900 dark:text-white font-bold truncate font-sora">{studentName || 'Student Portal'}</div>
                <div className="text-[10px] text-cyan-600 dark:text-cyan-400 font-mono font-bold">{studentRoll || '22CS1A0541'}</div>
              </div>
            </div>
            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
          </button>
        </div>
      )}
    </div>
  );
}

PortalSidebar.displayName = 'PortalSidebar';
export default PortalSidebar;
