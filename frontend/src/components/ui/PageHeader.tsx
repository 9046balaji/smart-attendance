import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { cn } from '@/utils/cn'
import { useMotionPresets } from '@/utils/motion'

/**
 * T7.7 — rebuilt on the design tokens, API unchanged.
 *
 * 23 pages already call this component, so rewriting its internals migrates all
 * of them in one edit — far safer than restructuring 23 files by hand, and it
 * leaves every call site working untouched. `PageShell` remains the target for
 * pages that also need a summary slot and page-level transitions; this is the
 * header those pages share.
 *
 * What changed, and why:
 *
 * - **The gradient last word is gone.** The title was split on whitespace and
 *   the final word rendered in `.text-gradient` — so "Grievance Desk" put a
 *   gradient on "Desk" and "MOOC" gradient-filled the entire title. The
 *   emphasis landed on whichever word happened to be last, which is not
 *   information. Titles now render in one weight.
 * - **Raw palette classes replaced by tokens** (`text-primary`, `text-muted`,
 *   `bg-cyan/15`, `ring-cyan/30`), so the header follows the theme toggle
 *   instead of being pinned to the old dark-only palette.
 * - **Breadcrumb links use `Link`, not `<a href>`.** Every crumb was a full page
 *   reload that threw away the SPA's state and re-ran every query.
 * - **Motion comes from the shared presets**, so it collapses under
 *   `prefers-reduced-motion`; the hardcoded delays here ignored it entirely.
 */

interface PageHeaderProps {
  title: string
  subtitle?: string
  breadcrumb?: Array<{ label: string; href?: string }>
  actions?: ReactNode
  /** Short qualifier beside the title, e.g. "Beta" or a live count. */
  badge?: string
  className?: string
}

export default function PageHeader({
  title = '',
  subtitle,
  breadcrumb,
  actions,
  badge,
  className,
}: PageHeaderProps) {
  const { rise } = useMotionPresets()

  return (
    <motion.div
      variants={rise}
      initial="hidden"
      animate="visible"
      className={cn('flex flex-col gap-s3', className)}
    >
      {breadcrumb && breadcrumb.length > 0 && (
        <nav aria-label="Breadcrumb">
          <ol className="flex flex-wrap items-center gap-s1 font-data text-2xs text-content-3">
            {breadcrumb.map((item, i) => {
              const isLast = i === breadcrumb.length - 1
              return (
                <li key={`${item.label}-${i}`} className="flex items-center gap-s1">
                  {i > 0 && (
                    <ChevronRight aria-hidden="true" className="size-icon-inline opacity-50" />
                  )}
                  {item.href && !isLast ? (
                    <Link
                      to={item.href}
                      className="rounded-control transition-colors duration-micro ease-out hover:text-accent"
                    >
                      {item.label}
                    </Link>
                  ) : (
                    <span
                      aria-current={isLast ? 'page' : undefined}
                      className={cn(isLast && 'text-content-2')}
                    >
                      {item.label}
                    </span>
                  )}
                </li>
              )
            })}
          </ol>
        </nav>
      )}

      <div className="flex flex-wrap items-start justify-between gap-s4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-s2">
            <h1 className="font-display text-2xl font-bold tracking-tight text-content">
              {title}
            </h1>
            {badge && (
              <span className="inline-flex items-center rounded-full border border-accent-line bg-accent-soft px-s2 py-0.5 font-data text-2xs uppercase tracking-wide text-accent">
                {badge}
              </span>
            )}
          </div>

          {subtitle && (
            <p className="mt-s1 max-w-prose text-sm text-content-2">{subtitle}</p>
          )}
        </div>

        {actions && <div className="flex flex-wrap items-center gap-s2">{actions}</div>}
      </div>
    </motion.div>
  )
}

PageHeader.displayName = 'PageHeader'
