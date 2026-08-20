import { useState } from 'react';
import { AlertCircle, CheckCircle, Clock, Search, XCircle } from 'lucide-react';
import axios from 'axios';
import toast from 'react-hot-toast';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { useQueryClient } from '@tanstack/react-query';
import { useCreateOverride, useOverrideHistory, OVERRIDE_HISTORY_QUERY_KEY } from '@/hooks/useOverrides';
import { useSessions } from '@/hooks/useSessions';
import { useStudents } from '@/hooks/useStudents';
import { useDebounce } from '@/hooks/useDebounce';
import { track, toOpaqueId } from '@/utils/telemetry';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import Modal from '@/components/ui/Modal';

const overrideSchema = z.object({
  studentId: z.string().min(1, 'Please select a student'),
  sessionId: z.string().min(1, 'Please select a session'),
  newStatus: z.enum(['present', 'absent']),
  reason: z.string().min(10, 'Reason must be at least 10 characters long').max(200, 'Reason is too long'),
});

type OverrideFormValues = z.infer<typeof overrideSchema>;

export default function Override() {
  const queryClient = useQueryClient();
  const [searchQuery, setSearchQuery] = useState('');
  const [showConfirm, setShowConfirm] = useState(false);
  const debouncedSearch = useDebounce(searchQuery, 300);

  const studentsQuery = useStudents({ page: 1, per_page: 100, search: debouncedSearch || undefined });
  const sessionsQuery = useSessions();
  const historyQuery = useOverrideHistory({ page: 1, per_page: 20 });
  const createOverride = useCreateOverride();

  const students = studentsQuery.data?.items ?? [];
  const sessions = sessionsQuery.data ?? [];
  const historyRows = historyQuery.data?.items ?? [];

  const {
    control,
    handleSubmit,
    register,
    setValue,
    watch,
    formState: { errors },
    reset,
  } = useForm<OverrideFormValues>({
    resolver: zodResolver(overrideSchema),
    defaultValues: {
      studentId: '',
      sessionId: '',
      newStatus: 'present',
      reason: '',
    },
  });

  const selectedStudent = students.find((student) => student.id === watch('studentId'));
  const selectedSession = sessions.find((session) => session.id === watch('sessionId'));

  const onSubmit = () => setShowConfirm(true);

  const getApiErrorMessage = (error: unknown, fallback: string) => {
    if (axios.isAxiosError(error)) {
      const detail = error.response?.data as { detail?: unknown; message?: unknown } | undefined;
      if (typeof detail?.detail === 'string' && detail.detail) return detail.detail;
      if (typeof detail?.message === 'string' && detail.message) return detail.message;
    }
    if (error instanceof Error && error.message) return error.message;
    return fallback;
  };

  const confirmOverride = async () => {
    const payload = watch();
    const telemetryStudentId = toOpaqueId(payload.studentId);
    const telemetrySessionId = toOpaqueId(payload.sessionId);

    track('override.submitted', {
      studentId: telemetryStudentId ?? 'unknown',
      sessionId: telemetrySessionId ?? 'unknown',
    });

    try {
      await createOverride.mutateAsync({
        student_id: payload.studentId,
        session_id: payload.sessionId,
        status: payload.newStatus,
        reason: payload.reason,
      });

      await queryClient.invalidateQueries({ queryKey: OVERRIDE_HISTORY_QUERY_KEY });
      track('override.success');
      toast.success('Override recorded successfully');
      setShowConfirm(false);
      reset();
    } catch (error) {
      const message = getApiErrorMessage(error, 'Failed to save override.');
      toast.error(message);
    }
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Manual Attendance Override"
        subtitle="HOD/Admin authorized attendance state override tool"
      />

      <div className="flex items-center gap-2 p-3 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-600 dark:text-amber-400 font-mono text-xs">
        <AlertCircle className="w-4 h-4 shrink-0" />
        <span>HOD/Admin authorized overrides only. Every transaction is cryptographically logged for audit compliance.</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Form Column */}
        <div className="lg:col-span-7 space-y-6">
          <GlassCard className="p-6">
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <div>
                <label className="block text-slate-600 dark:text-slate-300 mb-1">SEARCH & SELECT STUDENT</label>
                <div className="relative mb-2">
                  <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search by student name or roll number..."
                    className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl py-2.5 pl-10 pr-4 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
                <Controller
                  name="studentId"
                  control={control}
                  render={({ field }) => (
                    <select {...field} className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl p-2.5 text-slate-900 dark:text-white cursor-pointer">
                      <option value="" className="bg-white dark:bg-slate-900">Select student from list</option>
                      {students.map((student) => (
                        <option key={student.id} value={student.id} className="bg-white dark:bg-slate-900">
                          {student.name ?? student.id} ({student.roll_number ?? student.id})
                        </option>
                      ))}
                    </select>
                  )}
                />
                {errors.studentId && <p className="text-rose-500 text-xs mt-1">{errors.studentId.message}</p>}
              </div>

              <div>
                <label className="block text-slate-600 dark:text-slate-300 mb-1">SELECT CLASSROOM SESSION</label>
                <Controller
                  name="sessionId"
                  control={control}
                  render={({ field }) => (
                    <select {...field} className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl p-2.5 text-slate-900 dark:text-white cursor-pointer">
                      <option value="" className="bg-white dark:bg-slate-900">Select session</option>
                      {sessions.map((session) => (
                        <option key={session.id} value={session.id} className="bg-white dark:bg-slate-900">
                          {(session.subject_name ?? session.subject_code ?? session.id) + ' - ' + (session.room_name ?? session.room_id)}
                        </option>
                      ))}
                    </select>
                  )}
                />
                {errors.sessionId && <p className="text-rose-500 text-xs mt-1">{errors.sessionId.message}</p>}
              </div>

              <div>
                <label className="block text-slate-600 dark:text-slate-300 mb-1">NEW OVERRIDE STATUS</label>
                <div className="flex gap-3">
                  {[
                    { value: 'present', icon: CheckCircle, label: 'Present' },
                    { value: 'absent', icon: XCircle, label: 'Absent' },
                  ].map((status) => {
                    const Icon = status.icon;
                    const selected = watch('newStatus') === status.value;
                    return (
                      <button
                        key={status.value}
                        type="button"
                        onClick={() => setValue('newStatus', status.value as 'present' | 'absent', { shouldValidate: true })}
                        className={`flex-1 py-3 rounded-xl border flex items-center justify-center gap-2 cursor-pointer font-sora font-semibold transition-all ${
                          selected
                            ? 'border-[#0ea5e9] bg-[#0ea5e9]/15 text-[#0ea5e9]'
                            : 'border-slate-300 dark:border-white/10 text-slate-600 dark:text-slate-300'
                        }`}
                      >
                        <Icon className="w-4 h-4" />
                        {status.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-slate-600 dark:text-slate-300 mb-1">JUSTIFICATION REASON</label>
                <textarea
                  {...register('reason')}
                  rows={3}
                  placeholder="Enter official reason for manual attendance override (min 10 chars)..."
                  className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl p-3 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
                {errors.reason && <p className="text-rose-500 text-xs mt-1">{errors.reason.message}</p>}
              </div>

              <button
                type="submit"
                disabled={createOverride.isPending}
                className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs cursor-pointer shadow-md disabled:opacity-50"
              >
                {createOverride.isPending ? 'Submitting...' : 'Review & Submit Override'}
              </button>
            </form>
          </GlassCard>
        </div>

        {/* History Column */}
        <div className="lg:col-span-5 space-y-6">
          <GlassCard className="p-6">
            <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              Recent Override Audit Ledger
            </h3>

            {historyQuery.isLoading && <p className="text-slate-500">Loading audit log...</p>}
            {historyQuery.error && <p className="text-rose-500">Failed to load override audit history.</p>}
            {!historyQuery.isLoading && !historyRows.length && <p className="text-slate-500">No override audit records found.</p>}

            {!!historyRows.length && (
              <div className="space-y-3">
                {historyRows.map((row) => (
                  <div key={row.id} className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-1">
                    <div className="flex items-center justify-between font-bold text-slate-900 dark:text-white">
                      <span>{row.student_name ?? row.student_id}</span>
                      <span className={`capitalize text-[11px] px-2 py-0.5 rounded-full ${row.status === 'present' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' : 'bg-rose-500/20 text-rose-500'}`}>
                        {row.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">Session: {row.session_id}</div>
                    <div className="text-[10px] text-slate-400 flex items-center gap-1">
                      <Clock className="w-3 h-3 text-[#0ea5e9]" />
                      {new Date(row.timestamp).toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>
      </div>

      {/* Confirmation Modal */}
      <Modal isOpen={showConfirm} onClose={() => setShowConfirm(false)} title="Confirm Manual Override">
        <div className="space-y-4 font-mono text-xs">
          <p className="text-slate-700 dark:text-slate-300 leading-relaxed">
            Apply override state to <strong className="text-[#0ea5e9]">{selectedStudent?.name ?? selectedStudent?.id ?? 'Student'}</strong> for session <strong className="text-[#6366f1]">{selectedSession?.subject_name ?? selectedSession?.id ?? 'Session'}</strong>?
          </p>
          <div className="flex justify-end gap-3 pt-2 font-sora">
            <button
              onClick={() => setShowConfirm(false)}
              className="px-4 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 cursor-pointer"
            >
              Cancel
            </button>
            <button
              onClick={confirmOverride}
              disabled={createOverride.isPending}
              className="px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold cursor-pointer shadow-md"
            >
              {createOverride.isPending ? 'Saving...' : 'Confirm Override'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
