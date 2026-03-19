import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { GlassCard } from '../ui/GlassCard'

const data = [
  { name: 'Present', value: 400 },
  { name: 'Absent', value: 30 },
  { name: 'Late', value: 20 },
]

const COLORS = ['#00d4ff', '#f87171', '#fbbf24']

export const AttendanceDonut = () => {
  return (
    <GlassCard className="h-[300px] flex flex-col">
      <h3 className="text-sm font-medium text-gray-400 mb-2">Today's Ratio</h3>
      <div className="flex-1 min-h-0 relative">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} innerRadius={60} outerRadius={80} paddingAngle={5} dataKey="value" stroke="none">
              {data.map((_, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Pie>
            <Tooltip contentStyle={{ backgroundColor: '#0d1530', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }} />
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none pb-4">
          <div className="text-center">
            <div className="text-2xl font-bold text-white">88%</div>
            <div className="text-xs text-gray-400">Total present</div>
          </div>
        </div>
      </div>
    </GlassCard>
  )
}