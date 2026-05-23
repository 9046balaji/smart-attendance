import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'
import { SkeletonCard } from '@/components/ui/Skeleton'
import { toSafeNumber } from '@/utils/number'

interface AttendanceDonutProps {
  present: number
  absent: number
  late?: number
  override?: number
  size?: 'sm' | 'md' | 'lg'
  showLegend?: boolean
  loading?: boolean
}

const COLORS = {
  present: '#10b981',
  absent: '#ef4444',
  late: '#f59e0b',
  override: '#00d4ff',
}

const SIZES = {
  sm: { container: 150, innerRadius: 40, outerRadius: 55, fontSize: '1.25rem' },
  md: { container: 200, innerRadius: 60, outerRadius: 80, fontSize: '1.75rem' },
  lg: { container: 280, innerRadius: 85, outerRadius: 110, fontSize: '2.25rem' },
}

/** Recharts Pie uses Decimal internally; NaN/Infinity/non-numeric values throw at runtime. */

const CustomTooltip = ({ active, payload }: {
  active?: boolean
  payload?: Array<{ name: string; value: number; payload: { color: string } }>
}) => {
  if (active && payload && payload.length) {
    const data = payload[0]
    return (
      <div className="glass p-3 rounded-xl border border-[#00d4ff]/30 backdrop-blur-xl">
        <div className="flex items-center gap-2">
          <div
            className="w-3 h-3 rounded-full"
            style={{ backgroundColor: data.payload.color }}
          />
          <span className="text-[#f1f5f9] font-medium capitalize">
            {data.name}: {data.value}
          </span>
        </div>
      </div>
    )
  }
  return null
}

export const AttendanceDonut = ({
  present,
  absent,
  late = 0,
  override = 0,
  size = 'md',
  showLegend = true,
  loading,
}: AttendanceDonutProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="200px" />
  }

  const safePresent = toSafeNumber(present);
  const safeAbsent = toSafeNumber(absent);
  const safeLate = toSafeNumber(late);
  const safeOverride = toSafeNumber(override);

  const data = [
    { name: 'Present', value: safePresent, color: COLORS.present },
    { name: 'Absent', value: safeAbsent, color: COLORS.absent },
    ...(safeLate > 0 ? [{ name: 'Late', value: safeLate, color: COLORS.late }] : []),
    ...(safeOverride > 0 ? [{ name: 'Override', value: safeOverride, color: COLORS.override }] : []),
  ].filter(item => item.value > 0)

  const total = safePresent + safeAbsent + safeLate + safeOverride
  const presentPercentage = total > 0 ? Math.round((safePresent / total) * 100) : 0

  const sizeConfig = SIZES[size]

  return (
    <div className="relative" style={{ height: sizeConfig.container }}>
      {!data.length ? (
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="w-24 h-24 rounded-full border-2 border-dashed border-white/10 flex items-center justify-center">
            <span className="text-[10px] text-slate-500 font-medium">No Data</span>
          </div>
        </div>
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              cx="50%"
              cy="50%"
              innerRadius={sizeConfig.innerRadius}
              outerRadius={sizeConfig.outerRadius}
              paddingAngle={2}
              dataKey="value"
              stroke="none"
              animationBegin={0}
              animationDuration={1200}
              animationEasing="ease-out"
            >
              {data.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip content={<CustomTooltip />} />
          </PieChart>
        </ResponsiveContainer>
      )}
      
      {/* Center Label */}
      <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
        <span
          className="font-bold text-[#f1f5f9]"
          style={{ fontSize: sizeConfig.fontSize, fontFamily: 'Sora, sans-serif' }}
        >
          {presentPercentage}%
        </span>
        <span className="text-xs text-[#94a3b8] mt-1">Present</span>
      </div>

      {/* Legend */}
      {showLegend && (
        <div className="flex flex-wrap items-center justify-center gap-3 mt-4">
          {data.map((item) => (
            <div key={item.name} className="flex items-center gap-1.5">
              <div
                className="w-2.5 h-2.5 rounded-full"
                style={{ backgroundColor: item.color }}
              />
              <span className="text-xs text-[#94a3b8]">
                {item.name} ({item.value})
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

AttendanceDonut.displayName = 'AttendanceDonut'
