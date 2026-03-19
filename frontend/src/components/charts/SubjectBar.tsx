import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts'
import { GlassCard } from '../ui/GlassCard'

const data = [
  { name: 'OS', val: 92 },
  { name: 'DBMS', val: 85 },
  { name: 'CN', val: 74 },
  { name: 'AI', val: 88 },
  { name: 'ML', val: 95 },
]

export const SubjectBar = () => {
  return (
    <GlassCard className="h-[300px] flex flex-col">
      <h3 className="text-sm font-medium text-gray-400 mb-4">Attendance by Subject</h3>
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#fff" strokeOpacity={0.05} vertical={false} />
            <XAxis dataKey="name" stroke="#9ca3af" fontSize={12} tickLine={false} axisLine={false} />
            <YAxis stroke="#9ca3af" fontSize={12} tickLine={false} axisLine={false} />
            <Tooltip cursor={{fill: 'rgba(255,255,255,0.05)'}} contentStyle={{ backgroundColor: '#0d1530', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }} />
            <Bar dataKey="val" radius={[4, 4, 0, 0]}>
              {data.map((entry, index) => (
                <Cell key={`cell-${index}`} fill={entry.val < 75 ? '#f87171' : entry.val < 85 ? '#fbbf24' : '#00d4ff'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </GlassCard>
  )
}