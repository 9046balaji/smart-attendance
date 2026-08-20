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
    <tr className="border-b border-white/5 hover:bg-white/[0.04] transition-colors group">
      <td className="py-3.5 px-4">
        <div className="flex items-center gap-3">
          <div
            className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-xs shrink-0 ${
              isPresent
                ? 'bg-[#00E896]/10 text-[#00E896] border border-[#00E896]/30'
                : isAbsent
                ? 'bg-[#FF6B6B]/10 text-[#FF6B6B] border border-[#FF6B6B]/30'
                : 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
            }`}
          >
            {data.subject_code ? data.subject_code.slice(0, 5) : 'SUB'}
          </div>

          <div>
            <div className="font-semibold text-sm text-white group-hover:text-[#00D4FF] transition-colors">
              {data.subject_name}
            </div>
            {data.faculty && <div className="text-xs text-slate-400 font-mono">{data.faculty}</div>}
          </div>
        </div>
      </td>

      <td className="py-3.5 px-4 font-mono text-xs text-slate-300 whitespace-nowrap">
        <div className="flex items-center gap-1.5">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>{data.date}</span>
        </div>
      </td>

      <td className="py-3.5 px-4 font-mono text-xs text-slate-300 whitespace-nowrap">
        <div className="flex items-center gap-1.5">
          <Clock className="w-3.5 h-3.5 text-[#6C63FF]" />
          <span>{data.time}</span>
        </div>
      </td>

      <td className="py-3.5 px-4 whitespace-nowrap">
        <div className="flex items-center gap-2">
          <Badge variant={data.status} size="sm" />
          {data.location && (
            <span className="text-[11px] font-mono text-slate-400 flex items-center gap-1">
              <MapPin className="w-3 h-3 text-cyan-400" />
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
            <UserCheck className="w-3 h-3 text-slate-600" /> Manual Sync
          </span>
        )}
      </td>
    </tr>
  );
}
