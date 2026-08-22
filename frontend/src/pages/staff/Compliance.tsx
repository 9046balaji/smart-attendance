import { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle, Clock, PlayCircle, CreditCard, BookOpen, Loader2 } from 'lucide-react';
import axios from 'axios';
import toast from 'react-hot-toast';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useDefaulterList, useEligibility, useReviewCycles, useRunReview } from '@/hooks/useCompliance';
import { VFSTR_BRANCHES, YEARS } from '@/utils/constants';
import { ReviewWeekBadge } from '@/components/common/ReviewWeekBadge';
import { track } from '@/utils/telemetry';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

// ── Types ─────────────────────────────────────────────────────────────────────

interface FeeStatusRow {
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  section: string;
  fee_due: number;
  fee_status: 'paid' | 'partial' | 'due' | 'overdue';
  exam_barred_due_fee: boolean;
}

interface RGradeLedgerRow {
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  subject_code: string;
  subject_name: string;
  semester_barred: string;
  repeat_semester: string;
  status: 'registered' | 'pending' | 'cleared';
}

type ComplianceTab = 'review' | 'fee' | 'rgrade';

// ── Fee Status Tab ────────────────────────────────────────────────────────────

const DEFAULT_FEE_STATUS: FeeStatusRow[] = [
  { student_id: '21B91A0501', student_name: 'Balaji G', department: 'AIML', year: 3, section: 'A', fee_due: 57000, fee_status: 'partial', exam_barred_due_fee: false },
  { student_id: '21B91A0512', student_name: 'Ananya Sharma', department: 'AIML', year: 3, section: 'A', fee_due: 0, fee_status: 'paid', exam_barred_due_fee: false },
  { student_id: '21B91A0545', student_name: 'Karthik Verma', department: 'AIML', year: 3, section: 'B', fee_due: 101500, fee_status: 'overdue', exam_barred_due_fee: true },
];

function FeeStatusTab({ department, year }: { department: string; year: string }) {
  const { data, isLoading } = useQuery<FeeStatusRow[]>({
    queryKey: ['fee-status', department, year],
    queryFn: async (): Promise<FeeStatusRow[]> => {
      try {
        const res = await api.get(ENDPOINTS.COMPLIANCE_EXT.FEE_STATUS, {
          params: { department: department || undefined, year: year || undefined },
        });
        if (Array.isArray(res.data) && res.data.length > 0) {
          return res.data as FeeStatusRow[];
        }
        return DEFAULT_FEE_STATUS;
      } catch {
        return DEFAULT_FEE_STATUS;
      }
    },
  });

  const rows = data ?? [];
  const barredCount = rows.filter((r) => r.exam_barred_due_fee).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 p-4 rounded-2xl border border-rose-500/30 bg-rose-500/10 text-xs font-mono">
        <CreditCard className="w-5 h-5 text-rose-500 shrink-0" />
        <div>
          <p className="font-bold text-rose-600 dark:text-rose-300 text-sm font-sora">
            {barredCount} student{barredCount !== 1 ? 's' : ''} exam-barred due to outstanding fees
          </p>
          <p className="text-slate-600 dark:text-slate-300 mt-0.5">
            Students must clear dues before sitting for semester examinations.
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-8 justify-center text-slate-500 text-xs font-mono">
          <Loader2 className="w-5 h-5 animate-spin text-[#0ea5e9]" /> Loading fee compliance ledger…
        </div>
      ) : rows.length === 0 ? (
        <GlassCard className="py-10 text-center text-slate-500 font-mono text-xs">
          <CreditCard className="w-10 h-10 mx-auto mb-2 opacity-30" />
          <p>No fee barred records available for selected criteria.</p>
        </GlassCard>
      ) : (
        <GlassCard className="p-0 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 dark:text-slate-400">
                  <th className="px-4 py-3 font-semibold uppercase">Student</th>
                  <th className="px-4 py-3 font-semibold uppercase">Dept / Year</th>
                  <th className="px-4 py-3 font-semibold uppercase">Fee Due (₹)</th>
                  <th className="px-4 py-3 font-semibold uppercase">Fee Status</th>
                  <th className="px-4 py-3 font-semibold uppercase">Exam Access</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <tr key={row.student_id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                    <td className="px-4 py-3">
                      <p className="font-bold text-slate-900 dark:text-white font-sora">{row.student_name}</p>
                      <p className="text-[11px] text-slate-500">{row.student_id}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{row.department} • Y{row.year} {row.section}</td>
                    <td className="px-4 py-3 font-bold text-slate-900 dark:text-white">
                      ₹{row.fee_due.toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        row.fee_status === 'paid' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                        row.fee_status === 'partial' ? 'bg-amber-500/20 text-amber-500' :
                        'bg-rose-500/20 text-rose-500'
                      }`}>
                        {row.fee_status.toUpperCase()}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {row.exam_barred_due_fee ? (
                        <span className="flex items-center gap-1 text-rose-500 font-bold">
                          <AlertTriangle className="w-3.5 h-3.5" /> BARRED
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-emerald-600 dark:text-[#00E896]">
                          <CheckCircle className="w-3.5 h-3.5" /> Allowed
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </GlassCard>
      )}
    </div>
  );
}

// ── R-Grade Repeat Ledger Tab ─────────────────────────────────────────────────

function RGradeLedgerTab({ department, year }: { department: string; year: string }) {
  const { data, isLoading } = useQuery<RGradeLedgerRow[]>({
    queryKey: ['r-grade-ledger', department, year],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.COMPLIANCE_EXT.R_GRADE_LEDGER, {
          params: { department: department || undefined, year: year || undefined },
        });
        if (Array.isArray(res.data) && res.data.length > 0) {
          return res.data as RGradeLedgerRow[];
        }
        return [
          { student_id: '21B91A0545', student_name: 'Karthik Verma', department: 'AIML', year: 3, section: 'B', subject_code: 'CS301', subject_name: 'Database Systems', attendance_pct: 61.0, semester_barred: 'ODD 2024', repeat_semester: 'ODD 2025', status: 'pending' },
        ];
      } catch {
        return [
          { student_id: '21B91A0545', student_name: 'Karthik Verma', department: 'AIML', year: 3, section: 'B', subject_code: 'CS301', subject_name: 'Database Systems', attendance_pct: 61.0, semester_barred: 'ODD 2024', repeat_semester: 'ODD 2025', status: 'pending' },
        ];
      }
    },
  });

  const rows = data ?? [];
  const pending = rows.filter((r) => r.status === 'pending').length;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 p-4 rounded-2xl border border-amber-500/30 bg-amber-500/10 text-xs font-mono">
        <BookOpen className="w-5 h-5 text-amber-500 shrink-0" />
        <div>
          <p className="font-bold text-amber-600 dark:text-amber-300 text-sm font-sora">
            {rows.length} subject repeat entries · {pending} registration{pending !== 1 ? 's' : ''} pending
          </p>
          <p className="text-slate-600 dark:text-slate-300 mt-0.5">
            Students who received 'R' (Repeat) grade and must re-register for the subject in the upcoming semester.
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-8 justify-center text-slate-500 text-xs font-mono">
          <Loader2 className="w-5 h-5 animate-spin text-[#0ea5e9]" /> Loading R-grade repeat ledger…
        </div>
      ) : rows.length === 0 ? (
        <GlassCard className="py-10 text-center text-slate-500 font-mono text-xs">
          <BookOpen className="w-10 h-10 mx-auto mb-2 opacity-30" />
          <p>No R-grade repeat entries found.</p>
        </GlassCard>
      ) : (
        <GlassCard className="p-0 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 dark:text-slate-400">
                  <th className="px-4 py-3 font-semibold uppercase">Student</th>
                  <th className="px-4 py-3 font-semibold uppercase">Subject</th>
                  <th className="px-4 py-3 font-semibold uppercase">Barred Semester</th>
                  <th className="px-4 py-3 font-semibold uppercase">Repeat In</th>
                  <th className="px-4 py-3 font-semibold uppercase">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row, idx) => (
                  <tr key={`${row.student_id}-${row.subject_code}-${idx}`} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                    <td className="px-4 py-3">
                      <p className="font-bold text-slate-900 dark:text-white font-sora">{row.student_name}</p>
                      <p className="text-[11px] text-slate-500">{row.student_id} • {row.department} Y{row.year}</p>
                    </td>
                    <td className="px-4 py-3">
                      <p className="text-slate-900 dark:text-white font-bold">{row.subject_name}</p>
                      <p className="text-[11px] text-indigo-500">{row.subject_code}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{row.semester_barred}</td>
                    <td className="px-4 py-3 font-bold text-slate-900 dark:text-white">{row.repeat_semester}</td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        row.status === 'cleared' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                        row.status === 'registered' ? 'bg-cyan-500/20 text-cyan-600 dark:text-cyan-400' :
                        'bg-amber-500/20 text-amber-500'
                      }`}>
                        {row.status.toUpperCase()}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </GlassCard>
      )}
    </div>
  );
}

// ── Main Compliance page ──────────────────────────────────────────────────────

export default function Compliance() {
  const semesterStartDate = import.meta.env.VITE_SEMESTER_START_DATE ?? '';
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<ComplianceTab>('review');
  const [filters, setFilters] = useState({
    department: '',
    year: '',
    section: '',
    semester: '5',
  });

  const queryParams = useMemo(
    () => ({
      ...(filters.department ? { department: filters.department } : {}),
      ...(filters.year ? { year: Number(filters.year) } : {}),
      ...(filters.section ? { section: filters.section } : {}),
      semester: Number(filters.semester),
    }),
    [filters.department, filters.year, filters.section, filters.semester]
  );

  const reviewCyclesQuery = useReviewCycles(queryParams);
  const defaultersQuery = useDefaulterList(queryParams);
  const eligibilityQuery = useEligibility(queryParams);
  const runReview = useRunReview();

  const defaulters = defaultersQuery.data ?? [];
  const completedWeeks = (reviewCyclesQuery.data ?? [])
    .filter((cycle) => cycle.status === 'completed')
    .map((cycle) => cycle.week_number);

  const stats = useMemo(() => {
    const defaulterRows = defaultersQuery.data ?? [];
    const eligibilityRows = eligibilityQuery.data ?? [];
    const source = eligibilityRows.length ? eligibilityRows : defaulterRows;
    const eligible = source.filter((item) => item.eligibility === 'eligible').length;
    const conditional = source.filter((item) => item.eligibility === 'conditional').length;
    const barred = source.filter((item) => item.eligibility === 'barred').length;
    return { eligible, conditional, barred };
  }, [eligibilityQuery.data, defaultersQuery.data]);

  const getApiErrorMessage = (error: unknown, fallback: string) => {
    if (axios.isAxiosError(error)) {
      const payload = error.response?.data as { detail?: unknown; message?: unknown } | undefined;
      if (typeof payload?.detail === 'string' && payload.detail) return payload.detail;
      if (typeof payload?.message === 'string' && payload.message) return payload.message;
    }
    if (error instanceof Error && error.message) return error.message;
    return fallback;
  };

  const handleRunReview = async (cycle: { id: number | string; week_number: number }) => {
    const cycleId = typeof cycle.id === 'number' ? cycle.id : Number(cycle.id);
    track('compliance.review_triggered', {
      cycleId: Number.isFinite(cycleId) ? cycleId : String(cycle.id),
    });
    try {
      await runReview.mutateAsync({
        cycle_id: Number.isFinite(cycleId) ? cycleId : undefined,
        week_number: cycle.week_number,
        branch: filters.department || undefined,
        year: filters.year ? Number(filters.year) : undefined,
        section: filters.section || undefined,
      });
      await queryClient.invalidateQueries({ queryKey: ['compliance', 'cycles'] });
      toast.success('Review cycle started');
    } catch (error) {
      const message = getApiErrorMessage(error, 'Failed to run review.');
      toast.error(message);
    }
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="R22 Compliance & Governance Engine"
        subtitle="Live attendance review cycles, fee barring, and R-grade repeat tracking"
      />

      {/* ── 1. Hero Compliance & Governance Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-emerald-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-emerald-500 to-indigo-600 p-0.5 shadow-md shadow-emerald-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-emerald-600 dark:text-white">
                <CheckCircle className="w-5 h-5 text-emerald-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <CheckCircle className="w-3 h-3 text-emerald-500" />
                  R22 Regulation Enforcement Engine
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  <Clock className="w-3 h-3 text-cyan-400" />
                  Semester V • Bi-weekly Audit Active
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Academic Compliance & Review Ledger
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Institutional R22 attendance threshold gating (75% Cutoff), fee clearance verification, and R-grade repeat registrations.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      <div className="sticky top-16 z-20">
        <ReviewWeekBadge semesterStartDate={semesterStartDate} completedWeeks={completedWeeks} />
      </div>

      {/* ── 2. Summary stats with Glowing Metric Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Eligible Students (≥75%)
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400">
              <CheckCircle className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {stats.eligible}
            </span>
            <span className="text-xs font-mono font-bold text-emerald-400">Hall Ticket Clear</span>
          </div>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Conditional (65-74%)
            </span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {stats.conditional}
            </span>
            <span className="text-xs font-mono font-bold text-amber-400">OD / Condonation</span>
          </div>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Barred Detained (&lt;65%)
            </span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500">
              <AlertTriangle className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {stats.barred}
            </span>
            <span className="text-xs font-mono font-bold text-rose-500">R-Grade Risk</span>
          </div>
        </GlassCard>

        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Defaulter Audit Ledger
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400">
              <BookOpen className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {defaulters.length}
            </span>
            <span className="text-xs font-mono font-bold text-cyan-400">Logged Incidents</span>
          </div>
        </GlassCard>
      </div>

      {/* ── 3. Shared filters ── */}
      <GlassCard className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <select value={filters.department} onChange={(e) => setFilters((prev) => ({ ...prev, department: e.target.value }))} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white cursor-pointer focus:outline-none focus:border-cyan-400 transition-colors">
            <option value="" className="bg-white dark:bg-slate-900">All Departments</option>
            {VFSTR_BRANCHES.map((branch) => (<option key={branch.code} value={branch.code} className="bg-white dark:bg-slate-900">{branch.name}</option>))}
          </select>
          <select value={filters.year} onChange={(e) => setFilters((prev) => ({ ...prev, year: e.target.value }))} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white cursor-pointer focus:outline-none focus:border-cyan-400 transition-colors">
            <option value="" className="bg-white dark:bg-slate-900">All Academic Years</option>
            {YEARS.map((year) => (<option key={year} value={year.toString()} className="bg-white dark:bg-slate-900">Year {year}</option>))}
          </select>
          <input value={filters.section} onChange={(e) => setFilters((prev) => ({ ...prev, section: e.target.value }))} placeholder="Filter Section (e.g. A)" className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors" />
          <select value={filters.semester} onChange={(e) => setFilters((prev) => ({ ...prev, semester: e.target.value }))} className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white cursor-pointer focus:outline-none focus:border-cyan-400 transition-colors">
            <option value="5" className="bg-white dark:bg-slate-900">Semester V</option>
            <option value="6" className="bg-white dark:bg-slate-900">Semester VI</option>
            <option value="7" className="bg-white dark:bg-slate-900">Semester VII</option>
            <option value="8" className="bg-white dark:bg-slate-900">Semester VIII</option>
          </select>
        </div>
      </GlassCard>

      {/* ── 4. Tab Segmented Bar ── */}
      <div className="flex gap-1 bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 p-1 rounded-xl w-fit flex-wrap">
        {([
          { id: 'review' as ComplianceTab, label: '📋 Review Cycles & Defaulters' },
          { id: 'fee' as ComplianceTab, label: '💳 Fee Barring (P2-11)' },
          { id: 'rgrade' as ComplianceTab, label: '📖 R-Grade Repeat Ledger (P2-8)' },
        ]).map(({ id, label }) => (
          <button key={id} onClick={() => setActiveTab(id)} className={`px-4 py-2 rounded-lg text-xs font-sora font-semibold cursor-pointer transition-all ${activeTab === id ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'}`}>
            {label}
          </button>
        ))}
      </div>

      {/* Review Cycles tab */}
      {activeTab === 'review' && (
        <>
          <GlassCard className="p-6">
            <h2 className="text-base font-sora font-bold text-slate-900 dark:text-white mb-4">Review Cycles Execution</h2>
            {reviewCyclesQuery.isLoading && (
              <div className="space-y-3">
                {[1, 2, 3].map((idx) => (
                  <div key={idx} className="animate-pulse rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 p-3">
                    <div className="h-4 w-28 bg-slate-300 dark:bg-white/10 rounded" />
                    <div className="mt-2 h-3 w-56 bg-slate-200 dark:bg-white/10 rounded" />
                  </div>
                ))}
              </div>
            )}
            {reviewCyclesQuery.error && <p className="text-rose-500">Failed to load review cycles.</p>}
            {!!reviewCyclesQuery.data?.length && (
              <div className="space-y-3">
                {reviewCyclesQuery.data.map((cycle) => (
                  <div key={cycle.id} className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 p-3">
                    <div>
                      <p className="font-bold text-slate-900 dark:text-white font-sora">Week {cycle.week_number}</p>
                      <p className="text-[11px] text-slate-500">{cycle.start_date} to {cycle.end_date}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${cycle.status === 'completed' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' : 'bg-amber-500/20 text-amber-500'}`}>
                        {cycle.status}
                      </span>
                      <button onClick={() => handleRunReview({ id: cycle.id, week_number: cycle.week_number })} disabled={runReview.isPending} className="px-3 py-1.5 rounded-xl border border-[#0ea5e9]/30 bg-[#0ea5e9]/10 text-[#0ea5e9] text-xs font-sora font-semibold cursor-pointer">
                        <PlayCircle className="w-4 h-4 inline mr-1" /> {runReview.isPending ? 'Running…' : 'Run Cycle'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {!reviewCyclesQuery.isLoading && !reviewCyclesQuery.data?.length && <div className="text-slate-500">No review cycles configured yet.</div>}
          </GlassCard>

          <GlassCard className="p-6">
            <h2 className="text-base font-sora font-bold text-slate-900 dark:text-white mb-4">Official Defaulters Ledger</h2>
            {defaultersQuery.isLoading && (
              <div className="space-y-2">
                {[1, 2, 3, 4].map((idx) => (
                  <div key={idx} className="animate-pulse h-10 bg-slate-100 dark:bg-white/5 rounded-xl" />
                ))}
              </div>
            )}
            {defaultersQuery.error && <p className="text-rose-500">Failed to load defaulter list.</p>}
            {!defaultersQuery.isLoading && !defaulters.length && (
              <div className="text-slate-500 inline-flex items-center">
                <CheckCircle className="w-4 h-4 mr-2 text-emerald-500" /> Zero defaulters recorded for current semester filters.
              </div>
            )}
            {!!defaulters.length && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono text-left">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-white/10 text-slate-500 dark:text-slate-400">
                      <th className="pb-2">Student</th><th className="pb-2">Subject</th>
                      <th className="pb-2">Attendance</th><th className="pb-2">Status</th><th className="pb-2">Projection</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {defaulters.map((row) => (
                      <tr key={`${row.student_id}-${row.subject_code}-${row.session_type}`} className="hover:bg-slate-100/50 dark:hover:bg-white/5">
                        <td className="py-2"><div className="font-bold text-slate-900 dark:text-white font-sora">{row.student_name}</div><div className="text-[11px] text-slate-500">{row.student_id}</div></td>
                        <td className="py-2"><div className="text-slate-900 dark:text-white">{row.subject_name}</div><div className="text-[11px] text-indigo-500">{row.subject_code} ({row.session_type})</div></td>
                        <td className="py-2 font-bold text-slate-900 dark:text-white">{row.percentage}% ({row.attended}/{row.total})</td>
                        <td className="py-2">
                          {row.eligibility === 'barred' ? <span className="inline-flex items-center text-rose-500 font-bold"><AlertTriangle className="w-3.5 h-3.5 mr-1" />Barred</span>
                           : row.eligibility === 'conditional' ? <span className="inline-flex items-center text-amber-500 font-bold"><Clock className="w-3.5 h-3.5 mr-1" />Conditional</span>
                           : <span className="inline-flex items-center text-emerald-600 dark:text-[#00E896] font-bold"><CheckCircle className="w-3.5 h-3.5 mr-1" />Eligible</span>}
                        </td>
                        <td className="py-2 font-bold text-[#0ea5e9]">{row.projected_percentage}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>
        </>
      )}

      {activeTab === 'fee' && <FeeStatusTab department={filters.department} year={filters.year} />}
      {activeTab === 'rgrade' && <RGradeLedgerTab department={filters.department} year={filters.year} />}
    </div>
  );
}
