import Badge from '@/components/ui/Badge';
import { Calendar, Clock, MapPin, UserCheck } from 'lucide-react';

export interface AttendanceRowData {
  id: string;
  subject_name: string;
  subject_code?: string;
  date: string;
  time: string;
  status: 'present' | 'absent' | 'late' | 'od_present' | string;
  face_verified: boolean;
  location?: string;
  faculty?: string;
}

interface AttendanceRowProps {
  data: AttendanceRowData;
  index?: number;
}

export default function AttendanceRow({ data }: AttendanceRowProps) {
  const isPresent = data.status === 'present' || data.status === 'od_present';
  const isAbsent = data.status === 'absent';

  return (
    <tr className="border-b border-slate-200 dark:border-white/5 hover:bg-slate-50 dark:hover:bg-white/[0.04] transition-colors group">
      <td className="py-3.5 px-4">
        <div className="flex items-center gap-3">
          <div
            className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-xs shrink-0 ${
              isPresent
                ? 'bg-emerald-100 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30'
                : isAbsent
                ? 'bg-rose-100 dark:bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-500/30'
                : 'bg-amber-100 dark:bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-500/30'
            }`}
          >
            {data.subject_code ? data.subject_code.slice(0, 5) : 'SUB'}
          </div>

          <div>
            <div className="font-semibold text-sm text-slate-900 dark:text-white group-hover:text-cyan-600 dark:group-hover:text-cyan-400 transition-colors">
              {data.subject_name}
            </div>
            {data.faculty && <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">{data.faculty}</div>}
          </div>
        </div>
      </td>

      <td className="py-3.5 px-4 font-mono text-xs text-slate-700 dark:text-slate-300 whitespace-nowrap">
        <div className="flex items-center gap-1.5">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>{data.date}</span>
        </div>
      </td>

      <td className="py-3.5 px-4 font-mono text-xs text-slate-700 dark:text-slate-300 whitespace-nowrap">
        <div className="flex items-center gap-1.5">
          <Clock className="w-3.5 h-3.5 text-indigo-500 dark:text-indigo-400" />
          <span>{data.time}</span>
        </div>
      </td>

      <td className="py-3.5 px-4 whitespace-nowrap">
        <div className="flex items-center gap-2">
          <Badge variant={data.status} size="sm" />
          {data.location && (
            <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400 flex items-center gap-1">
              <MapPin className="w-3 h-3 text-cyan-500 dark:text-cyan-400" />
              {data.location}
            </span>
          )}
        </div>
      </td>

      <td className="py-3.5 px-4 whitespace-nowrap">
        {data.face_verified ? (
          <Badge variant="face_verified" size="sm" />
        ) : (
          <span className="text-xs text-slate-500 font-mono flex items-center gap-1">
            <UserCheck className="w-3 h-3 text-slate-400" /> Manual Sync
          </span>
        )}
      </td>
    </tr>
  );
}
