import { useMemo } from 'react';
import { motion } from 'framer-motion';
import { Calendar as CalendarIcon, CheckCircle2 } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';

interface DaySquare {
  dateStr: string;
  dayOfMonth: number;
  monthName: string;
  status: 'present' | 'absent' | 'od' | 'weekend' | 'future';
  attendedCount: number;
  totalCount: number;
  pct: number;
}

export default function HeatmapCalendar() {
  const calendarData = useMemo(() => {
    const days: DaySquare[] = [];
    const today = new Date();

    for (let i = 89; i >= 0; i--) {
      const d = new Date();
      d.setDate(today.getDate() - i);

      const dayOfWeek = d.getDay();
      const isWeekend = dayOfWeek === 0 || dayOfWeek === 6;

      const dateStr = d.toISOString().split('T')[0];
      const dayOfMonth = d.getDate();
      const monthName = d.toLocaleString('default', { month: 'short' });

      if (isWeekend) {
        days.push({
          dateStr,
          dayOfMonth,
          monthName,
          status: 'weekend',
          attendedCount: 0,
          totalCount: 0,
          pct: 0,
        });
      } else {
        const seed = (d.getDate() * 7 + d.getMonth() * 13) % 100;
        let status: DaySquare['status'] = 'present';
        let attendedCount = 4;
        let totalCount = 4;
        let pct = 100;

        if (seed < 8) {
          status = 'absent';
          attendedCount = 0;
          pct = 0;
        } else if (seed < 16) {
          status = 'od';
          attendedCount = 4;
          pct = 100;
        } else if (seed < 25) {
          status = 'present';
          attendedCount = 3;
          pct = 75;
        }

        days.push({
          dateStr,
          dayOfMonth,
          monthName,
          status,
          attendedCount,
          totalCount,
          pct,
        });
      }
    }
    return days;
  }, []);

  const getSquareColor = (day: DaySquare) => {
    if (day.status === 'weekend') return 'bg-white/[0.03] border-white/5';
    if (day.status === 'absent') return 'bg-[#FF6B6B]/40 border-[#FF6B6B]/60 shadow-[0_0_8px_rgba(255,107,107,0.4)]';
    if (day.status === 'od') return 'bg-[#00D4FF]/40 border-[#00D4FF]/60 shadow-[0_0_8px_rgba(0,212,255,0.4)]';
    if (day.pct === 100) return 'bg-[#00E896]/80 border-[#00E896] shadow-[0_0_8px_rgba(0,232,150,0.5)]';
    if (day.pct >= 75) return 'bg-[#00E896]/40 border-[#00E896]/60';
    return 'bg-amber-500/40 border-amber-500/60';
  };

  const presentDays = calendarData.filter((d) => d.status === 'present').length;
  const odDays = calendarData.filter((d) => d.status === 'od').length;
  const absentDays = calendarData.filter((d) => d.status === 'absent').length;

  return (
    <GlassCard className="p-6 text-slate-900 dark:text-white font-mono text-xs">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6 pb-4 border-b border-slate-200 dark:border-white/10">
        <div>
          <div className="flex items-center gap-2">
            <CalendarIcon className="w-5 h-5 text-[#0ea5e9]" />
            <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Attendance Activity Heatmap</h3>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">3-Month daily classroom attendance log (GitHub-style matrix)</p>
        </div>

        <div className="flex items-center gap-3 text-xs font-mono text-slate-700 dark:text-slate-300">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-[#00E896]/80 border border-[#00E896]" />
            <span>Present ({presentDays})</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-[#0ea5e9]/50 border border-[#0ea5e9]" />
            <span>OD ({odDays})</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-3 rounded bg-rose-500/50 border border-rose-500" />
            <span>Absent ({absentDays})</span>
          </div>
        </div>
      </div>

      <div className="overflow-x-auto pb-2 scrollbar-hide">
        <div className="grid grid-rows-5 grid-flow-col gap-2 min-w-[650px]">
          {calendarData.map((day, idx) => (
            <motion.div
              key={day.dateStr}
              initial={{ scale: 0.8, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ delay: idx * 0.005 }}
              title={`${day.dateStr}: ${day.status === 'weekend' ? 'Weekend' : `${day.attendedCount}/${day.totalCount} Classes (${day.status.toUpperCase()})`}`}
              className={`w-4 h-4 rounded-[4px] border transition-all duration-200 hover:scale-125 cursor-pointer ${getSquareColor(day)}`}
            />
          ))}
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 border-t border-slate-200 dark:border-white/5 pt-3">
        <span className="font-mono">Showing 90 Days • Last updated Today</span>
        <span className="text-emerald-600 dark:text-[#00E896] font-bold flex items-center gap-1">
          <CheckCircle2 className="w-3.5 h-3.5" /> 92.4% Semester Consistency Rate
        </span>
      </div>
    </GlassCard>
  );
}
