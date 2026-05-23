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
    <div className="min-h-screen bg-white text-black p-8 pb-20 font-sans" data-testid="override-page">
      <div className="max-w-5xl mx-auto space-y-8">
        <div>
          <h1 className="text-3xl font-bold font-sora text-black mb-2">Manual Attendance Override</h1>
          <p className="text-[#f59e0b] bg-[#f59e0b]/10 inline-flex px-3 py-1 rounded-full text-sm border border-[#f59e0b]/20">
            <AlertCircle className="w-4 h-4 mr-2" /> HOD/Admin authorized overrides only
          </p>
        </div>

        <div className="bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-8 max-w-2xl mx-auto shadow-2xl">
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-6">
            <div>
              <label className="text-sm text-slate-300 mb-2 block">Find Student</label>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by ID or name"
                  data-testid="override-student-search"
                  className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg py-3 pl-10 pr-4"
                />
              </div>
              <Controller
                name="studentId"
                control={control}
                render={({ field }) => (
                  <select {...field} data-testid="override-student-select" className="mt-3 w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg py-3 px-3">
                    <option value="">Select student</option>
                    {students.map((student) => (
                      <option key={student.id} value={student.id}>
                        {student.name ?? student.id} ({student.roll_number ?? student.id})
                      </option>
                    ))}
                  </select>
                )}
              />
              {errors.studentId && <p className="text-red-400 text-xs mt-1">{errors.studentId.message}</p>}
              {studentsQuery.isLoading && <p className="text-xs text-slate-400 mt-2">Loading students...</p>}
            </div>

            <div>
              <label className="text-sm text-slate-300 mb-2 block">Select Session</label>
              <Controller
                name="sessionId"
                control={control}
                render={({ field }) => (
                  <select {...field} data-testid="override-session-select" className="w-full bg-[#0a0f1e]/60 border border-white/10 rounded-lg py-3 px-3">
                    <option value="">Select session</option>
                    {sessions.map((session) => (
                      <option key={session.id} value={session.id}>
                        {(session.subject_name ?? session.subject_code ?? session.id) + ' - ' + (session.room_name ?? session.room_id)}
                      </option>
                    ))}
                  </select>
                )}
              />
              {errors.sessionId && <p className="text-red-400 text-xs mt-1">{errors.sessionId.message}</p>}
              {sessionsQuery.isLoading && <p className="text-xs text-slate-400 mt-2">Loading sessions...</p>}
            </div>

            <div>
              <label className="text-sm text-slate-300 mb-2 block">Override Status</label>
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
                      data-testid={`override-status-${status.value}`}
                      onClick={() => setValue('newStatus', status.value as 'present' | 'absent', { shouldValidate: true })}
                      className={`flex-1 py-3 rounded-lg border flex items-center justify-center gap-2 ${
                        selected ? 'border-cyan-400 bg-cyan-400/15 text-cyan-300' : 'border-white/10 text-slate-300'
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                      {status.label}
                    </button>
                  );
                })}
              </div>
              {errors.newStatus && <p className="text-red-400 text-xs mt-1">{errors.newStatus.message}</p>}
            </div>

            <div>
              <label className="text-sm text-slate-300 mb-2 block">Reason</label>
              <textarea
                {...register('reason')}
                placeholder="Enter reason for manual override"
                data-testid="override-reason-input"
                className="w-full min-h-[100px] bg-[#0a0f1e]/60 border border-white/10 rounded-lg p-3"
              />
              {errors.reason ? (
                <p className="text-red-400 text-xs mt-1">{errors.reason.message}</p>
              ) : (
                <p className="text-xs text-slate-500 mt-1">This action is audit logged.</p>
              )}
            </div>

            <button
              type="submit"
              disabled={createOverride.isPending}
              data-testid="override-submit-button"
              className="w-full bg-gradient-to-r from-[#00d4ff] to-[#7c3aed] hover:opacity-90 text-white font-bold py-3 rounded-lg disabled:opacity-50"
            >
              {createOverride.isPending ? 'Submitting...' : 'Review & Submit Override'}
            </button>
          </form>
        </div>

        <div className="bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6 shadow-xl overflow-hidden">
          <h3 className="text-lg font-bold font-sora mb-4">Recent Overrides</h3>
          {historyQuery.isLoading && <p className="text-slate-400">Loading override history...</p>}
          {historyQuery.error && <p className="text-red-300">Failed to load override history.</p>}
          {!historyQuery.isLoading && !historyRows.length && <p className="text-slate-400">No override records found.</p>}
          {!!historyRows.length && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-white/10 text-slate-400">
                    <th className="pb-2">Student</th>
                    <th className="pb-2">Session</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2">Time</th>
                  </tr>
                </thead>
                <tbody className="text-slate-700">
                  {historyRows.map((row) => (
                    <tr key={row.id} className="border-b border-white/5">
                      <td className="py-3">{row.student_name ?? row.student_id}</td>
                      <td className="py-3">{row.session_id}</td>
                      <td className="py-3 capitalize">{row.status}</td>
                      <td className="py-3">
                        <span className="inline-flex items-center text-slate-400">
                          <Clock className="w-3 h-3 mr-1" />
                          {new Date(row.timestamp).toLocaleString()}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {showConfirm && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6">
            <h2 className="text-lg font-semibold text-black">Confirm Override</h2>
            <p className="text-sm text-slate-600 mt-2">
              Apply override for <span className="text-black font-semibold">{selectedStudent?.name ?? selectedStudent?.id ?? 'student'}</span> in{' '}
              <span className="text-black font-semibold">{selectedSession?.subject_name ?? selectedSession?.subject_code ?? selectedSession?.id ?? 'session'}</span>?
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                onClick={() => setShowConfirm(false)}
                className="px-4 py-2 rounded-lg bg-white/10 text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={confirmOverride}
                disabled={createOverride.isPending}
                data-testid="override-confirm-button"
                className="px-4 py-2 rounded-lg bg-cyan-500 text-slate-900 font-semibold disabled:opacity-60"
              >
                {createOverride.isPending ? 'Saving...' : 'Confirm Override'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
