import { ReactNode, useState, useMemo } from 'react'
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
  theme = 'dark',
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
            <thead className={cn(
              'border-b',
              theme === 'light' ? 'bg-slate-100 border-slate-200' : 'bg-white/5 border-white/10'
            )}>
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
                <tr key={i} className={cn('border-b', theme === 'light' ? 'border-slate-100' : 'border-white/5')}>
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
          <thead className={cn(
            'sticky top-0 z-20 border-b',
            theme === 'light'
              ? 'bg-slate-100/95 backdrop-blur-md border-slate-200'
              : 'bg-[#111827] backdrop-blur-xl border-white/10'
          )}>
            <tr>
              {columns.map((col, i) => (
                <th
                  key={i}
                  onClick={() => handleSort(col.key as string, col.sortable)}
                  style={{ width: col.width }}
                  className={cn(
                    'px-6 py-4 text-left text-xs font-medium uppercase tracking-wider',
                    theme === 'light' ? 'text-slate-600' : 'text-muted',
                    col.sortable && (theme === 'light' ? 'cursor-pointer hover:bg-slate-200/60 select-none' : 'cursor-pointer hover:bg-white/5 select-none')
                  )}
                >
                  <div className="flex items-center gap-2">
                    {col.header}
                    {col.sortable && (
                      <span className={cn(
                        'transition-transform',
                        sortKey === col.key ? 'opacity-100' : 'opacity-50',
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
          <tbody>
            {visibleData.length === 0 ? (
              <tr>
                <td colSpan={columns.length}>
                  <div className={cn(
                    'py-12 px-6 text-center flex flex-col items-center gap-3',
                    theme === 'light' ? 'text-slate-500' : 'text-muted'
                  )}>
                    <div className={cn(
                      'w-16 h-16 rounded-full flex items-center justify-center text-2xl',
                      theme === 'light' ? 'bg-slate-100' : 'bg-white/5'
                    )}>
                      📊
                    </div>
                    <p className="text-sm italic">{emptyMessage}</p>
                  </div>
                </td>
              </tr>
            ) : (
              visibleData.map((row, rowIndex) => (
                <tr
                  key={rowIndex}
                  onClick={() => onRowClick?.(row)}
                  className={cn(
                    'group relative transition-all',
                    theme === 'light' ? 'border-b border-slate-100' : 'border-b border-white/5',
                    onRowClick && (theme === 'light' ? 'cursor-pointer hover:bg-slate-100/70' : 'cursor-pointer hover:bg-white/5')
                  )}
                >
                  <td className="absolute left-0 top-0 bottom-0 w-0.5 bg-cyan/40 opacity-0 group-hover:opacity-100 transition-opacity duration-200" />
                  {columns.map((col, colIndex) => (
                    <td
                      key={colIndex}
                      style={{ width: col.width }}
                      className={cn(
                        'px-6 py-4 whitespace-nowrap text-sm',
                        theme === 'light' ? 'text-slate-800' : 'text-primary'
                      )}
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
        <div className={cn(
          'flex items-center justify-between px-6 py-4 border-t',
          theme === 'light' ? 'border-slate-200' : 'border-white/10'
        )}>
          <div className={cn('text-sm', theme === 'light' ? 'text-slate-600' : 'text-muted')}>
            Showing {Math.min(pagination.page * pagination.perPage - pagination.perPage + 1, pagination.total)} to {Math.min(pagination.page * pagination.perPage, pagination.total)} of {pagination.total}
          </div>
          
          <div className="flex items-center gap-2">
            <button
              onClick={() => pagination.onPageChange(pagination.page - 1)}
              disabled={pagination.page === 1}
              className={cn(
                'px-3 py-1.5 rounded-md text-sm transition-all',
                theme === 'light' ? 'bg-slate-100 hover:bg-slate-200 text-slate-800' : 'bg-white/5 hover:bg-white/10 text-primary',
                'disabled:opacity-40 disabled:cursor-not-allowed'
              )}
            >
              Previous
            </button>
            
            <div className="flex items-center gap-1">
              {getPageButtons().map((btn, i) => (
                btn === '...' ? (
                  <span key={`dots-${i}`} className={cn('px-2', theme === 'light' ? 'text-slate-500' : 'text-muted')}>...</span>
                ) : (
                  <button
                    key={btn as number}
                    onClick={() => pagination.onPageChange(btn as number)}
                    className={cn(
                      'min-w-8 px-3 py-1.5 rounded-md text-sm font-medium transition-all',
                      btn === pagination.page
                        ? 'bg-cyan/20 text-cyan ring-1 ring-cyan/50'
                        : theme === 'light'
                          ? 'bg-slate-100 hover:bg-slate-200 text-slate-800'
                          : 'bg-white/5 hover:bg-white/10 text-primary'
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
              className={cn(
                'px-3 py-1.5 rounded-md text-sm transition-all',
                theme === 'light' ? 'bg-slate-100 hover:bg-slate-200 text-slate-800' : 'bg-white/5 hover:bg-white/10 text-primary',
                'disabled:opacity-40 disabled:cursor-not-allowed'
              )}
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