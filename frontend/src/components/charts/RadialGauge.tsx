import {
  RadialBarChart,
  RadialBar,
  ResponsiveContainer,
  PolarAngleAxis,
} from 'recharts'

import { toSafeNumber } from '@/utils/number'

interface RadialGaugeProps {
  value: number
  label: string
  size?: number
}

const getColorByValue = (value: number): string => {
  if (value >= 75) return '#10b981' // green - eligible
  if (value >= 65) return '#f59e0b' // orange - conditional
  return '#ef4444' // red - barred
}

const getStatusText = (value: number): string => {
  if (value >= 75) return 'Eligible'
  if (value >= 65) return 'Conditional'
  return 'Barred'
}

const getStatusColor = (value: number): string => {
  if (value >= 75) return 'text-[#10b981]'
  if (value >= 65) return 'text-[#f59e0b]'
  return 'text-[#ef4444]'
}

export const RadialGauge = ({ value: rawValue, label, size = 200 }: RadialGaugeProps): JSX.Element => {
  const value = Math.max(0, Math.min(100, toSafeNumber(rawValue)))
  const color = getColorByValue(value)
  const statusText = getStatusText(value)
  const statusColorClass = getStatusColor(value)
  
  const data = [
    {
      name: 'Attendance',
      value: value === 0 ? 0.001 : value,
      fill: color,
    },
  ]

  // Calculate inner and outer radius based on size
  const outerRadius = size * 0.4
  const innerRadius = size * 0.25
  const fontSize = size * 0.15
  const labelFontSize = size * 0.06

  return (
    <div
      className="relative flex items-center justify-center"
      style={{ width: size, height: size }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart
          cx="50%"
          cy="50%"
          innerRadius={innerRadius}
          outerRadius={outerRadius}
          barSize={size * 0.08}
          data={data}
          startAngle={90}
          endAngle={-270}
        >
          <PolarAngleAxis
            type="number"
            domain={[0, 100]}
            tick={false}
          />
          <RadialBar
            background={{ fill: 'rgba(255,255,255,0.05)' }}
            dataKey="value"
            cornerRadius={size * 0.02}
            animationDuration={1500}
            animationEasing="ease-out"
          />
        </RadialBarChart>
      </ResponsiveContainer>

      {/* Center Content */}
      <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
        <span
          className="font-bold text-[#f1f5f9]"
          style={{
            fontSize: `${fontSize}px`,
            fontFamily: 'Sora, sans-serif',
            lineHeight: 1,
          }}
        >
          {value}%
        </span>
        <span
          className="text-[#94a3b8] mt-1"
          style={{
            fontSize: `${labelFontSize}px`,
            fontFamily: 'DM Sans, sans-serif',
          }}
        >
          {label}
        </span>
        <span
          className={`mt-1 font-medium ${statusColorClass}`}
          style={{
            fontSize: `${labelFontSize * 0.9}px`,
            fontFamily: 'DM Sans, sans-serif',
          }}
        >
          {statusText}
        </span>
      </div>

      {/* R22 Legend */}
      <div
        className="absolute -bottom-2 left-1/2 -translate-x-1/2 flex items-center gap-3"
        style={{ whiteSpace: 'nowrap' }}
      >
        <div className="flex items-center gap-1">
          <div className="w-1.5 h-1.5 rounded-full bg-[#10b981]" />
          <span className="text-[10px] text-[#94a3b8]">≥75%</span>
        </div>
        <div className="flex items-center gap-1">
          <div className="w-1.5 h-1.5 rounded-full bg-[#f59e0b]" />
          <span className="text-[10px] text-[#94a3b8]">65-74%</span>
        </div>
        <div className="flex items-center gap-1">
          <div className="w-1.5 h-1.5 rounded-full bg-[#ef4444]" />
          <span className="text-[10px] text-[#94a3b8]">&lt;65%</span>
        </div>
      </div>
    </div>
  )
}

RadialGauge.displayName = 'RadialGauge'
