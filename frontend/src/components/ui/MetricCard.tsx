import { ReactNode, useState, useEffect, useRef } from 'react'
import { motion } from 'framer-motion'
import { cn } from '@/utils/cn'

interface MetricCardProps {
  title: string
  value: number | string
  unit?: string
  icon: ReactNode
  trend?: { value: number; label: string; up: boolean }
  glow?: 'cyan' | 'violet' | 'green' | 'red' | 'amber' | 'yellow' | 'blue'
  loading?: boolean
  subtitle?: string
}

export default function MetricCard({
  title,
  value,
  unit,
  icon,
  trend,
  glow = 'cyan',
  loading = false,
  subtitle,
}: MetricCardProps) {
  const [displayValue, setDisplayValue] = useState(0)
  const startRef = useRef<number | null>(null)
  const duration = 1200
  const isNumberValue = typeof value === 'number'

  useEffect(() => {
    if (loading || !isNumberValue) return

    const targetValue = value
    const startValue = 0
    
    const animate = (timestamp: number) => {
      if (!startRef.current) startRef.current = timestamp
      const progress = Math.min((timestamp - startRef.current) / duration, 1)
      
      const easedProgress = 1 - Math.pow(1 - progress, 3)
      const currentValue = startValue + (targetValue - startValue) * easedProgress
      
      setDisplayValue(currentValue)
      
      if (progress < 1) {
        requestAnimationFrame(animate)
      }
    }
    
    const raf = requestAnimationFrame(animate)
    return () => {
      cancelAnimationFrame(raf)
      startRef.current = null
    }
  }, [value, loading, isNumberValue])

  const colorMap: Record<string, { iconBg: string; iconText: string; iconFloat: string }> = {
    cyan: {
      iconBg: 'bg-cyan-50 dark:bg-[#0ea5e9]/20 ring-1 ring-cyan-200 dark:ring-[#0ea5e9]/30',
      iconText: 'text-cyan-700 dark:text-cyan-400',
      iconFloat: 'glow-pulse',
    },
    violet: {
      iconBg: 'bg-indigo-50 dark:bg-[#6366f1]/20 ring-1 ring-indigo-200 dark:ring-[#6366f1]/30',
      iconText: 'text-indigo-700 dark:text-indigo-400',
      iconFloat: 'glow-pulse',
    },
    green: {
      iconBg: 'bg-emerald-50 dark:bg-emerald-500/20 ring-1 ring-emerald-200 dark:ring-emerald-500/30',
      iconText: 'text-emerald-700 dark:text-emerald-400',
      iconFloat: 'anim-pulse',
    },
    red: {
      iconBg: 'bg-rose-50 dark:bg-rose-500/20 ring-1 ring-rose-200 dark:ring-rose-500/30',
      iconText: 'text-rose-700 dark:text-rose-400',
      iconFloat: 'anim-pulse',
    },
    amber: {
      iconBg: 'bg-amber-50 dark:bg-amber-500/20 ring-1 ring-amber-200 dark:ring-amber-500/30',
      iconText: 'text-amber-700 dark:text-amber-400',
      iconFloat: 'anim-pulse',
    },
    yellow: {
      iconBg: 'bg-yellow-50 dark:bg-yellow-500/20 ring-1 ring-yellow-200 dark:ring-yellow-500/30',
      iconText: 'text-yellow-700 dark:text-yellow-400',
      iconFloat: 'anim-pulse',
    },
    blue: {
      iconBg: 'bg-blue-50 dark:bg-blue-500/20 ring-1 ring-blue-200 dark:ring-blue-500/30',
      iconText: 'text-blue-700 dark:text-blue-400',
      iconFloat: 'glow-pulse',
    },
  }

  const activeColor = colorMap[glow] || colorMap.cyan

  if (loading) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        className="rounded-2xl bg-white dark:bg-[#0f172a]/70 border border-slate-200 dark:border-slate-800 p-6 relative overflow-hidden"
      >
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-slate-200/20 dark:via-white/5 to-transparent animate-shimmer" />
        <div className="flex items-center gap-4 relative z-10">
          <div className="w-14 h-14 rounded-xl bg-slate-200 dark:bg-white/5 flex-shrink-0" />
          <div className="flex-1 space-y-2">
            <div className="h-4 w-24 bg-slate-200 dark:bg-white/10 rounded" />
            <div className="h-6 w-20 bg-slate-300 dark:bg-white/20 rounded" />
          </div>
        </div>
      </motion.div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      className={cn(
        "rounded-2xl bg-white dark:bg-[#0f172a]/70 border border-slate-200 dark:border-slate-800/80 p-6 relative overflow-hidden shadow-xs text-slate-900 dark:text-white transition-all duration-200"
      )}
    >
      <div className="flex items-center gap-5">
        <div
          className={cn(
            'w-14 h-14 rounded-xl flex items-center justify-center flex-shrink-0',
            activeColor.iconBg,
            activeColor.iconFloat
          )}
        >
          <div className={cn('w-7 h-7', activeColor.iconText)}>{icon}</div>
        </div>

        <div className="flex-1 min-w-0 font-mono">
          <h3 className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide">
            {title}
          </h3>
          
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-extrabold font-sora text-slate-900 dark:text-white">
              {isNumberValue ? Math.floor(displayValue) : value}
              {unit && <span className="text-sm font-mono text-slate-500 dark:text-slate-400 ml-1">{unit}</span>}
            </span>
            
            {trend && (
              <div
                className={cn(
                  'flex items-center gap-1 text-xs px-2 py-0.5 rounded-md font-bold',
                  trend.up ? 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400' : 'bg-rose-500/20 text-rose-600 dark:text-rose-400'
                )}
              >
                <span>{trend.up ? '↑' : '↓'}</span>
                <span>{trend.value}%</span>
                <span className="text-slate-400">• {trend.label}</span>
              </div>
            )}
          </div>
          
          {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 truncate">{subtitle}</p>}
        </div>
      </div>
    </motion.div>
  )
}

MetricCard.displayName = 'MetricCard'