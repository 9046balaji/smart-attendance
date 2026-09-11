import { useCallback, useMemo, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Search, X } from 'lucide-react';
import { cn } from '@/utils/cn';
import { transitions } from '@/utils/motion';

/**
 * T3.8 — the filter bar, rebuilt.
 *
 * The previous version was a styled flex row: callers passed their own inputs
 * and kept filter state in local `useState`. That meant a filtered view could
 * not be linked, bookmarked or restored after a refresh — on screens like the
 * 2,558-row student directory or the 12,000-row audit log, that is the
 * difference between a usable tool and a toy.
 *
 * State now lives in the URL. Active filters render as removable chips, so what
 * is being filtered is always visible rather than buried inside collapsed
 * selects.
 */

export interface FilterOption {
  value: string;
  label: string;
}

export interface FilterDef {
  /** URL query parameter name. */
  key: string;
  label: string;
  options: FilterOption[];
}

export interface FilterBarProps {
  /** Select-style filters, synced to the query string. */
  filters?: FilterDef[];
  /** Adds a debounce-free search box bound to `?q=`. */
  searchable?: boolean;
  searchPlaceholder?: string;
  /** Extra controls (date pickers, toggles) rendered inline. */
  children?: ReactNode;
  /** Called after any change, with the full current filter state. */
  onChange?: (values: Record<string, string>) => void;
  className?: string;

  /** @deprecated URL state is cleared by the built-in Reset. */
  onReset?: () => void;
}

export default function FilterBar({
  filters = [],
  searchable = false,
  searchPlaceholder = 'Search…',
  children,
  onChange,
  className,
}: FilterBarProps): JSX.Element {
  const [params, setParams] = useSearchParams();

  const setParam = useCallback(
    (key: string, value: string) => {
      const next = new URLSearchParams(params);
      if (value) next.set(key, value);
      else next.delete(key);
      // Page number is meaningless once the result set changes.
      next.delete('page');
      setParams(next, { replace: true });
      onChange?.(Object.fromEntries(next.entries()));
    },
    [params, setParams, onChange]
  );

  const clearAll = useCallback(() => {
    const next = new URLSearchParams(params);
    for (const filter of filters) next.delete(filter.key);
    next.delete('q');
    next.delete('page');
    setParams(next, { replace: true });
    onChange?.(Object.fromEntries(next.entries()));
  }, [params, filters, setParams, onChange]);

  const search = params.get('q') ?? '';

  const activeChips = useMemo(() => {
    const chips: Array<{ key: string; label: string; value: string }> = [];
    for (const filter of filters) {
      const value = params.get(filter.key);
      if (!value) continue;
      const option = filter.options.find((o) => o.value === value);
      chips.push({ key: filter.key, label: `${filter.label}: ${option?.label ?? value}`, value });
    }
    if (search) chips.push({ key: 'q', label: `Search: ${search}`, value: search });
    return chips;
  }, [filters, params, search]);

  return (
    <div className={cn('flex flex-col gap-s3', className)}>
      <div className="flex flex-wrap items-center gap-s3 rounded-card border border-line bg-surface px-s4 py-s3 shadow-e1">
        {searchable && (
          <div className="relative min-w-[200px] flex-1">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-s3 top-1/2 size-icon-control -translate-y-1/2 text-content-3"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => setParam('q', e.target.value)}
              placeholder={searchPlaceholder}
              aria-label={searchPlaceholder}
              className="w-full rounded-control border border-line bg-surface-2 py-s2 pl-s8 pr-s3 text-sm text-content outline-none placeholder:text-content-3 focus-visible:border-accent"
            />
          </div>
        )}

        {filters.map((filter) => (
          <label key={filter.key} className="flex items-center gap-s2">
            <span className="eyebrow">{filter.label}</span>
            <select
              value={params.get(filter.key) ?? ''}
              onChange={(e) => setParam(filter.key, e.target.value)}
              className="rounded-control border border-line bg-surface-2 px-s3 py-s2 text-sm text-content outline-none focus-visible:border-accent"
            >
              <option value="">All</option>
              {filter.options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        ))}

        {children}
      </div>

      {/* Active filters stay visible instead of hiding inside the selects. */}
      <AnimatePresence initial={false}>
        {activeChips.length > 0 && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={transitions.transition}
            className="flex flex-wrap items-center gap-s2 overflow-hidden"
          >
            {activeChips.map((chip) => (
              <motion.button
                key={chip.key}
                layout
                type="button"
                onClick={() => setParam(chip.key, '')}
                className="inline-flex items-center gap-s1 rounded-pill border border-accent-line bg-accent-soft px-s3 py-1 font-data text-2xs font-semibold text-accent transition-colors duration-micro ease-out hover:border-accent"
              >
                {chip.label}
                <X aria-hidden="true" className="size-icon-inline" />
                <span className="sr-only">Remove filter</span>
              </motion.button>
            ))}
            <button
              type="button"
              onClick={clearAll}
              className="rounded-control px-s2 py-1 font-data text-2xs text-content-3 transition-colors duration-micro ease-out hover:text-content"
            >
              Clear all
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

FilterBar.displayName = 'FilterBar';
