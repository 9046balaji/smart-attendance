import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import { GlassCard } from '../ui/GlassCard'

const dummyData = [
  { name: 'Mon', rate: 85 },
  { name: 'Tue', rate: 88 },
  { name: 'Wed', rate: 92 },
  { name: 'Thu', rate: 87 },
  { name: 'Fri', rate: 90 },
]

export const AttendanceTrend = () => {
  return (
    <GlassCard className="h-[300px] flex flex-col">
      <h3 className="text-sm font-medium text-gray-400 mb-4">Weekly Attendance Trend</h3>
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={dummyData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#fff" strokeOpacity={0.05} />
            <XAxis dataKey="name" stroke="#9ca3af" fontSize={12} tickLine={false} axisLine={false} />
            <YAxis stroke="#9ca3af" fontSize={12} tickLine={false} axisLine={false} domain={[0, 100]} tickFormatter={(v)=>`${v}%`} />
            <Tooltip 
              contentStyle={{ backgroundColor: '#0d1530', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }}
              itemStyle={{ color: '#00d4ff' }}
            />
            <Line type="monotone" dataKey="rate" stroke="#00d4ff" strokeWidth={3} dot={{ r: 4, fill: '#00d4ff', strokeWidth: 2, stroke: '#0d1530' }} activeDot={{ r: 6 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </GlassCard>
  )
}