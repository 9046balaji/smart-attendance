import { useMemo } from 'react';
import { useAuthStore } from '@/store/authStore';
import type { Role } from '@/types/api';

/**
 * T7.6 — read-only sessions.
 *
 * The `viewer` role can reach most pages but cannot change anything: every
 * mutating endpoint rejects it. Until now the UI did not know that, so a viewer
 * saw the same Create / Approve / Override / Delete controls as an admin and
 * only discovered the truth by clicking one and collecting a 403 toast.
 *
 * That is a bad failure for an auditor: the interface implies authority they do
 * not have, and the only feedback is an error. This hook lets a page ask the
 * question up front, so a write control can be disabled and *explained* rather
 * than left as a trap.
 *
 * Presentation only. It is not a security control — the API is, and it already
 * rejects these writes. Nothing here should be the sole thing standing between
 * a role and a mutation.
 */

/** Roles whose session is read-only across the whole app. */
const READ_ONLY_ROLES: readonly Role[] = ['viewer'];

export interface ReadOnlySession {
  /** True when the signed-in role may not mutate anything. */
  readOnly: boolean;
  /**
   * Why, in the user's terms — suitable for a tooltip or `title` attribute.
   * Empty when the session can write.
   */
  reason: string;
  /**
   * Convenience for `disabled={...}` on a write control. Returns true when the
   * session is read-only, so call sites read as
   * `disabled={disableWrite || isSaving}`.
   */
  disableWrite: boolean;
}

export function useReadOnly(): ReadOnlySession {
  const role = useAuthStore((state) => state.role);

  return useMemo(() => {
    const readOnly = role != null && READ_ONLY_ROLES.includes(role);
    return {
      readOnly,
      reason: readOnly ? 'Your account has read-only access. This action is disabled.' : '',
      disableWrite: readOnly,
    };
  }, [role]);
}

export default useReadOnly;
