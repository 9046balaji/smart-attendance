import type { ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, MousePointerClick } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useMotionPresets, transitions } from '@/utils/motion';
import { StateBlock } from './StateBlock';

/**
 * T3.7 / T5.3 — the list-plus-detail pattern.
 *
 * Grievance Desk, Students, Sessions and Leave & OD all hand-roll this: a list
 * on the left, a panel on the right, and a "Select a row" placeholder. One
 * implementation covers all four.
 *
 * The motion is the point. `layoutId` on the row's identifier chip makes it fly
 * from the list into the panel header, so the panel visibly *comes from* the row
 * you clicked instead of appearing beside it. Pass the same `layoutId` to
 * `DetailPanelAnchor` in the row.
 */

export interface DetailPanelProps {
  /** Null renders the placeholder rather than an empty panel. */
  open: boolean;
  /** Short identifier — ticket id, roll number. Animates in from the row. */
  identifier?: string;
  /** Shared layout id. Must match the anchor rendered inside the list row. */
  layoutId?: string;
  title?: string;
  subtitle?: string;
  onClose?: () => void;
  actions?: ReactNode;
  children?: ReactNode;
  /** Shown when `open` is false. */
  placeholder?: { title: string; description?: string };
  className?: string;
}

export function DetailPanel({
  open,
  identifier,
  layoutId,
  title,
  subtitle,
  onClose,
  actions,
  children,
  placeholder,
  className,
}: DetailPanelProps): JSX.Element {
  const { reduced } = useMotionPresets();

  return (
    <div className={cn('rounded-card border border-line bg-surface shadow-e1', className)}>
      <AnimatePresence mode="wait" initial={false}>
        {open ? (
          <motion.div
            key="detail"
            initial={{ opacity: 0, y: reduced ? 0 : 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={transitions.transition}
          >
            <header className="flex items-start justify-between gap-s3 border-b border-line px-s4 py-s3">
              <div className="min-w-0">
                {identifier && (
                  <motion.span
                    // Shared element with the list row — this is what makes the
                    // panel read as coming from the row.
                    layoutId={reduced ? undefined : layoutId}
                    className="inline-block rounded-pill border border-accent-line bg-accent-soft px-s2 py-0.5 font-data text-2xs font-semibold text-accent"
                  >
                    {identifier}
                  </motion.span>
                )}
                {title && (
                  <h3 className="mt-s2 font-display text-md font-semibold text-content">{title}</h3>
                )}
                {subtitle && <p className="mt-0.5 text-xs text-content-3">{subtitle}</p>}
              </div>

              <div className="flex shrink-0 items-center gap-s2">
                {actions}
                {onClose && (
                  <button
                    type="button"
                    onClick={onClose}
                    aria-label="Close details"
                    className="rounded-control p-1 text-content-3 transition-colors duration-micro ease-out hover:bg-surface-2 hover:text-content"
                  >
                    <X aria-hidden="true" className="size-icon-control" />
                  </button>
                )}
              </div>
            </header>

            <div className="p-s4">{children}</div>
          </motion.div>
        ) : (
          <motion.div key="placeholder" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <StateBlock
              kind="empty"
              icon={MousePointerClick}
              title={placeholder?.title ?? 'Select a row'}
              description={placeholder?.description ?? 'Choose an item from the list to see its details here.'}
              compact
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/**
 * The identifier chip rendered inside a list row. Sharing `layoutId` with the
 * panel is what produces the flight; without it both simply cross-fade.
 */
export function DetailPanelAnchor({
  layoutId,
  children,
  className,
}: {
  layoutId: string;
  children: ReactNode;
  className?: string;
}): JSX.Element {
  const { reduced } = useMotionPresets();
  return (
    <motion.span
      layoutId={reduced ? undefined : layoutId}
      className={cn(
        'inline-block rounded-pill border border-accent-line bg-accent-soft px-s2 py-0.5 font-data text-2xs font-semibold text-accent',
        className
      )}
    >
      {children}
    </motion.span>
  );
}

DetailPanel.displayName = 'DetailPanel';
export default DetailPanel;
