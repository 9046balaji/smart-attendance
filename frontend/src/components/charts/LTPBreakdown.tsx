import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
} from 'recharts'
import { SkeletonCard } from '@/components/ui/Skeleton'

interface LTPBreakdownData {
  subject: string
  L: number
  T: number
  P: number
}

interface LTPBreakdownProps {
  data: LTPBreakdownData[]
  loading?: boolean
}

const COLORS = {
  L: '#00d4ff',
  T: '#7c3aed',
  P: '#10b981',
}

const CustomTooltip = ({ active, payload, label }: {
  active?: boolean
  payload?: Array<{ dataKey: string; value: number; color: string }>
  label?: string
}) => {
  if (active && payload && payload.length) {
    const sessionTypes: Record<string, string> = {
      L: 'Lecture',
      T: 'Tutorial',
      P: 'Practical',
    }

    return (
      <div className="glass p-3 rounded-xl border border-[#00d4ff]/30 backdrop-blur-xl min-w-[160px]">
        <p className="text-[#f1f5f9] font-medium mb-2">{label}</p>
        <div className="space-y-1.5">
          {payload.map((entry, index) => (
            <div key={index} className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: entry.color }}
                />
                <span className="text-[#94a3b8] text-sm">
                  {sessionTypes[entry.dataKey]}
                </span>
              </div>
              <span
                className="font-medium text-sm"
                style={{ color: entry.color }}
              >
                {entry.value}%
              </span>
            </div>
          ))}
        </div>
        <div className="mt-2 pt-2 border-t border-white/10">
          <p className="text-xs text-[#94a3b8]">
            R22: <span className={getComplianceStatus(payload)}>{getComplianceText(payload)}</span>
          </p>
        </div>
      </div>
    )
  }
  return null
}

const getComplianceStatus = (payload: Array<{ value: number }>): string => {
  const values = payload.map(p => p.value)
  const minValue = Math.min(...values)
  if (minValue >= 75) return 'text-[#10b981]'
  if (minValue >= 65) return 'text-[#f59e0b]'
  return 'text-[#ef4444]'
}

const getComplianceText = (payload: Array<{ value: number }>): string => {
  const values = payload.map(p => p.value)
  const minValue = Math.min(...values)
  if (minValue >= 75) return 'Eligible'
  if (minValue >= 65) return 'Conditional'
  return 'Barred'
}

const CustomLegend = () => {
  const items = [
    { key: 'L', label: 'Lecture', color: COLORS.L },
    { key: 'T', label: 'Tutorial', color: COLORS.T },
    { key: 'P', label: 'Practical', color: COLORS.P },
  ]

  return (
    <div className="flex items-center justify-center gap-4 mt-4">
      {items.map((item) => (
        <div key={item.key} className="flex items-center gap-2">
          <div
            className="w-3 h-3 rounded-sm"
            style={{ backgroundColor: item.color }}
          />
          <span className="text-xs text-[#94a3b8]">{item.label}</span>
        </div>
      ))}
    </div>
  )
}

export const LTPBreakdown = ({ data, loading }: LTPBreakdownProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="300px" />
  }

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          margin={{ top: 16, right: 16, bottom: 16, left: 8 }}
          barGap={4}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="rgba(255,255,255,0.05)"
            vertical={false}
          />
          <XAxis
            dataKey="subject"
            tick={{ fill: '#94a3b8', fontSize: 11, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
            interval={0}
            angle={-30}
            textAnchor="end"
            height={60}
          />
          <YAxis
            tick={{ fill: '#94a3b8', fontSize: 12, fontFamily: 'DM Sans' }}
            tickLine={false}
            axisLine={false}
            domain={[0, 100]}
            tickFormatter={(value) => `${value}%`}
          />
          <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
          <ReferenceLine
            y={75}
            stroke="#ef4444"
            strokeDasharray="5 5"
            strokeWidth={1.5}
            label={{
              value: 'Min 75%',
              fill: '#ef4444',
              fontSize: 10,
              position: 'right',
            }}
          />
          <Bar
            dataKey="L"
            name="Lecture"
            fill={COLORS.L}
            radius={[4, 4, 0, 0]}
            maxBarSize={24}
            animationDuration={1200}
            animationEasing="ease-out"
          />
          <Bar
            dataKey="T"
            name="Tutorial"
            fill={COLORS.T}
            radius={[4, 4, 0, 0]}
            maxBarSize={24}
            animationDuration={1200}
            animationEasing="ease-out"
          />
          <Bar
            dataKey="P"
            name="Practical"
            fill={COLORS.P}
            radius={[4, 4, 0, 0]}
            maxBarSize={24}
            animationDuration={1200}
            animationEasing="ease-out"
          />
          <Legend content={<CustomLegend />} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

LTPBreakdown.displayName = 'LTPBreakdown'
