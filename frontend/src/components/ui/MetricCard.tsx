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
      iconBg: 'bg-cyan/20 ring-1 ring-cyan/30',
      iconText: 'text-cyan',
      iconFloat: 'glow-pulse',
    },
    violet: {
      iconBg: 'bg-violet/20 ring-1 ring-violet/30',
      iconText: 'text-violet',
      iconFloat: 'glow-pulse',
    },
    green: {
      iconBg: 'bg-success/20 ring-1 ring-success/30',
      iconText: 'text-success',
      iconFloat: 'anim-pulse',
    },
    red: {
      iconBg: 'bg-danger/20 ring-1 ring-danger/30',
      iconText: 'text-danger',
      iconFloat: 'anim-pulse',
    },
    amber: {
      iconBg: 'bg-amber-500/20 ring-1 ring-amber-500/30',
      iconText: 'text-amber-500',
      iconFloat: 'anim-pulse',
    },
    yellow: {
      iconBg: 'bg-yellow-500/20 ring-1 ring-yellow-500/30',
      iconText: 'text-yellow-500',
      iconFloat: 'anim-pulse',
    },
    blue: {
      iconBg: 'bg-blue-500/20 ring-1 ring-blue-500/30',
      iconText: 'text-blue-500',
      iconFloat: 'glow-pulse',
    },
  }

  const activeColor = colorMap[glow] || colorMap.cyan

  if (loading) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass p-6 relative overflow-hidden"
      >
        <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/5 to-transparent animate-shimmer" />
        <div className="flex items-center gap-4 relative z-10">
          <div className="w-14 h-14 rounded-xl bg-white/5 flex-shrink-0" />
          <div className="flex-1 space-y-2">
            <div className="h-4 w-24 bg-white/10 rounded" />
            <div className="h-6 w-20 bg-white/20 rounded" />
          </div>
        </div>
      </motion.div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: 'easeOut' }}
      className={cn("glass p-6 relative overflow-hidden group")}
    >
      <div className="flex items-center gap-5">
        <div
          className={cn(
            'w-14 h-14 rounded-xl flex items-center justify-center flex-shrink-0 glow-pulse',
            activeColor.iconBg,
            activeColor.iconFloat
          )}
        >
          <div className={cn('w-7 h-7', activeColor.iconText)}>{icon}</div>
        </div>

        <div className="flex-1 min-w-0">
          <h3 className="text-xs font-medium text-muted uppercase tracking-wide">
            {title}
          </h3>
          
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-bold font-sora text-primary">
              {isNumberValue ? Math.floor(displayValue) : value}
              {unit && <span className="text-base text-muted">{unit}</span>}
            </span>
            
            {trend && (
              <div
                className={cn(
                  'flex items-center gap-1 text-xs px-2 py-1 rounded-md',
                  trend.up ? 'bg-success/20 text-success' : 'bg-danger/20 text-danger'
                )}
              >
                <span>{trend.up ? '↑' : '↓'}</span>
                <span>{trend.value}%</span>
                <span className="text-muted">• {trend.label}</span>
              </div>
            )}
          </div>
          
          {subtitle && <p className="text-sm text-muted mt-1">{subtitle}</p>}
        </div>
      </div>
    </motion.div>
  )
}

MetricCard.displayName = 'MetricCard'