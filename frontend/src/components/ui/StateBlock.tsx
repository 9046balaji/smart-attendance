import { motion } from 'framer-motion';
import {
  AlertTriangle,
  Inbox,
  Loader2,
  ShieldOff,
  RefreshCw,
  type LucideIcon,
} from 'lucide-react';
import { cn } from '@/utils/cn';
import { useMotionPresets } from '@/utils/motion';

/**
 * T3.4 — one component for the four states a data screen can be in.
 *
 * Two problems this fixes:
 *
 * 1. Oversized icons. 96 glyphs across the app sit at 48-64px, almost all of
 *    them here. A 64px outline glyph in whitespace reads as a placeholder. The
 *    icon slot is fixed at 32px (`size-icon-state`) and cannot be overridden.
 *
 * 2. Dead-end empty states. "No grievances recorded in current filter view."
 *    tells the user nothing they can act on. `action` is a required part of the
 *    empty and error contract, so every state offers a way forward.
 */

export type StateKind = 'loading' | 'empty' | 'error' | 'denied';

const DEFAULT_ICON: Record<StateKind, LucideIcon> = {
  loading: Loader2,
  empty: Inbox,
  error: AlertTriangle,
  denied: ShieldOff,
};

const TITLE_TONE: Record<StateKind, string> = {
  loading: 'text-content-2',
  empty: 'text-content',
  error: 'text-critical',
  denied: 'text-attention',
};

export interface StateBlockProps {
  kind: StateKind;
  /** One line naming what is (not) here. */
  title: string;
  /** One line on *why*, in the user's terms. */
  description?: string;
  /** Overrides the default glyph for the kind. Always rendered at 32px. */
  icon?: LucideIcon;
  /** Primary way forward. Strongly encouraged for empty/error/denied. */
  action?: { label: string; onClick: () => void };
  /** Secondary escape hatch, e.g. "Clear filters". */
  secondaryAction?: { label: string; onClick: () => void };
  /** Tightens vertical padding for use inside a card rather than a page. */
  compact?: boolean;
  className?: string;
}

export function StateBlock({
  kind,
  title,
  description,
  icon,
  action,
  secondaryAction,
  compact = false,
  className,
}: StateBlockProps): JSX.Element {
  const Icon = icon ?? DEFAULT_ICON[kind];
  const { fade } = useMotionPresets();

  return (
    <motion.div
      variants={fade}
      initial="hidden"
      animate="visible"
      role={kind === 'error' || kind === 'denied' ? 'alert' : undefined}
      aria-busy={kind === 'loading' || undefined}
      className={cn(
        'flex flex-col items-center justify-center px-s6 text-center',
        compact ? 'py-s8' : 'py-s12',
        className
      )}
    >
      <Icon
        aria-hidden="true"
        className={cn(
          // 32px ceiling. Deliberately not configurable.
          'size-icon-state shrink-0',
          kind === 'loading' ? 'animate-spin text-accent' : 'opacity-40',
          kind === 'error' && 'text-critical opacity-70',
          kind === 'denied' && 'text-attention opacity-70',
          kind === 'empty' && 'text-content-3'
        )}
      />

      <p className={cn('mt-s3 font-display text-md font-semibold', TITLE_TONE[kind])}>
        {title}
      </p>

      {description && (
        <p className="mt-s1 max-w-prose text-sm text-content-2">{description}</p>
      )}

      {(action || secondaryAction) && (
        <div className="mt-s4 flex flex-wrap items-center justify-center gap-s2">
          {action && (
            <button
              type="button"
              onClick={action.onClick}
              className={cn(
                'inline-flex items-center gap-s2 rounded-control px-s4 py-s2 text-sm font-semibold',
                'bg-accent text-accent-text transition-colors duration-micro ease-out',
                'hover:bg-accent-hover'
              )}
            >
              {kind === 'error' && <RefreshCw aria-hidden="true" className="size-icon-control" />}
              {action.label}
            </button>
          )}
          {secondaryAction && (
            <button
              type="button"
              onClick={secondaryAction.onClick}
              className={cn(
                'rounded-control border border-line bg-surface-2 px-s4 py-s2 text-sm font-medium text-content-2',
                'transition-colors duration-micro ease-out hover:border-line-strong hover:text-content'
              )}
            >
              {secondaryAction.label}
            </button>
          )}
        </div>
      )}
    </motion.div>
  );
}

/* ── Convenience wrappers ─────────────────────────────────────────────────
   Named so a caller is nudged toward writing a real cause and a real action
   rather than a bare "No data".
   ────────────────────────────────────────────────────────────────────────── */

export const LoadingState = (props: { title?: string; compact?: boolean; className?: string }) => (
  <StateBlock
    kind="loading"
    title={props.title ?? 'Loading…'}
    compact={props.compact}
    className={props.className}
  />
);

export const ErrorState = (props: {
  title?: string;
  description?: string;
  onRetry: () => void;
  compact?: boolean;
  className?: string;
}) => (
  <StateBlock
    kind="error"
    title={props.title ?? 'Could not load this data'}
    description={props.description ?? 'The server rejected the request. This is usually temporary.'}
    action={{ label: 'Try again', onClick: props.onRetry }}
    compact={props.compact}
    className={props.className}
  />
);

export const DeniedState = (props: { resource?: string; compact?: boolean; className?: string }) => (
  <StateBlock
    kind="denied"
    title="You do not have access to this"
    description={`Your role cannot view ${props.resource ?? 'this resource'}. Ask an administrator if you need it.`}
    compact={props.compact}
    className={props.className}
  />
);

StateBlock.displayName = 'StateBlock';
export default StateBlock;
