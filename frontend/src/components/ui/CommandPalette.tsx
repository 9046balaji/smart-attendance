import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Search, CornerDownLeft } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useAuthStore } from '@/store/authStore';
import { useUIStore } from '@/store/uiStore';
import { canAccess } from '@/utils/roleGuard';
import { useMotionPresets, transitions } from '@/utils/motion';
import { NAV_GROUPS, type NavEntry } from '@/config/navigation';

/**
 * T3.9 — Ctrl/Cmd+K over every route the current role can reach.
 *
 * This is the actual fix for admin navigation. A 30-item flat sidebar is not
 * navigable and no amount of grouping or animation makes it so; a keyboard
 * palette is both cheaper than the visual work and more effective.
 *
 * Results are filtered by the same `canAccess` guard the sidebar uses, so the
 * palette can never offer a route the role would be bounced from.
 */

interface Command {
  id: string;
  label: string;
  group: string;
  keywords: string;
  run: () => void;
}

/** Subsequence match — "stdrep" finds "Student Reports". */
function fuzzyScore(haystack: string, needle: string): number {
  if (!needle) return 1;
  const text = haystack.toLowerCase();
  const query = needle.toLowerCase();

  const direct = text.indexOf(query);
  if (direct === 0) return 1000;
  if (direct > 0) return 500 - direct;

  let score = 0;
  let cursor = 0;
  for (const char of query) {
    const found = text.indexOf(char, cursor);
    if (found === -1) return 0;
    // Consecutive characters are worth more than scattered ones.
    score += found === cursor ? 3 : 1;
    cursor = found + 1;
  }
  return score;
}

export function CommandPalette(): JSX.Element | null {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const navigate = useNavigate();
  const { user, role: storeRole } = useAuthStore();
  const { toggleTheme, setDensity, density } = useUIStore();
  const { reduced } = useMotionPresets();

  const role = user?.role ?? storeRole;

  const close = useCallback(() => {
    setOpen(false);
    setQuery('');
    setActive(0);
  }, []);

  const commands = useMemo<Command[]>(() => {
    if (!role) return [];

    const routes: Command[] = NAV_GROUPS.flatMap((group) =>
      group.items
        .filter((item: NavEntry) => canAccess(role, item.id))
        .map((item: NavEntry) => ({
          id: `route:${item.id}`,
          label: item.label,
          group: group.label,
          keywords: `${item.label} ${item.keywords ?? ''} ${item.path}`,
          run: () => navigate(item.path),
        }))
    );

    const actions: Command[] = [
      {
        id: 'action:theme',
        label: 'Toggle light / dark theme',
        group: 'Actions',
        keywords: 'theme dark light appearance contrast',
        run: toggleTheme,
      },
      {
        id: 'action:density',
        label: density === 'compact' ? 'Switch to comfortable density' : 'Switch to compact density',
        group: 'Actions',
        keywords: 'density compact comfortable spacing rows',
        run: () => setDensity(density === 'compact' ? 'comfortable' : 'compact'),
      },
    ];

    return [...routes, ...actions];
  }, [role, navigate, toggleTheme, setDensity, density]);

  const results = useMemo(() => {
    const scored = commands
      .map((command) => ({ command, score: fuzzyScore(command.keywords, query) }))
      .filter((entry) => entry.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 40);
    return scored.map((entry) => entry.command);
  }, [commands, query]);

  // Open/close shortcut. Registered once, independent of palette state.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  // Keep the highlighted row in view when arrowing past the fold.
  useEffect(() => {
    if (!open) return;
    const node = listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`);
    node?.scrollIntoView({ block: 'nearest' });
  }, [active, open]);

  if (typeof document === 'undefined' || !role) return null;

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      close();
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActive((i) => (results.length === 0 ? 0 : (i + 1) % results.length));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActive((i) => (results.length === 0 ? 0 : (i - 1 + results.length) % results.length));
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const command = results[active];
      if (command) {
        command.run();
        close();
      }
    }
  };

  let lastGroup = '';

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={transitions.micro}
          className="fixed inset-0 z-[100] flex items-start justify-center p-s4 pt-[12vh]"
          style={{ background: 'var(--sc-overlay)' }}
          onClick={close}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            initial={{ opacity: 0, y: reduced ? 0 : -8, scale: reduced ? 1 : 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, scale: reduced ? 1 : 0.98 }}
            transition={transitions.transition}
            onClick={(e) => e.stopPropagation()}
            onKeyDown={onKeyDown}
            className="w-full max-w-[560px] overflow-hidden rounded-modal border border-line bg-surface shadow-e4"
          >
            <div className="flex items-center gap-s3 border-b border-line px-s4">
              <Search aria-hidden="true" className="size-icon-section shrink-0 text-content-3" />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search pages and actions…"
                aria-label="Search pages and actions"
                className="w-full bg-transparent py-s3 text-md text-content outline-none placeholder:text-content-3"
              />
              <kbd className="shrink-0 rounded-control border border-line px-s2 py-0.5 font-data text-2xs text-content-3">
                esc
              </kbd>
            </div>

            <div ref={listRef} className="max-h-[52vh] overflow-y-auto p-s2">
              {results.length === 0 ? (
                <p className="px-s3 py-s6 text-center text-sm text-content-3">
                  No pages or actions match “{query}”.
                </p>
              ) : (
                results.map((command, index) => {
                  const showGroup = command.group !== lastGroup;
                  lastGroup = command.group;
                  return (
                    <div key={command.id}>
                      {showGroup && (
                        <p className="eyebrow px-s3 pb-s1 pt-s3">{command.group}</p>
                      )}
                      <button
                        type="button"
                        data-index={index}
                        onMouseEnter={() => setActive(index)}
                        onClick={() => {
                          command.run();
                          close();
                        }}
                        className={cn(
                          'flex w-full items-center justify-between gap-s3 rounded-control px-s3 py-s2 text-left text-sm transition-colors duration-micro ease-out',
                          index === active
                            ? 'bg-accent-soft text-accent'
                            : 'text-content-2 hover:bg-surface-2'
                        )}
                      >
                        <span className="truncate">{command.label}</span>
                        {index === active && (
                          <CornerDownLeft aria-hidden="true" className="size-icon-inline shrink-0 opacity-60" />
                        )}
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body
  );
}

CommandPalette.displayName = 'CommandPalette';
export default CommandPalette;
