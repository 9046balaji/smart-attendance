import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
} from 'recharts'
import { format, parseISO } from 'date-fns'
import { SkeletonCard } from '@/components/ui/Skeleton'

interface AttendanceTrendData {
  date: string
  today?: number
  week?: number
  month?: number
}

interface AttendanceTrendProps {
  data: AttendanceTrendData[]
  loading?: boolean
}

const COLORS = {
  today: '#00d4ff',
  week: '#7c3aed',
  month: '#10b981',
}

const CustomTooltip = ({ active, payload, label }: {
  active?: boolean
  payload?: Array<{ color: string; name: string; value: number }>
  label?: string
}) => {
  if (active && payload && payload.length) {
    return (
      <div className="glass p-3 rounded-xl border border-[#00d4ff]/30 backdrop-blur-xl">
        <p className="text-[#f1f5f9] font-medium mb-2">
          {label && format(parseISO(label), 'MMM d, yyyy')}
        </p>
        {payload.map((entry, index) => (
          <div key={index} className="flex items-center gap-2 text-sm">
            <div
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: entry.color }}
            />
            <span className="text-[#94a3b8] capitalize">{entry.name}:</span>
            <span className="text-[#f1f5f9] font-medium">{entry.value}%</span>
          </div>
        ))}
      </div>
    )
  }
  return null
}

const CustomLegend = ({ payload }: { payload?: Array<{ color: string; value: string }> }) => {
  return (
    <div className="flex items-center justify-center gap-4 mt-4">
      {payload?.map((entry, index) => (
        <div key={index} className="flex items-center gap-2">
          <div
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: entry.color }}
          />
          <span className="text-xs text-[#94a3b8] capitalize">{entry.value}</span>
        </div>
      ))}
    </div>
  )
}

export const AttendanceTrend = ({ data, loading }: AttendanceTrendProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="300px" />
  }

  const formattedData = data.map(item => ({
    ...item,
    date: format(parseISO(item.date), 'MMM d'),
  }))

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={formattedData} margin={{ top: 16, right: 16, bottom: 16, left: 8 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="rgba(255,255,255,0.05)"
            vertical={false}
          />
          <XAxis
            dataKey="date"
            tick={{ fill: '#94a3b8', fontSize: 12, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            tick={{ fill: '#94a3b8', fontSize: 12, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
            domain={[0, 100]}
            tickFormatter={(value) => `${value}%`}
          />
          <Tooltip content={<CustomTooltip />} />
          <ReferenceLine
            y={75}
            stroke="#ef4444"
            strokeDasharray="5 5"
            strokeWidth={1.5}
            label={{
              value: 'Min 75%',
              fill: '#ef4444',
              fontSize: 11,
              position: 'right',
            }}
          />
          <Line
            type="monotone"
            dataKey="today"
            name="today"
            stroke={COLORS.today}
            strokeWidth={2.5}
            dot={{ r: 4, fill: COLORS.today, strokeWidth: 2, stroke: '#0a0f1e' }}
            activeDot={{ r: 6, strokeWidth: 0 }}
            animationDuration={1500}
            animationEasing="ease-out"
          />
          <Line
            type="monotone"
            dataKey="week"
            name="week"
            stroke={COLORS.week}
            strokeWidth={2.5}
            dot={{ r: 4, fill: COLORS.week, strokeWidth: 2, stroke: '#0a0f1e' }}
            activeDot={{ r: 6, strokeWidth: 0 }}
            animationDuration={1500}
            animationEasing="ease-out"
          />
          <Line
            type="monotone"
            dataKey="month"
            name="month"
            stroke={COLORS.month}
            strokeWidth={2.5}
            dot={{ r: 4, fill: COLORS.month, strokeWidth: 2, stroke: '#0a0f1e' }}
            activeDot={{ r: 6, strokeWidth: 0 }}
            animationDuration={1500}
            animationEasing="ease-out"
          />
          <Legend content={<CustomLegend />} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

AttendanceTrend.displayName = 'AttendanceTrend'
