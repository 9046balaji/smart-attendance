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
          className="h-4 bg-white/10 rounded animate-shimmer"
          style={{ width: i === 0 ? width : '80%' }}
        >
          <div className="h-full w-full bg-gradient-to-r from-transparent via-white/10 to-transparent animate-shimmer" />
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
      className="glass p-6 relative overflow-hidden"
      style={{ height }}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
    >
      <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/5 to-transparent animate-shimmer" />
      <div className="h-full flex items-center gap-4 relative z-10">
        <div className="w-14 h-14 rounded-xl bg-white/10 animate-shimmer" />
        <div className="flex-1 space-y-3">
          <div className="h-4 w-24 bg-white/10 rounded animate-shimmer" />
          <div className="h-6 w-32 bg-white/20 rounded animate-shimmer" />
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
    <div className="glass p-0 overflow-hidden">
      <table className="w-full">
        <thead>
          <tr>
            {Array.from({ length: cols }).map((_, i) => (
              <th key={i} className="px-6 py-4 bg-white/5">
                <div className="h-4 w-16 bg-white/10 rounded animate-shimmer" />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: rows }).map((_, i) => (
            <tr key={i} className="border-b border-white/5">
              {Array.from({ length: cols }).map((_, j) => (
                <td key={j} className="px-6 py-4">
                  <div
                    className="h-4 bg-white/10 rounded animate-shimmer"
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