import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { SkeletonCard } from '@/components/ui/Skeleton';
import { toSafeNumber } from '@/utils/number';

interface AttendanceDonutProps {
  present: number;
  absent: number;
  late?: number;
  override?: number;
  size?: 'sm' | 'md' | 'lg';
  showLegend?: boolean;
  loading?: boolean;
}

const COLORS = {
  present: '#10b981',
  absent: '#ef4444',
  late: '#f59e0b',
  override: '#06b6d4',
};

const SIZES = {
  sm: { container: 160, innerRadius: 42, outerRadius: 58, fontSize: '1.25rem' },
  md: { container: 210, innerRadius: 62, outerRadius: 82, fontSize: '1.75rem' },
  lg: { container: 290, innerRadius: 88, outerRadius: 112, fontSize: '2.25rem' },
};

const CustomTooltip = ({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ name: string; value: number; payload: { color: string } }>;
}) => {
  if (active && payload && payload.length) {
    const data = payload[0];
    return (
      <div className="glass p-3 rounded-xl border border-cyan-500/30 backdrop-blur-xl bg-white dark:bg-slate-900 text-slate-900 dark:text-white text-xs shadow-xl font-mono">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full" style={{ backgroundColor: data.payload.color }} />
          <span className="font-bold capitalize font-sora">
            {data.name}: {data.value}
          </span>
        </div>
      </div>
    );
  }
  return null;
};

export const AttendanceDonut = ({
  present,
  absent,
  late = 0,
  override = 0,
  size = 'md',
  showLegend = true,
  loading,
}: AttendanceDonutProps): JSX.Element => {
  if (loading) {
    return <SkeletonCard height="210px" />;
  }

  const safePresent = toSafeNumber(present);
  const safeAbsent = toSafeNumber(absent);
  const safeLate = toSafeNumber(late);
  const safeOverride = toSafeNumber(override);

  const data = [
    { name: 'Present', value: safePresent, color: COLORS.present },
    { name: 'Absent', value: safeAbsent, color: COLORS.absent },
    ...(safeLate > 0 ? [{ name: 'Late', value: safeLate, color: COLORS.late }] : []),
    ...(safeOverride > 0 ? [{ name: 'Override', value: safeOverride, color: COLORS.override }] : []),
  ].filter((item) => item.value > 0);

  const total = safePresent + safeAbsent + safeLate + safeOverride;
  const presentPercentage = total > 0 ? Math.round((safePresent / total) * 100) : 0;
  const sizeConfig = SIZES[size];

  return (
    <div className="relative flex flex-col items-center justify-center font-mono text-xs" style={{ minHeight: sizeConfig.container }}>
      {!data.length ? (
        <div className="flex flex-col items-center justify-center my-4">
          <div className="w-28 h-28 rounded-full border-2 border-dashed border-cyan-500/30 flex flex-col items-center justify-center bg-cyan-500/5 shadow-inner">
            <span className="text-xl font-bold font-sora text-slate-900 dark:text-white">0%</span>
            <span className="text-[10px] text-slate-500 font-medium font-sora mt-0.5">No Sessions</span>
          </div>
          <p className="text-xs text-slate-500 mt-3 font-medium">Session records will appear once marked.</p>
        </div>
      ) : (
        <div className="relative w-full" style={{ height: sizeConfig.container }}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data}
                cx="50%"
                cy="50%"
                innerRadius={sizeConfig.innerRadius}
                outerRadius={sizeConfig.outerRadius}
                paddingAngle={3}
                dataKey="value"
                stroke="none"
                animationBegin={0}
                animationDuration={1200}
                animationEasing="ease-out"
              >
                {data.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip content={<CustomTooltip />} />
            </PieChart>
          </ResponsiveContainer>

          <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
            <span className="font-bold text-slate-900 dark:text-white font-sora" style={{ fontSize: sizeConfig.fontSize }}>
              {presentPercentage}%
            </span>
            <span className="text-xs text-[#0ea5e9] font-bold font-sora mt-0.5">Present Ratio</span>
          </div>
        </div>
      )}

      {showLegend && data.length > 0 && (
        <div className="flex flex-wrap items-center justify-center gap-3 mt-3 font-mono">
          {data.map((item) => (
            <div key={item.name} className="flex items-center gap-1.5 bg-slate-100 dark:bg-white/5 px-2.5 py-1 rounded-full border border-slate-200 dark:border-white/10 text-xs">
              <div className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: item.color }} />
              <span className="text-slate-600 dark:text-slate-300 font-medium">
                {item.name}: <span className="font-bold text-slate-900 dark:text-white">{item.value}</span>
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

AttendanceDonut.displayName = 'AttendanceDonut';
