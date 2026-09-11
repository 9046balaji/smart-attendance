import { useMemo, useRef, useState, type ReactNode } from 'react';
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type Row,
  type SortingState,
  type VisibilityState,
} from '@tanstack/react-table';
import { useVirtualizer } from '@tanstack/react-virtual';
import { motion } from 'framer-motion';
import { ArrowDown, ArrowUp, ChevronsUpDown, Columns3, Download } from 'lucide-react';
import { cn } from '@/utils/cn';
import { useMotionPresets, transitions } from '@/utils/motion';
import { StateBlock } from './StateBlock';

/**
 * T3.6 — the table, rebuilt.
 *
 * The previous implementation sorted a plain array and rendered every row. That
 * is fine for 40 rows and unusable for the 12,000-row audit log or the 2,558-row
 * student directory, which are exactly the screens that need it.
 *
 * Rows are virtualised, so only what is on screen is in the DOM. Sorting,
 * filtering, column visibility and selection come from TanStack Table (v8 —
 * v9's API is still a moving target).
 *
 * The legacy `columns`/`data` prop shape is still accepted; see LegacyColumn.
 */

/* ── Legacy API, still used by ~20 call sites ──────────────────────────── */

export interface LegacyColumn<T> {
  key: keyof T | string;
  header: string;
  sortable?: boolean;
  render?: (row: T) => ReactNode;
  width?: string;
}

export interface DataTableProps<T> {
  /** Legacy column shape. Converted to TanStack ColumnDefs internally. */
  columns: LegacyColumn<T>[];
  data: T[];
  loading?: boolean;
  emptyMessage?: string;
  /** @deprecated theming now comes from tokens */
  theme?: 'dark' | 'light';
  onRowClick?: (row: T) => void;
  pagination?: {
    page: number;
    total: number;
    perPage: number;
    onPageChange: (p: number) => void;
  };

  /* ── New capabilities ─────────────────────────────────────────────── */
  /** Free-text filter applied across all columns. */
  globalFilter?: string;
  /** Enables per-row checkboxes and the bulk action bar. */
  selectable?: boolean;
  onSelectionChange?: (rows: T[]) => void;
  bulkActions?: ReactNode;
  /** Shows the column visibility menu. */
  columnToggle?: boolean;
  /** Shows a CSV export button. */
  exportFileName?: string;
  /** Row height in px — must match the rendered row for virtualisation. */
  rowHeight?: number;
  /** Above this row count, switch to virtualised rendering. */
  virtualizeAfter?: number;
  /** Max height of the scroll container when virtualised. */
  maxHeight?: number;
  emptyAction?: { label: string; onClick: () => void };
  className?: string;
}

function toCsv<T extends object>(rows: T[], columns: LegacyColumn<T>[]): string {
  const escape = (value: unknown): string => {
    const text = value === null || value === undefined ? '' : String(value);
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const header = columns.map((c) => escape(c.header)).join(',');
  const body = rows
    .map((row) => columns.map((c) => escape((row as Record<string, unknown>)[c.key as string])).join(','))
    .join('\n');
  return `${header}\n${body}`;
}

export default function DataTable<T extends object>({
  columns,
  data,
  loading = false,
  emptyMessage = 'Nothing here yet',
  onRowClick,
  pagination,
  globalFilter,
  selectable = false,
  onSelectionChange,
  bulkActions,
  columnToggle = false,
  exportFileName,
  rowHeight = 44,
  virtualizeAfter = 60,
  maxHeight = 560,
  emptyAction,
  className,
}: DataTableProps<T>): JSX.Element {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [rowSelection, setRowSelection] = useState<Record<string, boolean>>({});
  const [columnVisibility, setColumnVisibility] = useState<VisibilityState>({});
  const [menuOpen, setMenuOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const { reduced } = useMotionPresets();

  const columnDefs = useMemo<ColumnDef<T>[]>(() => {
    const defs: ColumnDef<T>[] = columns.map((column) => ({
      id: String(column.key),
      accessorFn: (row) => (row as Record<string, unknown>)[column.key as string],
      header: column.header,
      enableSorting: column.sortable !== false,
      meta: { width: column.width },
      cell: column.render
        ? (ctx) => column.render!(ctx.row.original)
        : (ctx) => {
            const value = ctx.getValue();
            return value === null || value === undefined || value === '' ? '—' : String(value);
          },
    }));

    if (selectable) {
      defs.unshift({
        id: '__select',
        size: 40,
        enableSorting: false,
        header: ({ table }) => (
          <input
            type="checkbox"
            aria-label="Select all rows"
            className="size-icon-inline accent-[var(--sc-accent)]"
            checked={table.getIsAllRowsSelected()}
            ref={(el) => {
              if (el) el.indeterminate = table.getIsSomeRowsSelected() && !table.getIsAllRowsSelected();
            }}
            onChange={table.getToggleAllRowsSelectedHandler()}
          />
        ),
        cell: ({ row }) => (
          <input
            type="checkbox"
            aria-label={`Select row ${row.index + 1}`}
            className="size-icon-inline accent-[var(--sc-accent)]"
            checked={row.getIsSelected()}
            onChange={row.getToggleSelectedHandler()}
            onClick={(e) => e.stopPropagation()}
          />
        ),
      });
    }

    return defs;
  }, [columns, selectable]);

  const table = useReactTable({
    data,
    columns: columnDefs,
    state: { sorting, rowSelection, columnVisibility, globalFilter },
    onSortingChange: setSorting,
    onColumnVisibilityChange: setColumnVisibility,
    onRowSelectionChange: (updater) => {
      const next = typeof updater === 'function' ? updater(rowSelection) : updater;
      setRowSelection(next);
      if (onSelectionChange) {
        const selected = Object.keys(next)
          .filter((key) => next[key])
          .map((key) => data[Number(key)])
          .filter(Boolean);
        onSelectionChange(selected);
      }
    },
    enableRowSelection: selectable,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  const rows = table.getRowModel().rows;
  const shouldVirtualize = rows.length > virtualizeAfter;

  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowHeight,
    overscan: 12,
    enabled: shouldVirtualize,
  });

  const virtualRows = virtualizer.getVirtualItems();
  const paddingTop = shouldVirtualize && virtualRows.length > 0 ? virtualRows[0].start : 0;
  const paddingBottom =
    shouldVirtualize && virtualRows.length > 0
      ? virtualizer.getTotalSize() - virtualRows[virtualRows.length - 1].end
      : 0;

  const selectedCount = Object.values(rowSelection).filter(Boolean).length;

  const renderRow = (row: Row<T>) => (
    <motion.tr
      key={row.id}
      // T5.5 — filtering animates the set rather than replacing it. Only when
      // not virtualised: layout animation on virtual rows fights the
      // virtualiser's own absolute positioning.
      layout={!shouldVirtualize && !reduced ? 'position' : false}
      transition={transitions.transition}
      onClick={onRowClick ? () => onRowClick(row.original) : undefined}
      style={shouldVirtualize ? { height: rowHeight } : undefined}
      className={cn(
        'border-b border-line-soft transition-colors duration-micro ease-out',
        row.getIsSelected() ? 'bg-accent-soft' : 'hover:bg-surface-2',
        onRowClick && 'cursor-pointer'
      )}
    >
      {row.getVisibleCells().map((cell) => (
        <td key={cell.id} className="px-s4 py-s2 text-sm text-content-2">
          {flexRender(cell.column.columnDef.cell, cell.getContext())}
        </td>
      ))}
    </motion.tr>
  );

  if (loading) {
    return (
      <div className={cn('rounded-card border border-line bg-surface', className)}>
        <StateBlock kind="loading" title="Loading rows…" compact />
      </div>
    );
  }

  if (data.length === 0) {
    return (
      <div className={cn('rounded-card border border-line bg-surface', className)}>
        <StateBlock
          kind="empty"
          title={emptyMessage}
          description="Nothing matched the current view."
          action={emptyAction}
          compact
        />
      </div>
    );
  }

  return (
    <div className={cn('overflow-hidden rounded-card border border-line bg-surface shadow-e1', className)}>
      {/* Toolbar — only rendered when it has something to show */}
      {(selectable || columnToggle || exportFileName) && (
        <div className="flex flex-wrap items-center gap-s3 border-b border-line bg-surface-2 px-s4 py-s2">
          {selectedCount > 0 ? (
            <>
              <span className="font-data text-2xs font-semibold text-accent">
                {selectedCount} selected
              </span>
              {bulkActions}
              <button
                type="button"
                onClick={() => setRowSelection({})}
                className="rounded-control px-s2 py-1 font-data text-2xs text-content-3 hover:text-content"
              >
                Clear
              </button>
            </>
          ) : (
            <span className="font-data text-2xs text-content-3">
              {rows.length.toLocaleString()} {rows.length === 1 ? 'row' : 'rows'}
            </span>
          )}

          <div className="relative ml-auto flex items-center gap-s2">
            {columnToggle && (
              <>
                <button
                  type="button"
                  onClick={() => setMenuOpen((v) => !v)}
                  aria-expanded={menuOpen}
                  className="inline-flex items-center gap-s1 rounded-control border border-line bg-surface px-s2 py-1 font-data text-2xs text-content-2 hover:border-line-strong"
                >
                  <Columns3 aria-hidden="true" className="size-icon-inline" />
                  Columns
                </button>
                {menuOpen && (
                  <div className="absolute right-0 top-full z-20 mt-s1 w-48 rounded-control border border-line bg-surface p-s2 shadow-e3">
                    {table.getAllLeafColumns()
                      .filter((col) => col.id !== '__select')
                      .map((col) => (
                        <label
                          key={col.id}
                          className="flex cursor-pointer items-center gap-s2 rounded-control px-s2 py-1 text-xs text-content-2 hover:bg-surface-2"
                        >
                          <input
                            type="checkbox"
                            className="size-icon-inline accent-[var(--sc-accent)]"
                            checked={col.getIsVisible()}
                            onChange={col.getToggleVisibilityHandler()}
                          />
                          {String(col.columnDef.header)}
                        </label>
                      ))}
                  </div>
                )}
              </>
            )}

            {exportFileName && (
              <button
                type="button"
                onClick={() => {
                  const csv = toCsv(rows.map((r) => r.original), columns);
                  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
                  const link = document.createElement('a');
                  link.href = url;
                  link.download = `${exportFileName}.csv`;
                  link.click();
                  URL.revokeObjectURL(url);
                }}
                className="inline-flex items-center gap-s1 rounded-control border border-line bg-surface px-s2 py-1 font-data text-2xs text-content-2 hover:border-line-strong"
              >
                <Download aria-hidden="true" className="size-icon-inline" />
                CSV
              </button>
            )}
          </div>
        </div>
      )}

      <div
        ref={scrollRef}
        className="scroll-x overflow-y-auto"
        style={shouldVirtualize ? { maxHeight } : undefined}
      >
        <table className="w-full border-collapse">
          <thead className="sticky top-0 z-10 bg-surface-2">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const canSort = header.column.getCanSort();
                  const sorted = header.column.getIsSorted();
                  const SortIcon = sorted === 'asc' ? ArrowUp : sorted === 'desc' ? ArrowDown : ChevronsUpDown;
                  const width = (header.column.columnDef.meta as { width?: string } | undefined)?.width;

                  return (
                    <th
                      key={header.id}
                      scope="col"
                      style={width ? { width } : undefined}
                      className="border-b border-line px-s4 py-s2 text-left"
                    >
                      {canSort ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          aria-label={`Sort by ${String(header.column.columnDef.header)}`}
                          className="inline-flex items-center gap-s1 rounded-control font-data text-2xs font-semibold uppercase tracking-wide text-content-3 transition-colors duration-micro ease-out hover:text-content"
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <SortIcon
                            aria-hidden="true"
                            className={cn('size-icon-inline', sorted ? 'text-accent' : 'opacity-40')}
                          />
                        </button>
                      ) : (
                        <span className="font-data text-2xs font-semibold uppercase tracking-wide text-content-3">
                          {flexRender(header.column.columnDef.header, header.getContext())}
                        </span>
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>

          <tbody>
            {shouldVirtualize ? (
              <>
                {paddingTop > 0 && <tr style={{ height: paddingTop }} aria-hidden="true" />}
                {virtualRows.map((virtualRow) => renderRow(rows[virtualRow.index]))}
                {paddingBottom > 0 && <tr style={{ height: paddingBottom }} aria-hidden="true" />}
              </>
            ) : (
              rows.map(renderRow)
            )}
          </tbody>
        </table>
      </div>

      {pagination && (
        <div className="flex items-center justify-between gap-s3 border-t border-line bg-surface-2 px-s4 py-s2">
          <span className="font-data text-2xs text-content-3">
            Page {pagination.page} of {Math.max(1, Math.ceil(pagination.total / pagination.perPage))}
          </span>
          <div className="flex gap-s2">
            <button
              type="button"
              disabled={pagination.page <= 1}
              onClick={() => pagination.onPageChange(pagination.page - 1)}
              className="rounded-control border border-line bg-surface px-s3 py-1 font-data text-2xs text-content-2 disabled:opacity-40 hover:border-line-strong"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={pagination.page * pagination.perPage >= pagination.total}
              onClick={() => pagination.onPageChange(pagination.page + 1)}
              className="rounded-control border border-line bg-surface px-s3 py-1 font-data text-2xs text-content-2 disabled:opacity-40 hover:border-line-strong"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

DataTable.displayName = 'DataTable';
