import { SkeletonCard } from '@/components/ui/Skeleton'

interface HeatmapData {
  week: number
  day: number
  percentage: number
}

interface WeeklyHeatmapProps {
  data: HeatmapData[]
  loading?: boolean
}

const DAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const WEEK_LABELS = ['W1', 'W2', 'W3', 'W4', 'W5', 'W6']

const getColorByPercentage = (percentage: number): string => {
  if (percentage >= 90) return '#10b981' // green
  if (percentage >= 75) return '#00d4ff' // cyan
  if (percentage >= 65) return '#f59e0b' // orange
  return '#ef4444' // red
}

const getOpacityByPercentage = (percentage: number): number => {
  if (percentage >= 90) return 1
  if (percentage >= 75) return 0.9
  if (percentage >= 65) return 0.8
  return 0.7
}

export const WeeklyHeatmap = ({ data, loading }: WeeklyHeatmapProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="280px" />
  }

  // Create a 6x6 grid (6 weeks x 6 days Mon-Sat)
  const gridData: (HeatmapData | null)[][] = Array(6).fill(null).map(() => Array(6).fill(null))
  
  data.forEach(item => {
    if (item.week >= 1 && item.week <= 6 && item.day >= 1 && item.day <= 6) {
      gridData[item.week - 1][item.day - 1] = item
    }
  })

  return (
    <div className="w-full">
      {/* Heatmap Grid */}
      <div className="flex gap-2 font-mono text-xs">
        {/* Week Labels (Y-axis) */}
        <div className="flex flex-col gap-1 pt-6">
          {WEEK_LABELS.map((label) => (
            <div
              key={label}
              className="h-10 flex items-center justify-end pr-2 text-xs text-slate-500 font-bold"
            >
              {label}
            </div>
          ))}
        </div>

        {/* Grid */}
        <div className="flex-1">
          {/* Day Labels (X-axis) */}
          <div className="flex gap-1 mb-2">
            {DAY_LABELS.map((label) => (
              <div
                key={label}
                className="flex-1 text-center text-xs text-slate-500 font-bold"
              >
                {label}
              </div>
            ))}
          </div>

          {/* Cells */}
          <div className="flex flex-col gap-1">
            {gridData.map((week, weekIndex) => (
              <div key={weekIndex} className="flex gap-1">
                {week.map((cell, dayIndex) => {
                  const hasData = cell !== null
                  const percentage = cell?.percentage ?? 0
                  const color = hasData ? getColorByPercentage(percentage) : 'transparent'
                  const opacity = hasData ? getOpacityByPercentage(percentage) : 1

                  return (
                    <div
                      key={`${weekIndex}-${dayIndex}`}
                      className="flex-1 h-10 rounded-lg relative group cursor-pointer transition-all duration-200 hover:scale-105"
                      style={{
                        backgroundColor: hasData ? color : 'rgba(100,116,139,0.15)',
                        opacity,
                      }}
                    >
                      {/* Tooltip */}
                      {hasData && (
                        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10">
                          <div className="glass px-3 py-2 rounded-xl border border-cyan-500/30 backdrop-blur-xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xl whitespace-nowrap font-mono text-xs">
                            <p className="text-slate-900 dark:text-white font-bold font-sora">
                              Week {cell?.week}, {DAY_LABELS[dayIndex]}
                            </p>
                            <p className="text-slate-500 dark:text-slate-400 text-xs">
                              Attendance: <span style={{ color }} className="font-bold">{percentage}%</span>
                            </p>
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Color Scale Legend */}
      <div className="flex items-center justify-center gap-4 mt-4 pt-4 border-t border-slate-200 dark:border-white/5 font-mono">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded" style={{ backgroundColor: '#10b981' }} />
          <span className="text-xs text-slate-600 dark:text-slate-400">≥90%</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded" style={{ backgroundColor: '#00d4ff' }} />
          <span className="text-xs text-slate-600 dark:text-slate-400">75-89%</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded" style={{ backgroundColor: '#f59e0b' }} />
          <span className="text-xs text-slate-600 dark:text-slate-400">65-74%</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded" style={{ backgroundColor: '#ef4444' }} />
          <span className="text-xs text-slate-600 dark:text-slate-400">&lt;65%</span>
        </div>
      </div>
    </div>
  )
}

WeeklyHeatmap.displayName = 'WeeklyHeatmap'
