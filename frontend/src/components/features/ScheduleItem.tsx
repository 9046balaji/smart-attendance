import { ScheduleItem as ScheduleItemType } from '@/hooks/useSchedule';
import { Clock, MapPin, User, CheckCircle2, PlayCircle, Radio } from 'lucide-react';
import { motion } from 'framer-motion';

interface ScheduleItemProps {
  item: ScheduleItemType;
  index: number;
  isLast?: boolean;
}

export default function ScheduleItem({ item, index, isLast = false }: ScheduleItemProps) {
  const isCurrent = item.is_current || item.status === 'in_progress';
  const isCompleted = item.status === 'completed';

  return (
    <motion.div
      initial={{ opacity: 0, x: 20 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: index * 0.1 }}
      className="relative flex gap-4 group"
    >
      {/* Vertical Stepper Connector Line */}
      {!isLast && (
        <div
          className={`absolute left-[17px] top-8 bottom-0 w-0.5 ${
            isCompleted ? 'bg-emerald-500/40' : 'bg-slate-200 dark:bg-white/10'
          }`}
        />
      )}

      {/* Stepper Status Icon Circle */}
      <div className="relative z-10 shrink-0">
        <div
          className={`w-9 h-9 rounded-full flex items-center justify-center border transition-all duration-300 ${
            isCurrent
              ? 'bg-cyan-500/20 border-cyan-400 text-cyan-600 dark:text-cyan-400 shadow-[0_0_15px_rgba(6,182,212,0.4)] animate-pulse'
              : isCompleted
              ? 'bg-emerald-500/20 border-emerald-500 text-emerald-600 dark:text-emerald-400'
              : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-400 dark:text-slate-500'
          }`}
        >
          {isCurrent ? (
            <Radio className="w-4 h-4 animate-spin" />
          ) : isCompleted ? (
            <CheckCircle2 className="w-4 h-4" />
          ) : (
            <PlayCircle className="w-4 h-4" />
          )}
        </div>
      </div>

      {/* Schedule Content Card */}
      <div
        className={`flex-1 p-4 rounded-xl border backdrop-blur-md transition-all duration-300 ${
          isCurrent
            ? 'bg-gradient-to-r from-indigo-500/15 to-cyan-500/10 border-l-4 border-l-cyan-400 border-slate-200 dark:border-white/20 shadow-md'
            : isCompleted
            ? 'bg-slate-50/70 dark:bg-white/[0.02] border-slate-200 dark:border-white/5 opacity-85'
            : 'bg-white dark:bg-white/[0.04] border-slate-200 dark:border-white/10 hover:border-slate-300 dark:hover:border-white/20'
        }`}
      >
        <div className="flex items-center justify-between gap-2 mb-1">
          <span className="font-mono text-xs font-bold text-cyan-700 dark:text-cyan-400 bg-cyan-100 dark:bg-cyan-500/10 px-2 py-0.5 rounded border border-cyan-300 dark:border-cyan-500/20">
            {item.subject_code}
          </span>
          <span className="text-xs font-mono text-slate-600 dark:text-slate-300 flex items-center gap-1">
            <Clock className="w-3 h-3 text-indigo-500 dark:text-indigo-400" />
            {item.time_start} - {item.time_end}
          </span>
        </div>

        <h4 className="font-sora font-semibold text-sm text-slate-900 dark:text-white mb-2 leading-snug">
          {item.subject_name}
        </h4>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400 font-mono">
          <span className="flex items-center gap-1">
            <User className="w-3 h-3 text-slate-400" />
            {item.faculty}
          </span>
          <span className="flex items-center gap-1 text-cyan-600 dark:text-cyan-300 font-semibold">
            <MapPin className="w-3 h-3 text-cyan-500 dark:text-cyan-400" />
            {item.room}
          </span>
        </div>
      </div>
    </motion.div>
  );
}
