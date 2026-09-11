import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useMotionPresets } from '@/utils/motion';

/**
 * T3.1 — the page wrapper. Roughly 30 pages hand-roll this same header block.
 *
 * Deliberately does NOT include a hero medallion: that pattern is what
 * `StatStrip` replaces. The header is a title, an optional breadcrumb, and the
 * page's actions — everything else on the page should be content.
 */

export interface Crumb {
  label: string;
  href?: string;
}

export interface PageShellProps {
  title: string;
  /** One line saying what this page is for, in the user's terms. */
  subtitle?: string;
  breadcrumb?: Crumb[];
  /** Buttons and controls for the page as a whole. */
  actions?: ReactNode;
  /** A StatStrip, usually. Sits directly under the header. */
  summary?: ReactNode;
  children: ReactNode;
  className?: string;
  /** Widens past the default reading measure for dense table pages. */
  wide?: boolean;
}

export function PageShell({
  title,
  subtitle,
  breadcrumb,
  actions,
  summary,
  children,
  className,
  wide = false,
}: PageShellProps): JSX.Element {
  const { page, rise } = useMotionPresets();

  return (
    <motion.div
      variants={page}
      initial="hidden"
      animate="visible"
      exit="exit"
      className={cn('mx-auto flex w-full flex-col gap-s6', wide ? 'max-w-page' : 'max-w-page', className)}
    >
      <motion.header variants={rise} className="flex flex-col gap-s3">
        {breadcrumb && breadcrumb.length > 0 && (
          <nav aria-label="Breadcrumb">
            <ol className="flex flex-wrap items-center gap-s1 font-data text-2xs text-content-3">
              {breadcrumb.map((crumb, index) => {
                const isLast = index === breadcrumb.length - 1;
                return (
                  <li key={`${crumb.label}-${index}`} className="flex items-center gap-s1">
                    {index > 0 && (
                      <ChevronRight aria-hidden="true" className="size-icon-inline opacity-50" />
                    )}
                    {crumb.href && !isLast ? (
                      <Link
                        to={crumb.href}
                        className="rounded-control transition-colors duration-micro ease-out hover:text-accent"
                      >
                        {crumb.label}
                      </Link>
                    ) : (
                      <span aria-current={isLast ? 'page' : undefined} className={cn(isLast && 'text-content-2')}>
                        {crumb.label}
                      </span>
                    )}
                  </li>
                );
              })}
            </ol>
          </nav>
        )}

        <div className="flex flex-wrap items-start justify-between gap-s4">
          <div className="min-w-0">
            <h1 className="font-display text-2xl font-bold tracking-tight text-content">{title}</h1>
            {subtitle && (
              <p className="mt-s1 max-w-prose text-sm text-content-2">{subtitle}</p>
            )}
          </div>

          {actions && <div className="flex flex-wrap items-center gap-s2">{actions}</div>}
        </div>
      </motion.header>

      {summary}

      <div className="flex flex-col gap-s6">{children}</div>
    </motion.div>
  );
}

PageShell.displayName = 'PageShell';
export default PageShell;
