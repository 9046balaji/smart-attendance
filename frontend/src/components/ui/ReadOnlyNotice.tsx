import type { ReactNode } from 'react';
import { Eye } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useReadOnly } from '@/hooks/useReadOnly';

/**
 * T7.6 — the read-only skin.
 *
 * Two pieces, both presentational:
 *
 *   ReadOnlyNotice — a quiet, persistent marker in the page header saying this
 *                    session cannot change anything. Renders nothing for roles
 *                    that can write, so pages can include it unconditionally.
 *
 *   WriteGuard     — wraps a write control. In a read-only session it disables
 *                    the control and explains why on hover/focus, instead of
 *                    letting the click go out and come back a 403.
 *
 * Deliberately understated. An auditor lives in this state for their whole
 * session, so a loud red banner on every page would be noise, not information.
 * It uses the neutral surface rather than a semantic colour: read-only is a
 * property of the session, not a warning or an error.
 */

export interface ReadOnlyNoticeProps {
  className?: string;
  /** `pill` for a header chip (default); `bar` for a full-width line above content. */
  variant?: 'pill' | 'bar';
}

export function ReadOnlyNotice({ className, variant = 'pill' }: ReadOnlyNoticeProps): JSX.Element | null {
  const { readOnly } = useReadOnly();
  if (!readOnly) return null;

  if (variant === 'bar') {
    return (
      <div
        role="status"
        className={cn(
          'flex items-center gap-s2 rounded-control border border-line bg-surface-2 px-s3 py-s2 text-sm text-content-2',
          className,
        )}
      >
        <Eye aria-hidden="true" className="size-icon-control flex-none text-content-3" />
        <span>
          <span className="font-medium text-content">Read-only access.</span>{' '}
          You can view and export everything on this page, but not change it.
        </span>
      </div>
    );
  }

  return (
    <span
      role="status"
      title="Your account has read-only access"
      className={cn(
        'inline-flex items-center gap-s1 rounded-full border border-line bg-surface-2 px-s2 py-0.5 font-data text-2xs uppercase tracking-wide text-content-3',
        className,
      )}
    >
      <Eye aria-hidden="true" className="size-icon-inline" />
      Read-only
    </span>
  );
}

export interface WriteGuardProps {
  children: ReactNode;
  /** Override the default explanation shown on hover/focus. */
  reason?: string;
  className?: string;
}

/**
 * Disables everything inside for a read-only session.
 *
 * `inert` is not used because browser support is uneven; a `fieldset[disabled]`
 * reliably disables every form control inside it and removes them from the tab
 * order, which is what a keyboard user needs. Non-form children (links styled as
 * buttons) additionally get `pointer-events: none` via the wrapper class.
 */
export function WriteGuard({ children, reason, className }: WriteGuardProps): JSX.Element {
  const { readOnly, reason: defaultReason } = useReadOnly();

  if (!readOnly) return <>{children}</>;

  return (
    <fieldset
      disabled
      aria-label={reason ?? defaultReason}
      title={reason ?? defaultReason}
      className={cn(
        'contents cursor-not-allowed [&_a]:pointer-events-none [&>*]:opacity-50',
        className,
      )}
    >
      {children}
    </fieldset>
  );
}

ReadOnlyNotice.displayName = 'ReadOnlyNotice';
WriteGuard.displayName = 'WriteGuard';
export default ReadOnlyNotice;
