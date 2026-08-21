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
import Badge from '@/components/ui/Badge'
import { SkeletonCard } from '@/components/ui/Skeleton'
import { toSafeNumber } from '@/utils/number'

export type LTPComplianceStatus = 'eligible' | 'conditional' | 'barred'

export interface LTPSessionBreakdown {
  attended: number
  total: number
  percentage: number
  pendingApiField?: boolean
}

export interface LTPSubjectBreakdown {
  subject: string
  lecture: LTPSessionBreakdown
  tutorial: LTPSessionBreakdown
  practical: LTPSessionBreakdown
  pendingApiField?: boolean
}

interface LTPBreakdownProps {
  subjects: LTPSubjectBreakdown[]
  loading?: boolean
  emptyMessage?: string
  compact?: boolean
}

const getStatusByPercentage = (percentage: number): LTPComplianceStatus => {
  if (percentage >= 75) return 'eligible'
  if (percentage >= 65) return 'conditional'
  return 'barred'
}

const SessionRow = ({
  label,
  data,
  compact,
}: {
  label: 'L' | 'T' | 'P'
  data: LTPSessionBreakdown
  compact: boolean
}) => {
  const status = getStatusByPercentage(data.percentage)

  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-[#0a0f1e]/60 px-3 py-2 font-mono text-xs">
      <div className="flex items-center gap-2 min-w-0">
        <span className="text-xs font-bold text-[#0ea5e9] w-5">{label}</span>
        <span className="text-xs text-slate-700 dark:text-slate-300 truncate">
          {toSafeNumber(data.attended)}/{toSafeNumber(data.total)} classes ({toSafeNumber(data.percentage).toFixed(1)}%)
          {data.pendingApiField ? ' (pending API field)' : ''}
        </span>
      </div>
      <Badge variant={status} size={compact ? 'sm' : 'md'} />
    </div>
  )
}

export const LTPBreakdown = ({
  subjects,
  loading = false,
  emptyMessage = 'No L/T/P breakdown available.',
  compact = false,
}: LTPBreakdownProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="220px" />
  }

  if (!subjects.length) {
    return (
      <div className="glass rounded-2xl border border-slate-200 dark:border-white/10 p-4 text-xs font-mono text-slate-500 dark:text-slate-400">
        {emptyMessage}
      </div>
    )
  }

  return (
    <div className="space-y-3 font-mono text-xs">
      {subjects.map((subject) => (
        <div key={subject.subject} className="glass rounded-2xl border border-slate-200 dark:border-white/10 p-4">
          <div className="flex items-center justify-between gap-3 mb-3">
            <h4 className="text-xs font-bold font-sora text-slate-900 dark:text-white truncate">{subject.subject}</h4>
            {subject.pendingApiField ? (
              <span className="text-[10px] px-2 py-0.5 rounded border border-amber-500/30 bg-amber-500/10 text-amber-500 font-bold">
                pending API field
              </span>
            ) : null}
          </div>
          <div className="space-y-2">
            <SessionRow label="L" data={subject.lecture} compact={compact} />
            <SessionRow label="T" data={subject.tutorial} compact={compact} />
            <SessionRow label="P" data={subject.practical} compact={compact} />
          </div>
        </div>
      ))}
    </div>
  )
}

LTPBreakdown.displayName = 'LTPBreakdown'

export interface LTPBreakdownChartData {
  subject: string
  L: number
  T: number
  P: number
}

interface LTPBreakdownChartProps {
  data: LTPBreakdownChartData[]
  loading?: boolean
}

const COLORS = {
  L: '#00d4ff',
  T: '#7c3aed',
  P: '#10b981',
}

const ChartTooltip = ({ active, payload, label }: {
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
      <div className="glass p-3 rounded-xl border border-cyan-500/30 backdrop-blur-xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xl min-w-[160px] font-mono text-xs">
        <p className="text-slate-900 dark:text-white font-bold font-sora mb-2">{label}</p>
        <div className="space-y-1.5">
          {payload.map((entry, index) => (
            <div key={index} className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.color }} />
                <span className="text-slate-500 dark:text-slate-400 text-xs">{sessionTypes[entry.dataKey]}</span>
              </div>
              <span className="font-bold text-xs" style={{ color: entry.color }}>
                {entry.value}%
              </span>
            </div>
          ))}
        </div>
      </div>
    )
  }

  return null
}

const ChartLegend = () => {
  const items = [
    { key: 'L', label: 'Lecture', color: COLORS.L },
    { key: 'T', label: 'Tutorial', color: COLORS.T },
    { key: 'P', label: 'Practical', color: COLORS.P },
  ]

  return (
    <div className="flex items-center justify-center gap-4 mt-4">
      {items.map((item) => (
        <div key={item.key} className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-sm" style={{ backgroundColor: item.color }} />
          <span className="text-xs text-[#94a3b8]">{item.label}</span>
        </div>
      ))}
    </div>
  )
}

export const LTPBreakdownChart = ({ data, loading }: LTPBreakdownChartProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="300px" />
  }

  const safeData = (data || []).map(item => ({
    ...item,
    L: toSafeNumber(item.L),
    T: toSafeNumber(item.T),
    P: toSafeNumber(item.P),
  }))

  return (
    <div className="h-[300px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={safeData} margin={{ top: 16, right: 16, bottom: 16, left: 8 }} barGap={4}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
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
          <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
          <ReferenceLine
            y={75}
            stroke="#ef4444"
            strokeDasharray="5 5"
            strokeWidth={1.5}
            label={{ value: 'Min 75%', fill: '#ef4444', fontSize: 10, position: 'right' }}
          />
          <Bar dataKey="L" name="Lecture" fill={COLORS.L} radius={[4, 4, 0, 0]} maxBarSize={24} animationDuration={1200} animationEasing="ease-out" />
          <Bar dataKey="T" name="Tutorial" fill={COLORS.T} radius={[4, 4, 0, 0]} maxBarSize={24} animationDuration={1200} animationEasing="ease-out" />
          <Bar dataKey="P" name="Practical" fill={COLORS.P} radius={[4, 4, 0, 0]} maxBarSize={24} animationDuration={1200} animationEasing="ease-out" />
          <Legend content={<ChartLegend />} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

LTPBreakdownChart.displayName = 'LTPBreakdownChart'
