import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import { Gauge, Calculator, AlertTriangle, TrendingUp, MessageSquare } from 'lucide-react';
import toast from 'react-hot-toast';

// Radar Chart Component
import {
  Radar as ReRadar,
  RadarChart as ReRadarChart,
  PolarGrid as RePolarGrid,
  PolarAngleAxis as RePolarAngleAxis,
  PolarRadiusAxis as RePolarRadiusAxis,
  ResponsiveContainer as ReResponsiveContainer,
} from 'recharts';

import { toSafeNumber } from '@/utils/number';

const RADAR_DATA = [
  { subject: 'Deep Learning', score: toSafeNumber(88), fullMark: 100 },
  { subject: 'Computer Vision', score: toSafeNumber(92), fullMark: 100 },
  { subject: 'Vector DBs', score: toSafeNumber(85), fullMark: 100 },
  { subject: 'Microservices', score: toSafeNumber(78), fullMark: 100 },
  { subject: 'NLP & LLMs', score: toSafeNumber(61), fullMark: 100 },
];

export default function ProgressAnalyticsModule() {
  const [futureClasses, setFutureClasses] = useState(10);
  const currentAttended = 34;
  const currentTotal = 40;

  // What-if calculation
  const newAttended = currentAttended + futureClasses;
  const newTotal = currentTotal + futureClasses;
  const projectedPct = Math.round((newAttended / newTotal) * 1000) / 10;

  const engagementScore = 84; // composite 0-100

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Early Warning Banner if Risk present */}
      <div className="p-4 rounded-2xl bg-gradient-to-r from-amber-500/20 via-rose-500/20 to-slate-900 border border-amber-500/40 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-xl bg-amber-500/20 text-amber-500 shrink-0">
            <AlertTriangle className="size-icon-section animate-pulse" />
          </div>
          <div>
            <h3 className="text-sm font-sora font-bold text-slate-900 dark:text-white">
              ⚠️ Early Warning Alert: Attendance Risk in NLP & LLMs (CS405)
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">
              Current: 61.2% • Minimum Requirement: 75.0% • Attend next 4 consecutive sessions to clear risk.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => toast.success('Sent message to Faculty Advisor Prof. G. Anitha')}
          className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-sora font-bold text-xs flex items-center justify-center gap-1.5 cursor-pointer shadow-md shrink-0"
        >
          <MessageSquare className="w-4 h-4" /> Message Advisor
        </button>
      </div>

      {/* Row 1: Composite Engagement Gauge + What-If Calculator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left 6 Cols: Engagement Index Dial */}
        <div className="lg:col-span-6 space-y-4">
          <GlassCard className="p-6">
            <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <div className="flex items-center gap-2">
                <Gauge className="w-5 h-5 text-indigo-500" />
                <h3 className="text-base font-sora font-bold">Composite Engagement Index</h3>
              </div>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-emerald-500/15 text-emerald-600 dark:text-[#00E896]">
                Top 20% Section Rank
              </span>
            </div>

            <div className="flex flex-col sm:flex-row items-center gap-6">
              {/* Dial Gauge Visual */}
              <div className="relative w-36 h-36 flex items-center justify-center shrink-0">
                <svg className="w-full h-full transform -rotate-90" viewBox="0 0 36 36">
                  <path className="text-slate-200 dark:text-slate-800" strokeWidth="4" stroke="currentColor" fill="none" d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" />
                  <path
                    className="text-indigo-500"
                    strokeDasharray={`${engagementScore}, 100`}
                    strokeWidth="4"
                    strokeLinecap="round"
                    stroke="currentColor"
                    fill="none"
                    d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                  />
                </svg>
                <div className="absolute text-center">
                  <span className="text-2xl font-extrabold font-mono">{engagementScore}</span>
                  <span className="block text-[10px] text-slate-500 font-mono">/ 100 INDEX</span>
                </div>
              </div>

              <div className="space-y-2 text-xs font-mono flex-1">
                <div className="flex justify-between border-b border-slate-200 dark:border-white/5 pb-1">
                  <span className="text-slate-500">Attendance Score (30%):</span>
                  <strong className="text-indigo-500">84.5%</strong>
                </div>
                <div className="flex justify-between border-b border-slate-200 dark:border-white/5 pb-1">
                  <span className="text-slate-500">Academic Score (50%):</span>
                  <strong className="text-cyan-500">88.2%</strong>
                </div>
                <div className="flex justify-between border-b border-slate-200 dark:border-white/5 pb-1">
                  <span className="text-slate-500">Activity Score (20%):</span>
                  <strong className="text-amber-500">80.0%</strong>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1">
                  Section Avg: 71.4 Index • You are performing +12.6 points above section average.
                </p>
              </div>
            </div>
          </GlassCard>
        </div>

        {/* Right 6 Cols: What-If Attendance Calculator */}
        <div className="lg:col-span-6 space-y-4">
          <GlassCard className="p-6">
            <div className="flex items-center gap-2 mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <Calculator className="w-5 h-5 text-[#0ea5e9]" />
              <h3 className="text-base font-sora font-bold">"What-If" Attendance Calculator</h3>
            </div>

            <div className="space-y-4 text-xs font-mono">
              <div className="flex justify-between items-center">
                <span className="text-slate-500">If I attend the next:</span>
                <span className="font-bold text-sm text-[#0ea5e9] bg-[#0ea5e9]/10 px-3 py-1 rounded-xl border border-[#0ea5e9]/30">
                  {futureClasses} Consecutive Classes
                </span>
              </div>

              <input
                type="range"
                min="0"
                max="30"
                value={futureClasses}
                onChange={(e) => setFutureClasses(Number(e.target.value))}
                className="w-full accent-[#0ea5e9] cursor-pointer"
              />

              <div className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
                <div>
                  <div className="text-[11px] text-slate-500">PROJECTED ATTENDANCE</div>
                  <div className="text-2xl font-extrabold font-mono text-slate-900 dark:text-white">
                    {projectedPct}%
                  </div>
                </div>

                <div className={`px-3 py-1.5 rounded-xl font-bold ${
                  projectedPct >= 75
                    ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30'
                    : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'
                }`}>
                  {projectedPct >= 75 ? '✓ Exam Eligible (≥75%)' : '⚠️ Shortage Risk (<75%)'}
                </div>
              </div>
            </div>
          </GlassCard>
        </div>
      </div>

      {/* Row 2: Subject Strength Radar Chart */}
      <GlassCard className="p-6">
        <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-indigo-500" />
            <h3 className="text-base font-sora font-bold">Subject Strength & Weakness Radar</h3>
          </div>
          <span className="text-xs font-mono text-slate-500">5 Active Subjects Evaluated</span>
        </div>

        <div className="h-64 w-full">
          <ReResponsiveContainer width="100%" height="100%">
            <ReRadarChart cx="50%" cy="50%" outerRadius="80%" data={RADAR_DATA}>
              <RePolarGrid stroke="#475569" strokeDasharray="3 3" />
              <RePolarAngleAxis dataKey="subject" stroke="#94a3b8" tick={{ fontSize: 11 }} />
              <RePolarRadiusAxis angle={30} domain={[0, 100]} stroke="#475569" />
              <ReRadar name="Score" dataKey="score" stroke="#6366f1" fill="#6366f1" fillOpacity={0.4} />
            </ReRadarChart>
          </ReResponsiveContainer>
        </div>
      </GlassCard>
    </div>
  );
}
