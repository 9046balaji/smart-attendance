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
            isCompleted ? 'bg-[#00E896]/40' : 'bg-white/10'
          }`}
        />
      )}

      {/* Stepper Status Icon Circle */}
      <div className="relative z-10 shrink-0">
        <div
          className={`w-9 h-9 rounded-full flex items-center justify-center border transition-all duration-300 ${
            isCurrent
              ? 'bg-[#00D4FF]/20 border-[#00D4FF] text-[#00D4FF] shadow-[0_0_15px_rgba(0,212,255,0.6)] animate-pulse'
              : isCompleted
              ? 'bg-[#00E896]/20 border-[#00E896] text-[#00E896]'
              : 'bg-white/5 border-white/10 text-slate-500'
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
            ? 'bg-gradient-to-r from-[#6C63FF]/15 to-[#00D4FF]/10 border-l-4 border-l-[#00D4FF] border-white/20 shadow-[0_0_25px_rgba(0,212,255,0.2)]'
            : isCompleted
            ? 'bg-white/[0.02] border-white/5 opacity-85'
            : 'bg-white/[0.04] border-white/10 hover:border-white/20'
        }`}
      >
        <div className="flex items-center justify-between gap-2 mb-1">
          <span className="font-mono text-xs font-bold text-[#00D4FF] bg-[#00D4FF]/10 px-2 py-0.5 rounded border border-[#00D4FF]/20">
            {item.subject_code}
          </span>
          <span className="text-xs font-mono text-slate-300 flex items-center gap-1">
            <Clock className="w-3 h-3 text-[#6C63FF]" />
            {item.time_start} - {item.time_end}
          </span>
        </div>

        <h4 className="font-sora font-semibold text-sm text-white mb-2 leading-snug">
          {item.subject_name}
        </h4>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400 font-mono">
          <span className="flex items-center gap-1">
            <User className="w-3 h-3 text-slate-500" />
            {item.faculty}
          </span>
          <span className="flex items-center gap-1 text-cyan-300">
            <MapPin className="w-3 h-3 text-[#00D4FF]" />
            {item.room}
          </span>
        </div>
      </div>
    </motion.div>
  );
}
