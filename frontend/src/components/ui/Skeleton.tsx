import { motion } from 'framer-motion'

interface SkeletonTextProps {
  lines?: number
  width?: string
}

export function SkeletonText({ lines = 1, width = '100%' }: SkeletonTextProps) {
  return (
    <div className="space-y-2">
      {Array.from({ length: lines }).map((_, i) => (
        <div
          key={i}
          className="h-4 bg-slate-200 dark:bg-white/10 rounded animate-shimmer"
          style={{ width: i === 0 ? width : '80%' }}
        >
          <div className="h-full w-full bg-gradient-to-r from-transparent via-slate-300/30 dark:via-white/10 to-transparent animate-shimmer" />
        </div>
      ))}
    </div>
  )
}

interface SkeletonCardProps {
  height?: string
}

export function SkeletonCard({ height = '128px' }: SkeletonCardProps) {
  return (
    <motion.div
      className="rounded-2xl bg-white dark:bg-[#0f172a]/70 border border-slate-200 dark:border-slate-800 p-6 relative overflow-hidden shadow-xs"
      style={{ height }}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
    >
      <div className="absolute inset-0 bg-gradient-to-r from-transparent via-slate-200/30 dark:via-white/5 to-transparent animate-shimmer" />
      <div className="h-full flex items-center gap-4 relative z-10">
        <div className="w-14 h-14 rounded-xl bg-slate-200 dark:bg-white/10 animate-shimmer shrink-0" />
        <div className="flex-1 space-y-3">
          <div className="h-4 w-24 bg-slate-200 dark:bg-white/10 rounded animate-shimmer" />
          <div className="h-6 w-32 bg-slate-300 dark:bg-white/20 rounded animate-shimmer" />
        </div>
      </div>
    </motion.div>
  )
}

interface SkeletonTableProps {
  rows?: number
  cols?: number
}

export function SkeletonTable({ rows = 5, cols = 5 }: SkeletonTableProps) {
  return (
    <div className="rounded-2xl bg-white dark:bg-[#0f172a]/70 border border-slate-200 dark:border-slate-800 p-0 overflow-hidden shadow-xs">
      <table className="w-full">
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-800">
            {Array.from({ length: cols }).map((_, i) => (
              <th key={i} className="px-6 py-4 bg-slate-100 dark:bg-slate-900/60">
                <div className="h-4 w-16 bg-slate-200 dark:bg-white/10 rounded animate-shimmer" />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: rows }).map((_, i) => (
            <tr key={i} className="border-b border-slate-200 dark:border-slate-800/60">
              {Array.from({ length: cols }).map((_, j) => (
                <td key={j} className="px-6 py-4">
                  <div
                    className="h-4 bg-slate-200 dark:bg-white/10 rounded animate-shimmer"
                    style={{ width: j === 0 ? '60%' : '100%' }}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default {
  Text: SkeletonText,
  Card: SkeletonCard,
  Table: SkeletonTable,
}

SkeletonText.displayName = 'SkeletonText'
SkeletonCard.displayName = 'SkeletonCard'
SkeletonTable.displayName = 'SkeletonTable'