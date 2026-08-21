import { ReactNode, useState, useMemo } from 'react'
import { Inbox } from 'lucide-react'
import { cn } from '@/utils/cn'
import GlassCard from './GlassCard'
import { SkeletonText } from './Skeleton'

interface Column<T> {
  key: keyof T | string
  header: string
  sortable?: boolean
  render?: (row: T) => ReactNode
  width?: string
}

interface DataTableProps<T> {
  columns: Column<T>[]
  data: T[]
  loading?: boolean
  emptyMessage?: string
  theme?: 'dark' | 'light'
  onRowClick?: (row: T) => void
  pagination?: {
    page: number
    total: number
    perPage: number
    onPageChange: (p: number) => void
  }
}

type SortableValue = string | number | boolean | Date | null | undefined

export default function DataTable<T extends object>({
  columns,
  data,
  loading = false,
  emptyMessage = 'No data available',
  theme: _theme,
  onRowClick,
  pagination,
}: DataTableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null)
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('asc')

  const visibleData = useMemo(() => {
    if (!sortKey) return data
    
    const sorted = [...data].sort((a, b) => {
      const aVal = (a as Record<string, unknown>)[sortKey] as SortableValue
      const bVal = (b as Record<string, unknown>)[sortKey] as SortableValue

      if (aVal == null && bVal == null) return 0
      if (aVal == null) return sortDirection === 'asc' ? -1 : 1
      if (bVal == null) return sortDirection === 'asc' ? 1 : -1

      const aComparable = aVal instanceof Date ? aVal.getTime() : aVal
      const bComparable = bVal instanceof Date ? bVal.getTime() : bVal
      
      if (sortDirection === 'asc') {
        return aComparable > bComparable ? 1 : -1
      }
      return aComparable < bComparable ? 1 : -1
    })
    
    return sorted
  }, [data, sortKey, sortDirection])

  const handleSort = (key: string, sortable?: boolean) => {
    if (!sortable) return
    
    if (sortKey === key) {
      setSortDirection(prev => prev === 'asc' ? 'desc' : 'asc')
    } else {
      setSortKey(key)
      setSortDirection('asc')
    }
  }

  const pageCount = pagination ? Math.ceil(pagination.total / pagination.perPage) : 0
  const maxPageButtons = 5
  
  const getPageButtons = () => {
    if (!pagination || pageCount <= 1) return []
    
    const buttons: (number | string)[] = []
    const current = pagination.page
    
    let start = Math.max(1, current - Math.floor(maxPageButtons / 2))
    let end = Math.min(pageCount, start + maxPageButtons - 1)
    
    if (end - start + 1 < maxPageButtons) {
      start = Math.max(1, end - maxPageButtons + 1)
    }
    
    if (start > 1) buttons.push(1)
    if (start > 2) buttons.push('...')
    
    for (let i = start; i <= end; i++) {
      buttons.push(i)
    }
    
    if (end < pageCount - 1) buttons.push('...')
    if (end < pageCount) buttons.push(pageCount)
    
    return buttons
  }

  if (loading) {
    return (
      <GlassCard padding="none" className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800">
              <tr>
                {columns.map((_, i) => (
                  <th key={i} className="px-6 py-4 text-left">
                    <SkeletonText width="60%" />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: 5 }).map((_, i) => (
                <tr key={i} className="border-b border-slate-200 dark:border-slate-800">
                  {columns.map((_, j) => (
                    <td key={j} className="px-6 py-4">
                      <SkeletonText />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassCard>
    )
  }

  return (
    <GlassCard padding="none" className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead className="sticky top-0 z-20 border-b bg-slate-100/90 dark:bg-slate-900/90 backdrop-blur-md border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            <tr>
              {columns.map((col, i) => (
                <th
                  key={i}
                  onClick={() => handleSort(col.key as string, col.sortable)}
                  style={{ width: col.width }}
                  className={cn(
                    'px-6 py-4 text-left text-xs font-semibold uppercase tracking-wider',
                    col.sortable && 'cursor-pointer hover:bg-slate-200/60 dark:hover:bg-slate-800/60 select-none'
                  )}
                >
                  <div className="flex items-center gap-2">
                    {col.header}
                    {col.sortable && (
                      <span className={cn(
                        'transition-transform',
                        sortKey === col.key ? 'opacity-100' : 'opacity-40',
                        sortKey === col.key && sortDirection === 'desc' && 'rotate-180'
                      )}>
                        ↑
                      </span>
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {visibleData.length === 0 ? (
              <tr>
                <td colSpan={columns.length}>
                  <div className="py-16 px-6 text-center flex flex-col items-center justify-center gap-3 text-slate-500 dark:text-slate-400 font-mono">
                    <div className="w-12 h-12 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-center text-slate-400 dark:text-slate-500 shadow-inner">
                      <Inbox className="w-6 h-6" />
                    </div>
                    <p className="text-xs font-semibold text-slate-600 dark:text-slate-400">{emptyMessage}</p>
                  </div>
                </td>
              </tr>
            ) : (
              visibleData.map((row, rowIndex) => (
                <tr
                  key={rowIndex}
                  onClick={() => onRowClick?.(row)}
                  className={cn(
                    'group relative transition-all hover:bg-slate-100/60 dark:hover:bg-slate-800/40',
                    onRowClick && 'cursor-pointer'
                  )}
                >
                  <td className="absolute left-0 top-0 bottom-0 w-0.5 bg-[#0ea5e9]/60 opacity-0 group-hover:opacity-100 transition-opacity duration-200" />
                  {columns.map((col, colIndex) => (
                    <td
                      key={colIndex}
                      style={{ width: col.width }}
                      className="px-6 py-4 whitespace-nowrap text-sm text-slate-800 dark:text-slate-200"
                    >
                      {col.render ? col.render(row) : (col.key ? String((row as Record<string, unknown>)[col.key as string] ?? '-') : '-')}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      
      {pagination && pageCount > 1 && (
        <div className="flex items-center justify-between px-6 py-4 border-t border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400">
          <div className="text-sm">
            Showing {Math.min(pagination.page * pagination.perPage - pagination.perPage + 1, pagination.total)} to {Math.min(pagination.page * pagination.perPage, pagination.total)} of {pagination.total}
          </div>
          
          <div className="flex items-center gap-2">
            <button
              onClick={() => pagination.onPageChange(pagination.page - 1)}
              disabled={pagination.page === 1}
              className="px-3 py-1.5 rounded-md text-sm transition-all bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              Previous
            </button>
            
            <div className="flex items-center gap-1">
              {getPageButtons().map((btn, i) => (
                btn === '...' ? (
                  <span key={`dots-${i}`} className="px-2 text-slate-500">...</span>
                ) : (
                  <button
                    key={btn as number}
                    onClick={() => pagination.onPageChange(btn as number)}
                    className={cn(
                      'min-w-8 px-3 py-1.5 rounded-md text-sm font-medium transition-all cursor-pointer',
                      btn === pagination.page
                        ? 'bg-[#0ea5e9]/20 text-[#0ea5e9] border border-[#0ea5e9]/40'
                        : 'bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200'
                    )}
                  >
                    {btn}
                  </button>
                )
              ))}
            </div>
            
            <button
              onClick={() => pagination.onPageChange(pagination.page + 1)}
              disabled={pagination.page === pageCount}
              className="px-3 py-1.5 rounded-md text-sm transition-all bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </GlassCard>
  )
}

DataTable.displayName = 'DataTable'