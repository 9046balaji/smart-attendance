/**
 * roleAccent.ts — UI-07
 *
 * Provides role-specific Tailwind class objects for sidebar/header accents.
 * Each role gets a distinct colour:
 *   superadmin → red
 *   admin       → orange
 *   faculty     → cyan  (default)
 *   viewer      → slate
 *   student     → violet
 */

type RoleAccent = {
  bg: string;
  text: string;
  border: string;
};

const ROLE_ACCENTS: Record<string, RoleAccent> = {
  superadmin: {
    bg: 'bg-red-500/15',
    text: 'text-red-400',
    border: 'border-red-500/30',
  },
  admin: {
    bg: 'bg-orange-500/15',
    text: 'text-orange-400',
    border: 'border-orange-500/30',
  },
  faculty: {
    bg: 'bg-cyan-500/15',
    text: 'text-cyan-400',
    border: 'border-cyan-500/30',
  },
  viewer: {
    bg: 'bg-slate-500/15',
    text: 'text-slate-400',
    border: 'border-slate-500/30',
  },
  student: {
    bg: 'bg-violet-500/15',
    text: 'text-violet-400',
    border: 'border-violet-500/30',
  },
};

/** Returns the role accent config, defaulting to faculty colours if the role is unknown. */
export function getRoleAccent(role?: string | null): RoleAccent {
  return ROLE_ACCENTS[role ?? ''] ?? ROLE_ACCENTS.faculty;
}
