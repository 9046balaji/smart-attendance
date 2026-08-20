import { motion } from 'framer-motion';
import Badge from '@/components/ui/Badge';
import GlassCard from '@/components/ui/GlassCard';
import { BookOpen } from 'lucide-react';

export interface SubjectRiskRow {
  code: string;
  name: string;
  percentage: number;
  attended: number;
  total: number;
  faculty: string;
}

interface SubjectBarsProps {
  subjects?: SubjectRiskRow[];
}

const DEFAULT_SUBJECTS: SubjectRiskRow[] = [
  { code: 'CS401', name: 'Deep Learning & Neural Networks', percentage: 92, attended: 34, total: 37, faculty: 'Dr. K. Srinivas' },
  { code: 'CS402', name: 'Computer Vision & SCRFD Detection', percentage: 88, attended: 30, total: 34, faculty: 'Prof. M. Venu' },
  { code: 'CS403', name: 'Vector Databases & FAISS Indexing', percentage: 78, attended: 25, total: 32, faculty: 'Dr. P. Radhika' },
  { code: 'CS404', name: 'Distributed Cloud Microservices', percentage: 68, attended: 21, total: 31, faculty: 'Dr. S. Ramesh' },
  { code: 'CS405', name: 'Natural Language Processing & LLMs', percentage: 61, attended: 17, total: 28, faculty: 'Prof. G. Anitha' },
];

export default function SubjectBars({ subjects = DEFAULT_SUBJECTS }: SubjectBarsProps) {
  return (
    <GlassCard className="p-6 text-slate-900 dark:text-white font-mono text-xs">
      <div className="flex items-center justify-between mb-6 pb-4 border-b border-slate-200 dark:border-white/10">
        <div>
          <div className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-[#6366f1]" />
            <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Subject-wise Attendance & Risk Matrix</h3>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">Horizontal breakdown with automatic risk categorization (≥75% Safe, 65-74% Warning, &lt;65% At Risk)</p>
        </div>
      </div>

      <div className="space-y-4">
        {subjects.map((sub, idx) => {
          let riskVariant = 'risk_low';
          let barGradient = 'from-emerald-500 to-[#0ea5e9]';
          let textColor = 'text-emerald-600 dark:text-[#00E896]';
          let isPulseRed = false;

          if (sub.percentage < 65) {
            riskVariant = 'risk_high';
            barGradient = 'from-rose-500 to-rose-600';
            textColor = 'text-rose-500';
            isPulseRed = true;
          } else if (sub.percentage < 75) {
            riskVariant = 'risk_medium';
            barGradient = 'from-amber-400 to-amber-500';
            textColor = 'text-amber-500';
          }

          return (
            <motion.div
              key={sub.code}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: idx * 0.08 }}
              className={`p-4 rounded-xl border bg-slate-100 dark:bg-white/[0.03] transition-all duration-300 ${
                isPulseRed ? 'border-rose-500/40 shadow-[0_0_15px_rgba(244,63,94,0.2)]' : 'border-slate-200 dark:border-white/5'
              }`}
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2.5">
                  <span className="px-2 py-0.5 rounded font-mono text-xs font-bold bg-[#6366f1]/20 text-[#0ea5e9]">
                    {sub.code}
                  </span>
                  <span className="font-bold text-xs font-sora text-slate-900 dark:text-white">{sub.name}</span>
                  <span className="text-xs text-slate-500 hidden lg:inline">• {sub.faculty}</span>
                </div>

                <div className="flex items-center gap-3">
                  <span className={`font-mono font-bold text-xs ${textColor}`}>
                    {sub.attended}/{sub.total} ({sub.percentage}%)
                  </span>
                  <Badge variant={riskVariant} size="sm" />
                </div>
              </div>

              {/* Progress Bar Container */}
              <div className="relative w-full h-2.5 bg-slate-200 dark:bg-slate-900/80 rounded-full overflow-hidden border border-slate-300 dark:border-white/5">
                {/* 75% Target Threshold Marker Line */}
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-slate-400 dark:bg-white/40 z-10"
                  style={{ left: '75%' }}
                  title="75% Minimum Required Threshold"
                />

                <motion.div
                  initial={{ width: 0 }}
                  animate={{ width: `${sub.percentage}%` }}
                  transition={{ duration: 1, ease: 'easeOut', delay: idx * 0.1 }}
                  className={`h-full rounded-full bg-gradient-to-r ${barGradient} shadow-xs`}
                />
              </div>
            </motion.div>
          );
        })}
      </div>
    </GlassCard>
  );
}
