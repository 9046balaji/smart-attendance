import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ReferenceLine,
} from 'recharts'
import { toSafeNumber } from '@/utils/number'
import { SkeletonCard } from '@/components/ui/Skeleton'

export interface SubjectBarData {
  subject_name: string
  percentage: number
  session_type?: 'L' | 'T' | 'P'
}

interface SubjectBarProps {
  data: SubjectBarData[]
  loading?: boolean
}

const SESSION_TYPE_BADGES = {
  L: { label: 'Lecture', color: '#00d4ff' },
  T: { label: 'Tutorial', color: '#7c3aed' },
  P: { label: 'Practical', color: '#10b981' },
}

const getBarColor = (percentage: number): string => {
  if (percentage >= 85) return '#10b981' // green
  if (percentage >= 75) return '#00d4ff' // cyan
  if (percentage >= 65) return '#f59e0b' // orange
  return '#ef4444' // red
}

const truncateText = (text: string, maxLength: number): string => {
  if (!text) return ''
  if (text.length <= maxLength) return text
  return text.slice(0, maxLength) + '...'
}

const CustomTooltip = ({ active, payload }: {
  active?: boolean
  payload?: Array<{ payload: SubjectBarData }>
}) => {
  if (active && payload && payload.length) {
    const data = payload[0].payload
    const typeKey = data.session_type && SESSION_TYPE_BADGES[data.session_type] ? data.session_type : 'L'
    const sessionType = SESSION_TYPE_BADGES[typeKey]
    const color = getBarColor(toSafeNumber(data.percentage))
    
    return (
      <div className="glass p-3 rounded-xl border border-cyan-500/30 backdrop-blur-xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xl min-w-[180px] font-mono text-xs">
        <p className="text-slate-900 dark:text-white font-bold font-sora mb-2">{data.subject_name}</p>
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-slate-500 dark:text-slate-400 text-xs">Attendance</span>
            <span
              className="font-bold"
              style={{ color }}
            >
              {toSafeNumber(data.percentage)}%
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span
              className="px-2 py-0.5 rounded text-[10px] font-bold uppercase"
              style={{
                backgroundColor: `${sessionType.color}20`,
                color: sessionType.color,
              }}
            >
              {sessionType.label}
            </span>
            <span className="text-slate-500 dark:text-slate-400 text-xs">({typeKey})</span>
          </div>
        </div>
      </div>
    )
  }
  return null
}

export const SubjectBar = ({ data, loading }: SubjectBarProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="300px" />
  }

  const safeData = data || []
  const formattedData = safeData.map(item => ({
    ...item,
    session_type: item.session_type || 'L',
    percentage: toSafeNumber(item.percentage),
    displayName: truncateText(item.subject_name || 'Subject', 20),
  }))

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={formattedData}
          layout="vertical"
          margin={{ top: 8, right: 24, bottom: 8, left: 80 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="rgba(148,163,184,0.15)"
            horizontal={true}
            vertical={false}
          />
          <XAxis
            type="number"
            domain={[0, 100]}
            tick={{ fill: '#94a3b8', fontSize: 11, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(value) => `${value}%`}
          />
          <YAxis
            type="category"
            dataKey="displayName"
            tick={{ fill: '#94a3b8', fontSize: 12, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
            width={75}
          />
          <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(148,163,184,0.08)' }} />
          <ReferenceLine
            x={75}
            stroke="#ef4444"
            strokeDasharray="5 5"
            strokeWidth={1.5}
          />
          <Bar
            dataKey="percentage"
            radius={[0, 4, 4, 0]}
            maxBarSize={24}
            animationDuration={1200}
            animationEasing="ease-out"
          >
            {formattedData.map((entry, index) => (
              <Cell key={`cell-${index}`} fill={getBarColor(entry.percentage)} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

SubjectBar.displayName = 'SubjectBar'
