import { useState, useMemo } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import SectionAttendanceScanner, { AttendanceScanResult } from '@/components/camera/SectionAttendanceScanner';
import { ArrowLeft, Calendar, CheckCircle2, Clock } from 'lucide-react';
import PageHeader from '@/components/ui/PageHeader';
import { ENDPOINTS } from '@/api/endpoints';

export default function SectionAttendanceScannerPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const sectionParam = searchParams.get('section');

  const sectionId = useMemo(() => {
    return sectionParam || '';
  }, [sectionParam]);

  // Session can be provided via URL (?session=<uuid>) or auto-fetched from the active session.
  const sessionIdFromUrl = searchParams.get('session') || undefined;

  const { data: activeSessionData, isLoading: sessionLoading, isError: sessionError } = useQuery({
    queryKey: ['active-session', sectionId],
    queryFn: async () => {
      const response = await api.get(ENDPOINTS.SESSIONS.ACTIVE_FOR_SECTION(sectionId));
      return response.data as { session_id: string | null; active: boolean; subject?: string };
    },
    enabled: !!sectionId && !sessionIdFromUrl,
    refetchInterval: 30_000, // re-check every 30 s
  });

  const sessionId = sessionIdFromUrl ?? activeSessionData?.session_id ?? undefined;

  const [lastAttendance, setLastAttendance] = useState<AttendanceScanResult | null>(null);

  const handleAttendanceMarked = (result: AttendanceScanResult) => {
    setLastAttendance(result);
  };

  const goBack = () => {
    navigate(-1);
  };

  // No section parameter provided — show error instead of defaulting to wrong section
  if (!sectionParam) {
    return (
      <div className="min-h-screen bg-slate-50">
        <PageHeader
          title="Section Attendance Scanner"
          subtitle="Face recognition attendance for specific sections"
          actions={[
            <button
              key="back"
              type="button"
              onClick={goBack}
              className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm ring-1 ring-slate-200 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4" />
              Back
            </button>,
          ]}
        />
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <div className="rounded-xl border border-rose-300 bg-rose-50 px-6 py-8 text-center">
            <h2 className="text-lg font-bold text-rose-800 mb-2">No Section Selected</h2>
            <p className="text-sm text-rose-700">
              Navigate to this page from the Attendance page by selecting a section first, or provide a <code className="font-mono bg-rose-100 px-1 rounded">?section=</code> query parameter.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <PageHeader
        title="Section Attendance Scanner"
        subtitle="Face recognition attendance for specific sections"
        actions={[
          <button
            key="back"
            type="button"
            onClick={goBack}
            className="flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
            Back
          </button>,
        ]}
      />

      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {sessionLoading ? (
          <div className="mb-4 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-800">
            Checking for active session…
          </div>
        ) : sessionError ? (
          <div className="mb-4 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            Could not reach server to check session status. Please check your connection.
          </div>
        ) : !sessionId ? (
          <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            <strong>No active session found for this section.</strong> Attendance cannot be marked until a faculty member starts a session. If you just started one, the page will auto-refresh shortly.
          </div>
        ) : null}
        <SectionAttendanceScanner
          sectionId={sectionId}
          sessionId={sessionId}
          onAttendanceMarked={handleAttendanceMarked}
        />

        {/* Last Attendance Display */}
        {lastAttendance && (
          <div className="mt-6 rounded-2xl bg-white p-6 shadow-lg ring-1 ring-slate-200">
            <h3 className="text-lg font-bold text-slate-900">Last Attendance Marked</h3>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-6 w-6 text-emerald-500" />
                <div>
                  <p className="text-sm text-slate-500">Student</p>
                  <p className="font-semibold text-slate-900">{lastAttendance.student_name}</p>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <Clock className="h-6 w-6 text-cyan-500" />
                <div>
                  <p className="text-sm text-slate-500">Time</p>
                  <p className="font-semibold text-slate-900">
                    {new Date().toLocaleTimeString()}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <Calendar className="h-6 w-6 text-purple-500" />
                <div>
                  <p className="text-sm text-slate-500">Date</p>
                  <p className="font-semibold text-slate-900">
                    {new Date().toLocaleDateString()}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <div className="h-6 w-6 rounded-full bg-emerald-500 flex items-center justify-center text-white">
                  {lastAttendance.confidence ? (lastAttendance.confidence * 100).toFixed(0) : 0}%
                </div>
                <div>
                  <p className="text-sm text-slate-500">Confidence</p>
                  <p className="font-semibold text-slate-900">
                    {lastAttendance.confidence ? (lastAttendance.confidence * 100).toFixed(1) : 'N/A'}%
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
