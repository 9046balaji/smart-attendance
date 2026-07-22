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

// ── P2-11: Fee Status Tab ─────────────────────────────────────────────────────

function FeeStatusTab({ department, year }: { department: string; year: string }) {
  const { data, isLoading } = useQuery<FeeStatusRow[]>({
    queryKey: ['fee-status', department, year],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.COMPLIANCE_EXT.FEE_STATUS, {
          params: { department: department || undefined, year: year || undefined },
        });
        return res.data as FeeStatusRow[];
      } catch {
        return [];
      }
    },
  });

  const rows = data ?? [];
  const barredCount = rows.filter((r) => r.exam_barred_due_fee).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 p-4 rounded-xl border border-rose-500/20 bg-rose-500/5">
        <CreditCard className="w-5 h-5 text-rose-400 shrink-0" />
        <div>
          <p className="font-semibold text-rose-300 text-sm">
            {barredCount} student{barredCount !== 1 ? 's' : ''} exam-barred due to outstanding fees
          </p>
          <p className="text-xs text-slate-400 mt-0.5">
            Students must clear dues before they can sit for semester examinations.
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-8 justify-center text-slate-400">
          <Loader2 className="w-5 h-5 animate-spin" /> Loading fee data…
        </div>
      ) : rows.length === 0 ? (
        <div className="py-10 text-center text-slate-400">
          <CreditCard className="w-10 h-10 mx-auto mb-2 opacity-30" />
          <p className="text-sm">No fee data available. Backend endpoint may not be configured.</p>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Student</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Dept / Year</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Fee Due (₹)</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Fee Status</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Exam Access</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((row) => (
                <tr key={row.student_id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3">
                    <p className="font-medium text-black">{row.student_name}</p>
                    <p className="text-xs text-slate-500">{row.student_id}</p>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{row.department} · Y{row.year} {row.section}</td>
                  <td className="px-4 py-3 font-mono font-semibold text-slate-800">
                    ₹{row.fee_due.toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
                      row.fee_status === 'paid' ? 'bg-emerald-100 text-emerald-700' :
                      row.fee_status === 'partial' ? 'bg-amber-100 text-amber-700' :
                      row.fee_status === 'due' ? 'bg-orange-100 text-orange-700' :
                      'bg-rose-100 text-rose-700'
                    }`}>
                      {row.fee_status.toUpperCase()}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {row.exam_barred_due_fee ? (
                      <span className="flex items-center gap-1.5 text-rose-600 text-xs font-semibold">
                        <AlertTriangle className="w-3.5 h-3.5" /> BARRED
                      </span>
                    ) : (
                      <span className="flex items-center gap-1.5 text-emerald-600 text-xs">
                        <CheckCircle className="w-3.5 h-3.5" /> Allowed
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── P2-8: R-Grade Repeat Ledger Tab ──────────────────────────────────────────

function RGradeLedgerTab({ department, year }: { department: string; year: string }) {
  const { data, isLoading } = useQuery<RGradeLedgerRow[]>({
    queryKey: ['r-grade-ledger', department, year],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.COMPLIANCE_EXT.R_GRADE_LEDGER, {
          params: { department: department || undefined, year: year || undefined },
        });
        return res.data as RGradeLedgerRow[];
      } catch {
        return [];
      }
    },
  });

  const rows = data ?? [];
  const pending = rows.filter((r) => r.status === 'pending').length;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 p-4 rounded-xl border border-amber-500/20 bg-amber-500/5">
        <BookOpen className="w-5 h-5 text-amber-400 shrink-0" />
        <div>
          <p className="font-semibold text-amber-300 text-sm">
            {rows.length} subject repeat entries · {pending} registration{pending !== 1 ? 's' : ''} pending
          </p>
          <p className="text-xs text-slate-400 mt-0.5">
            Students who received 'R' (Repeat) grade and must re-register for the subject in the upcoming semester.
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 py-8 justify-center text-slate-400">
          <Loader2 className="w-5 h-5 animate-spin" /> Loading R-grade ledger…
        </div>
      ) : rows.length === 0 ? (
        <div className="py-10 text-center text-slate-400">
          <BookOpen className="w-10 h-10 mx-auto mb-2 opacity-30" />
          <p className="text-sm">No R-grade repeat entries found. Backend endpoint may not be configured.</p>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Student</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Subject</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Barred Semester</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Repeat In</th>
                <th className="px-4 py-3 text-xs font-semibold text-slate-500 uppercase">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((row, idx) => (
                <tr key={`${row.student_id}-${row.subject_code}-${idx}`} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3">
                    <p className="font-medium text-black">{row.student_name}</p>
                    <p className="text-xs text-slate-500">{row.student_id} · {row.department} Y{row.year}</p>
                  </td>
                  <td className="px-4 py-3">
                    <p className="text-black">{row.subject_name}</p>
                    <p className="text-xs text-slate-500 font-mono">{row.subject_code}</p>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{row.semester_barred}</td>
                  <td className="px-4 py-3 font-semibold text-slate-800">{row.repeat_semester}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
                      row.status === 'cleared' ? 'bg-emerald-100 text-emerald-700' :
                      row.status === 'registered' ? 'bg-blue-100 text-blue-700' :
                      'bg-amber-100 text-amber-700'
                    }`}>
                      {row.status.charAt(0).toUpperCase() + row.status.slice(1)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold font-sora text-black">R22 Compliance Engine</h1>
          <p className="text-slate-600 mt-1">Live compliance data from API (no static mock sets).</p>
        </div>
      </div>

      <div className="sticky top-16 z-20">
        <ReviewWeekBadge semesterStartDate={semesterStartDate} completedWeeks={completedWeeks} />
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-sm text-slate-400">Eligible</p>
          <p className="text-2xl font-bold text-emerald-400 mt-1">{stats.eligible}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-sm text-slate-400">Conditional</p>
          <p className="text-2xl font-bold text-amber-400 mt-1">{stats.conditional}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-sm text-slate-400">Barred</p>
          <p className="text-2xl font-bold text-red-400 mt-1">{stats.barred}</p>
        </div>
        <div className="rounded-xl border border-white/10 bg-white/5 p-4">
          <p className="text-sm text-slate-400">Defaulter Rows</p>
          <p className="text-2xl font-bold text-cyan-300 mt-1">{defaulters.length}</p>
        </div>
      </div>

      {/* Shared filters */}
      <div className="rounded-2xl border border-white/10 bg-white/5 p-4 grid grid-cols-1 md:grid-cols-4 gap-3">
        <select value={filters.department} onChange={(e) => setFilters((prev) => ({ ...prev, department: e.target.value }))} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2">
          <option value="">All Departments</option>
          {VFSTR_BRANCHES.map((branch) => (<option key={branch.code} value={branch.code}>{branch.name}</option>))}
        </select>
        <select value={filters.year} onChange={(e) => setFilters((prev) => ({ ...prev, year: e.target.value }))} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2">
          <option value="">All Years</option>
          {YEARS.map((year) => (<option key={year} value={year.toString()}>Year {year}</option>))}
        </select>
        <input value={filters.section} onChange={(e) => setFilters((prev) => ({ ...prev, section: e.target.value }))} placeholder="Section" className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2" />
        <select value={filters.semester} onChange={(e) => setFilters((prev) => ({ ...prev, semester: e.target.value }))} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2">
          <option value="5">Semester 5</option>
          <option value="6">Semester 6</option>
          <option value="7">Semester 7</option>
          <option value="8">Semester 8</option>
        </select>
      </div>

      {/* Tab bar */}
      <div className="flex gap-1 bg-white/5 border border-white/10 p-1 rounded-xl w-fit flex-wrap">
        {([
          { id: 'review' as ComplianceTab, label: '📋 Review Cycles & Defaulters' },
          { id: 'fee' as ComplianceTab, label: '💳 Fee Barring (P2-11)' },
          { id: 'rgrade' as ComplianceTab, label: '📖 R-Grade Repeat Ledger (P2-8)' },
        ]).map(({ id, label }) => (
          <button key={id} onClick={() => setActiveTab(id)} className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${activeTab === id ? 'bg-white/10 text-slate-100 border border-white/10' : 'text-slate-400 hover:text-slate-200'}`}>
            {label}
          </button>
        ))}
      </div>

      {/* Review Cycles tab */}
      {activeTab === 'review' && (
        <>
          <div className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 className="text-lg font-semibold text-black mb-4">Review Cycles</h2>
            {reviewCyclesQuery.isLoading && (
              <div className="space-y-3">
                {[1, 2, 3].map((idx) => (
                  <div key={idx} className="animate-pulse rounded-lg border border-white/10 bg-black/20 p-3">
                    <div className="h-4 w-28 bg-white/10 rounded" />
                    <div className="mt-2 h-3 w-56 bg-white/10 rounded" />
                  </div>
                ))}
              </div>
            )}
            {reviewCyclesQuery.error && <p className="text-red-300">Failed to load review cycles.</p>}
            {!!reviewCyclesQuery.data?.length && (
              <div className="space-y-3">
                {reviewCyclesQuery.data.map((cycle) => (
                  <div key={cycle.id} className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div>
                      <p className="font-medium text-black">Week {cycle.week_number}</p>
                      <p className="text-xs text-slate-600">{cycle.start_date} to {cycle.end_date}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`text-xs px-2 py-1 rounded ${cycle.status === 'completed' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'}`}>
                        {cycle.status}
                      </span>
                      <button onClick={() => handleRunReview({ id: cycle.id, week_number: cycle.week_number })} disabled={runReview.isPending} className="px-3 py-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300 text-sm">
                        <PlayCircle className="w-4 h-4 inline mr-1" /> {runReview.isPending ? 'Running…' : 'Run'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {!reviewCyclesQuery.isLoading && !reviewCyclesQuery.data?.length && <div className="text-slate-400">No review cycles yet</div>}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 className="text-lg font-semibold text-black mb-4">Defaulter List</h2>
            {defaultersQuery.isLoading && (
              <div className="space-y-2">
                {[1, 2, 3, 4].map((idx) => (
                  <div key={idx} className="animate-pulse h-10 bg-slate-100 rounded" />
                ))}
              </div>
            )}
            {defaultersQuery.error && <p className="text-red-300">Failed to load defaulter list.</p>}
            {!defaultersQuery.isLoading && !defaulters.length && (
              <div className="text-slate-400 inline-flex items-center">
                <CheckCircle className="w-4 h-4 mr-2 text-emerald-400" /> No defaulters found
              </div>
            )}
            {!!defaulters.length && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead>
                    <tr className="border-b border-white/10 text-slate-400">
                      <th className="pb-2">Student</th><th className="pb-2">Subject</th>
                      <th className="pb-2">Attendance</th><th className="pb-2">Status</th><th className="pb-2">Projection</th>
                    </tr>
                  </thead>
                  <tbody>
                    {defaulters.map((row) => (
                      <tr key={`${row.student_id}-${row.subject_code}-${row.session_type}`} className="border-b border-white/5">
                        <td className="py-2"><div className="font-medium text-black">{row.student_name}</div><div className="text-xs text-slate-500">{row.student_id}</div></td>
                        <td className="py-2"><div className="text-black">{row.subject_name}</div><div className="text-xs text-slate-500">{row.subject_code} ({row.session_type})</div></td>
                        <td className="py-2">{row.percentage}% ({row.attended}/{row.total})</td>
                        <td className="py-2">
                          {row.eligibility === 'barred' ? <span className="inline-flex items-center text-red-300"><AlertTriangle className="w-3 h-3 mr-1" />Barred</span>
                           : row.eligibility === 'conditional' ? <span className="inline-flex items-center text-amber-300"><Clock className="w-3 h-3 mr-1" />Conditional</span>
                           : <span className="inline-flex items-center text-emerald-300"><CheckCircle className="w-3 h-3 mr-1" />Eligible</span>}
                        </td>
                        <td className="py-2">{row.projected_percentage}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {activeTab === 'fee' && <FeeStatusTab department={filters.department} year={filters.year} />}
      {activeTab === 'rgrade' && <RGradeLedgerTab department={filters.department} year={filters.year} />}
    </div>
  );
}
