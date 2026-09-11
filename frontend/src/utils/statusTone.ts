/**
 * Status → tone mapping, kept out of StatusPill.tsx.
 *
 * A file that exports both a component and plain helpers breaks React Fast
 * Refresh, and StatusPill is edited often enough for that to matter.
 */

export type Tone = 'ok' | 'attention' | 'critical' | 'info' | 'neutral';

/**
 * Every status string the API actually returns. Unknown strings fall back to
 * neutral rather than throwing — the backend adds statuses faster than the
 * frontend learns about them.
 */
const TONE_BY_STATUS: Record<string, Tone> = {
  // attendance
  present: 'ok', absent: 'critical', late: 'attention', od: 'info', medical: 'info',
  // sessions
  completed: 'ok', live: 'info', scheduled: 'neutral', cancelled: 'critical',
  // requests / approvals
  approved: 'ok', vc_approved: 'ok', hod_approved: 'info', pending: 'attention',
  submitted: 'attention', under_review: 'info', assigned: 'info', escalated: 'critical',
  rejected: 'critical', denied: 'critical', withdrawn: 'neutral',
  resolved: 'ok', closed: 'neutral', open: 'attention',
  // risk
  ok: 'ok', at_risk: 'attention', detained: 'critical',
  on_target: 'ok', over: 'attention', under: 'attention',
  // infrastructure
  online: 'ok', healthy: 'ok', degraded: 'attention', offline: 'critical',
  running: 'info', failed: 'critical', timeout: 'critical', succeeded: 'ok',
  queued: 'neutral', delivered: 'ok', read: 'neutral',
  // lifecycle
  active: 'ok', inactive: 'neutral', disabled: 'neutral', locked: 'critical',
  draft: 'neutral', archived: 'neutral', published: 'ok',
  paid: 'ok', overdue: 'critical', upcoming: 'neutral', processing: 'info',
  ready: 'ok', collected: 'neutral', requested: 'attention',
  eligible: 'ok', ineligible: 'critical', blocked: 'critical',
  success: 'ok', failure: 'critical', warning: 'attention', critical: 'critical', info: 'info',
};

export function toneForStatus(status: string): Tone {
  return TONE_BY_STATUS[status?.toLowerCase?.().trim()] ?? 'neutral';
}

/** `hod_approved` -> `HOD approved`, `at_risk` -> `At risk`. */
export function humanizeStatus(status: string): string {
  const words = String(status ?? '').replace(/[_-]+/g, ' ').trim();
  if (!words) return 'Unknown';
  const acronyms = new Set(['od', 'hod', 'vc', 'sla', 'ble', 'cgpa', 'naac']);
  return words
    .split(' ')
    .map((word, index) => {
      if (acronyms.has(word.toLowerCase())) return word.toUpperCase();
      return index === 0
        ? word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
        : word.toLowerCase();
    })
    .join(' ');
}
