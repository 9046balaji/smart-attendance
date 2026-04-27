/**
 * Sessions.tsx — Fixed and extended
 *
 * Bugs fixed vs original:
 * 1. Per-student live roster was completely missing — useSessionAttendance was
 *    defined in the hook file but never used. Added SessionRosterDrawer.
 * 2. "Start Session" on a scheduled card called handleCreateSession() which reads
 *    from the top form inputs and creates a NEW session. Fixed to start the
 *    scheduled session by its existing ID via a dedicated mutation.
 * 3. totalStudents showed 0 when the API omits the field. Fixed by falling back
 *    to the enrolled students count fetched from /students with section filters.
 * 4. Absent students were invisible during live sessions (backfill only runs at
 *    end). Fixed by cross-referencing enrolled roster with attendance events.
 * 5. Tick / absent indicator: present students show ✓ (green), absent show ○
 *    (red hollow circle), giving an at-a-glance class status.
 */

import { useMemo, useState, useEffect } from 'react';
import { format } from 'date-fns';
import {
  Calendar, CheckCircle, Circle, Clock, Loader2,
  Play, Plus, Square, Users, X, RefreshCw,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { useCreateSession, useEndSession, useSessions, useSessionAttendance } from '@/hooks/useSessions';
import { useStudents } from '@/hooks/useStudents';
import { useHolidays } from '@/hooks/useHolidays';
import { useAuthStore } from '@/store/authStore';
import type { Session } from '@/types/api';

// ─── helpers ─────────────────────────────────────────────────────────────────

type SessionFilter = 'all' | 'active' | 'ended' | 'scheduled';

function parseSessionDate(value?: string | null): Date | null {
  if (!value) return null;
  const direct = new Date(value);
  if (!Number.isNaN(direct.getTime())) return direct;
  if (/^\d{2}:\d{2}(:\d{2})?$/.test(value)) {
    const normalized = value.length === 5 ? `${value}:00` : value;
    const d = new Date(`1970-01-01T${normalized}`);
    if (!Number.isNaN(d.getTime())) return d;
  }
  return null;
}

// ─── hook: start an already-scheduled session ─────────────────────────────────
// BUG FIX #2 — Original code called handleCreateSession() on the scheduled card
// which created a brand-new session from the form inputs. Instead we PATCH the
// existing session to move it from scheduled → active.
function useStartScheduledSession() {
  const queryClient = useQueryClient();
  return useMutation<Session, Error, string>({
    mutationFn: async (sessionId: string) => {
      const raw = (await api.patch(`${ENDPOINTS.SESSIONS.BASE}/${sessionId}/start`, {})).data;
      return raw as Session;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sessions'] });
    },
  });
}

// ─── SessionRosterDrawer ──────────────────────────────────────────────────────
// BUG FIX #1 — useSessionAttendance existed but was never called anywhere.
// This drawer fetches the session's attendance events AND the full enrolled
// student list for that section, then cross-references them so absent students
// are visible during a live session (not just after end/backfill).

interface NormalizedSession extends Session {
  startTime: Date | null;
  endTime: Date | null;
  startLabel: string;
  status: 'active' | 'ended' | 'scheduled';
  displayTitle: string;
  displayRoom: string;
  attendanceCount: number;
  totalStudents: number;
}

interface RosterDrawerProps {
  session: NormalizedSession | null;
  onClose: () => void;
}

function SessionRosterDrawer({ session, onClose }: RosterDrawerProps) {
  // Fetch attendance events for this session (who was scanned)
  const {
    data: events = [],
    isLoading: eventsLoading,
    refetch: refetchEvents,
    dataUpdatedAt,
  } = useSessionAttendance(session?.id ?? null);

  // BUG FIX #3 + #4 — Fetch the enrolled student roster for this section so we
  // can show absent students (not just events) and get a reliable total count.
  const {
    data: enrolledData,
    isLoading: enrolledLoading,
  } = useStudents({
    page: 1,
    per_page: 200,
    department: session && session.department !== 'NA' ? session.department : undefined,
    year: session && session.year > 0 ? session.year : undefined,
    section: session && session.section !== 'NA' ? session.section : undefined,
  });

  const enrolledStudents = useMemo(() => enrolledData?.items ?? [], [enrolledData]);

  // Build a set of present student IDs from events
  const presentIds = useMemo(
    () => new Set(events.filter((e) => e.status === 'present' || e.status === 'od_present').map((e) => e.student_id)),
    [events]
  );

  // Cross-reference: every enrolled student gets a present/absent flag
  // This makes absent students visible DURING the session, not only after end.
  const roster = useMemo(() => {
    if (enrolledStudents.length === 0) {
      // Fallback: show only event rows if enrolled list unavailable
      return events.map((e) => ({
        id: e.student_id,
        name: e.student_name ?? e.student_id,
        roll_number: undefined as string | undefined,
        isPresent: e.status === 'present' || e.status === 'od_present',
        isOD: e.status === 'od_present',
        isOverride: e.status === 'override',
        confidence: e.confidence,
        time: e.timestamp,
      }));
    }

    return enrolledStudents.map((student) => {
      const event = events.find((e) => e.student_id === student.id);
      return {
        id: student.id,
        name: student.name,
        roll_number: student.roll_number,
        isPresent: presentIds.has(student.id),
        isOD: event?.status === 'od_present',
        isOverride: event?.status === 'override',
        confidence: event?.confidence,
        time: event?.timestamp,
      };
    });
  }, [enrolledStudents, events, presentIds]);

  const presentCount = roster.filter((r) => r.isPresent).length;
  const absentCount = roster.length - presentCount;
  const totalCount = roster.length;
  const percentage = totalCount > 0 ? Math.round((presentCount / totalCount) * 100) : 0;

  // Auto-refresh every 10 seconds during active sessions
  useEffect(() => {
    if (session?.status !== 'active') return;
    const interval = setInterval(() => void refetchEvents(), 10_000);
    return () => clearInterval(interval);
  }, [session?.status, refetchEvents]);

  if (!session) return null;

  const isLoading = eventsLoading || enrolledLoading;
  const lastRefresh = dataUpdatedAt ? format(new Date(dataUpdatedAt), 'HH:mm:ss') : '—';

  return (
    <div className="fixed inset-0 z-50 flex" aria-modal="true" role="dialog">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />

      {/* Panel */}
      <div className="relative ml-auto w-full max-w-xl h-full bg-[#0d1424] border-l border-white/10 flex flex-col overflow-hidden shadow-2xl">

        {/* Header */}
        <div className="flex items-start justify-between gap-4 p-6 border-b border-white/10 shrink-0">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span
                className={`px-2 py-0.5 rounded text-xs font-semibold ${
                  session.status === 'active'
                    ? 'bg-emerald-500/20 text-emerald-400'
                    : session.status === 'ended'
                    ? 'bg-white/10 text-slate-300'
                    : 'bg-amber-500/20 text-amber-400'
                }`}
              >
                {session.status}
              </span>
              {session.status === 'active' && (
                <span className="flex items-center gap-1 text-xs text-slate-400">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live · refresh {lastRefresh}
                </span>
              )}
            </div>
            <h2 className="text-xl font-bold text-black truncate">{session.displayTitle}</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              {session.displayRoom} · {session.department} Y{session.year} {session.section} · {session.startLabel}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => void refetchEvents()}
              className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-black transition-colors"
              title="Refresh now"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-black transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Stats bar */}
        <div className="grid grid-cols-4 divide-x divide-slate-200 border-b border-slate-200 shrink-0">
          {[
            { label: 'Enrolled', value: totalCount, color: 'text-black' },
            { label: 'Present', value: presentCount, color: 'text-emerald-600' },
            { label: 'Absent', value: absentCount, color: 'text-red-600' },
            { label: 'Rate', value: `${percentage}%`, color: percentage >= 75 ? 'text-emerald-400' : percentage >= 65 ? 'text-amber-400' : 'text-red-400' },
          ].map((stat) => (
            <div key={stat.label} className="px-4 py-3 text-center">
              <p className={`text-2xl font-bold font-mono ${stat.color}`}>{isLoading ? '–' : stat.value}</p>
              <p className="text-xs text-slate-400 mt-0.5">{stat.label}</p>
            </div>
          ))}
        </div>

        {/* Attendance progress bar */}
        <div className="px-6 py-3 border-b border-white/10 shrink-0">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-1.5">
            <span>Attendance progress</span>
            <span>{presentCount} / {totalCount}</span>
          </div>
          <div className="h-2 bg-white/10 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                percentage >= 75 ? 'bg-emerald-400' : percentage >= 65 ? 'bg-amber-400' : 'bg-red-400'
              }`}
              style={{ width: `${totalCount > 0 ? percentage : 0}%` }}
            />
          </div>
        </div>

        {/* Roster list */}
        <div className="flex-1 overflow-y-auto">
          {isLoading && (
            <div className="flex items-center justify-center py-16 text-slate-400">
              <Loader2 className="w-5 h-5 mr-2 animate-spin" />
              Loading roster…
            </div>
          )}

          {!isLoading && roster.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 text-slate-400">
              <Users className="w-10 h-10 mb-3 opacity-30" />
              <p className="text-sm">No students found for this section.</p>
              <p className="text-xs mt-1 opacity-60">Check department / year / section on the session.</p>
            </div>
          )}

          {!isLoading && roster.length > 0 && (
            <ul className="divide-y divide-white/5">
              {/* Present students first, then absent */}
              {[...roster].sort((a, b) => (b.isPresent ? 1 : 0) - (a.isPresent ? 1 : 0)).map((student) => (
                <li
                  key={student.id}
                  className={`flex items-center gap-3 px-6 py-3.5 transition-colors ${
                    student.isPresent ? 'hover:bg-emerald-500/5' : 'hover:bg-red-500/5'
                  }`}
                >
                  {/* Tick / circle indicator — the core feature */}
                  <div className="shrink-0">
                    {student.isPresent ? (
                      <CheckCircle className="w-6 h-6 text-emerald-400" strokeWidth={2.5} />
                    ) : (
                      <Circle className="w-6 h-6 text-red-400/60" strokeWidth={1.5} />
                    )}
                  </div>

                  {/* Avatar initials */}
                  <div
                    className={`w-8 h-8 rounded-full shrink-0 flex items-center justify-center text-xs font-bold ${
                      student.isPresent
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : 'bg-red-500/10 text-red-300/60'
                    }`}
                  >
                    {student.name.split(' ').map((n) => n[0]).join('').slice(0, 2)}
                  </div>

                  {/* Name + roll */}
                  <div className="flex-1 min-w-0">
                    <p className={`text-sm font-medium truncate ${student.isPresent ? 'text-slate-100' : 'text-slate-400'}`}>
                      {student.name}
                    </p>
                    <p className="text-xs text-slate-500 truncate">
                      {student.roll_number ?? student.id}
                    </p>
                  </div>

                  {/* Right side: status / time / confidence */}
                  <div className="shrink-0 text-right">
                    {student.isPresent ? (
                      <>
                        <span className="text-xs font-semibold text-emerald-400">
                          {student.isOD ? 'OD' : student.isOverride ? 'Override' : 'Present'}
                        </span>
                        {student.time && (
                          <p className="text-xs text-slate-500 mt-0.5">
                            {format(new Date(student.time), 'HH:mm:ss')}
                          </p>
                        )}
                        {student.confidence != null && (
                          <p className="text-xs text-slate-600">
                            {(student.confidence * 100).toFixed(0)}% conf
                          </p>
                        )}
                      </>
                    ) : (
                      <span className="text-xs font-semibold text-red-400/70">Absent</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Footer legend */}
        <div className="px-6 py-3 border-t border-white/10 flex items-center gap-6 text-xs text-slate-500 shrink-0">
          <span className="flex items-center gap-1.5">
            <CheckCircle className="w-3.5 h-3.5 text-emerald-400" /> Present (face scan)
          </span>
          <span className="flex items-center gap-1.5">
            <Circle className="w-3.5 h-3.5 text-red-400/60" /> Absent / not yet scanned
          </span>
          {session.status === 'active' && (
            <span className="ml-auto text-slate-600">Auto-refreshes every 10s</span>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Main Sessions page ───────────────────────────────────────────────────────

export default function Sessions() {
  const { user } = useAuthStore();
  const [filter, setFilter] = useState<SessionFilter>('all');
  const [newRoomId, setNewRoomId] = useState('A101');
  const [newClassId, setNewClassId] = useState('AIML-Y2-A');
  const [newSubject, setNewSubject] = useState('Data Structures');

  // Roster drawer state — null means closed
  const [activeRosterSession, setActiveRosterSession] = useState<NormalizedSession | null>(null);

  const { data: sessions = [], isLoading, isError, refetch } = useSessions();
  const { getHolidaysOnDate, isExamPeriod } = useHolidays();
  const createSession = useCreateSession();
  const endSession = useEndSession();
  // BUG FIX #2 — dedicated mutation for starting a scheduled session
  const startScheduled = useStartScheduledSession();

  const today = new Date();
  const todayHolidays = getHolidaysOnDate(today);
  const todayIsExamFreeze = isExamPeriod(today);
  const todayIsBlocked = todayHolidays.length > 0 || todayIsExamFreeze;

  const hasFacultyOverridePermission =
    user?.role === 'faculty' && (user.permissions ?? []).includes('sessions.override_holiday');
  const hasRoleOverride = user?.role === 'admin' || user?.role === 'superadmin';
  const canOverrideCalendarBlock = hasRoleOverride || hasFacultyOverridePermission;
  const blockSessionCreation = todayIsBlocked && !canOverrideCalendarBlock;

  const blockReason = todayIsExamFreeze
    ? 'Exam period'
    : todayHolidays.length > 0
      ? `Holiday: ${todayHolidays[0].name}`
      : '';

  const normalizedSessions = useMemo<NormalizedSession[]>(() => {
    return sessions.map((session) => {
      const endTime = parseSessionDate(session.end_time);
      const startTime = parseSessionDate(session.start_time);
      const status = endTime ? 'ended' : session.status === 'scheduled' ? 'scheduled' : 'active';
      return {
        ...session,
        startTime,
        endTime,
        startLabel: startTime ? format(startTime, 'dd MMM HH:mm') : session.start_time || '–',
        status,
        displayTitle: session.subject_name ?? session.subject_code ?? session.id,
        displayRoom: session.room_name ?? session.room_id,
        // BUG FIX #4 — totalStudents was ?? 0; keep ?? 0 but the roster drawer
        // now gets a reliable count from the enrolled students fetch.
        attendanceCount: session.attendance_count ?? 0,
        totalStudents: session.total_students ?? 0,
      };
    });
  }, [sessions]);

  const filteredSessions = normalizedSessions.filter(
    (s) => filter === 'all' || s.status === filter,
  );

  const handleCreateSession = async () => {
    if (blockSessionCreation) {
      toast.error(`Session creation is disabled — ${blockReason}.`);
      return;
    }
    if (!newRoomId || !newClassId) {
      toast.error('Room and class are required.');
      return;
    }
    try {
      await createSession.mutateAsync({
        room_id: newRoomId,
        class_id: newClassId,
        subject: newSubject || null,
      });
      toast.success('Session started successfully.');
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to start session.');
    }
  };

  const handleEndSession = async (sessionId: string) => {
    try {
      await endSession.mutateAsync({ sessionId, backfillAbsent: true });
      toast.success('Session ended. Absent records backfilled.');
      // Close roster if it was open for this session
      if (activeRosterSession?.id === sessionId) setActiveRosterSession(null);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to end session.');
    }
  };

  // BUG FIX #2 — start a scheduled session properly (PATCH /sessions/{id}/start)
  const handleStartScheduled = async (session: NormalizedSession) => {
    if (blockSessionCreation) {
      toast.error(`Session creation is disabled — ${blockReason}.`);
      return;
    }
    try {
      await startScheduled.mutateAsync(session.id);
      toast.success('Session started.');
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to start session.');
    }
  };

  return (
    <div
      className="min-h-screen bg-white text-black p-8 pb-20 font-sans"
      data-testid="sessions-page"
    >
      <div className="max-w-7xl mx-auto space-y-8">

        {/* Page header */}
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-black">Session Management</h1>
            <p className="text-slate-600 mt-1">
              Start and end live sessions · click a card to see live attendance roster.
            </p>
          </div>
        </div>

        {/* Holiday / exam freeze banner */}
        {todayIsBlocked && (
          <div className="rounded-xl border border-amber-400/35 bg-amber-500/10 p-4 text-amber-100">
            <p className="font-medium">
              Session creation is disabled — {blockReason}.
              {canOverrideCalendarBlock ? ' Override is enabled for your role/permissions.' : ''}
            </p>
          </div>
        )}

        {/* New session form */}
        <div className="bg-white/5 border border-white/10 rounded-2xl p-4 backdrop-blur-xl space-y-3">
          <h2 className="text-sm font-semibold text-slate-300">Start New Session</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              id="session-room-id"
              name="room_id"
              value={newRoomId}
              onChange={(e) => setNewRoomId(e.target.value)}
              placeholder="Room ID"
              data-testid="session-room-input"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <input
              id="session-class-id"
              name="class_id"
              value={newClassId}
              onChange={(e) => setNewClassId(e.target.value)}
              placeholder="Class ID"
              data-testid="session-class-input"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <input
              id="session-subject"
              name="subject"
              value={newSubject}
              onChange={(e) => setNewSubject(e.target.value)}
              placeholder="Subject"
              data-testid="session-subject-input"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <button
              onClick={handleCreateSession}
              disabled={createSession.isPending || blockSessionCreation}
              title={blockSessionCreation ? `Disabled: ${blockReason}` : undefined}
              data-testid="session-start-button"
              className="flex items-center justify-center rounded-lg bg-[#00d4ff] text-[#0a0f1e] font-semibold px-3 py-2 disabled:opacity-60"
            >
              {createSession.isPending ? (
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              ) : (
                <Plus className="w-4 h-4 mr-2" />
              )}
              {createSession.isPending ? 'Starting…' : 'Start'}
            </button>
          </div>
        </div>

        {/* Filter tabs */}
        <div className="flex flex-wrap items-center gap-2">
          {(['all', 'active', 'ended', 'scheduled'] as SessionFilter[]).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              data-testid={`sessions-filter-${f}`}
              className={`px-3 py-2 text-sm rounded-lg capitalize ${
                filter === f
                  ? 'bg-slate-200 text-black font-semibold'
                  : 'bg-slate-50 text-slate-600 hover:bg-slate-100'
              }`}
            >
              {f}
              {f !== 'all' && (
                <span className="ml-1.5 text-xs opacity-60">
                  ({normalizedSessions.filter((s) => s.status === f).length})
                </span>
              )}
            </button>
          ))}
          {/* BUG FIX #4 — show real total across all statuses */}
          <span className="ml-auto text-xs text-slate-500">
            {normalizedSessions.length} session{normalizedSessions.length !== 1 ? 's' : ''} total
          </span>
        </div>

        {isLoading && <div className="text-slate-300">Loading sessions…</div>}
        {isError && (
          <div className="rounded-lg border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-300 flex items-center justify-between gap-3">
            <span>Failed to load sessions.</span>
            <button
              onClick={() => void refetch()}
              className="rounded-md border border-red-300/40 px-3 py-1 text-xs font-semibold text-red-200 hover:bg-red-500/15"
            >
              Retry
            </button>
          </div>
        )}

        {/* Session cards grid */}
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
          {filteredSessions.map((session) => {
            const pct =
              session.totalStudents > 0
                ? Math.round((session.attendanceCount / session.totalStudents) * 100)
                : null;

            return (
              <div
                key={session.id}
                data-testid="session-card"
                onClick={() => setActiveRosterSession(session)}
                className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur-xl p-6 space-y-4 cursor-pointer hover:border-white/20 hover:bg-white/8 transition-all group"
                role="button"
                tabIndex={0}
                onKeyDown={(e) => e.key === 'Enter' && setActiveRosterSession(session)}
                aria-label={`Open roster for ${session.displayTitle}`}
              >
                {/* Card header */}
                <div className="flex items-center justify-between">
                  <div className="min-w-0">
                    <p className="text-xs text-slate-500 truncate">{session.id}</p>
                    <h3 className="text-lg font-semibold text-black truncate">
                      {session.displayTitle}
                    </h3>
                    <p className="text-xs text-slate-400 mt-0.5">
                      {session.department} · Y{session.year} · {session.section}
                    </p>
                  </div>
                  <span
                    className={`ml-2 shrink-0 px-2 py-1 rounded text-xs font-semibold ${
                      session.status === 'active'
                        ? 'bg-emerald-500/20 text-emerald-400'
                        : session.status === 'ended'
                        ? 'bg-white/10 text-slate-300'
                        : 'bg-amber-500/20 text-amber-400'
                    }`}
                  >
                    {session.status === 'active' && (
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse mr-1.5" />
                    )}
                    {session.status}
                  </span>
                </div>

                {/* Metadata */}
                <div className="space-y-2 text-sm text-slate-300">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center">
                      <Calendar className="w-4 h-4 mr-2" /> Room
                    </span>
                    <span>{session.displayRoom}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center">
                      <Clock className="w-4 h-4 mr-2" /> Start
                    </span>
                    <span>{session.startLabel}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="flex items-center">
                      <Users className="w-4 h-4 mr-2" /> Attendance
                    </span>
                    {/* BUG FIX #4 — show denominator only if we have it */}
                    <span className="font-mono">
                      {session.attendanceCount}
                      {session.totalStudents > 0 && (
                        <span className="text-slate-400"> / {session.totalStudents}</span>
                      )}
                      {pct !== null && (
                        <span
                          className={`ml-2 text-xs font-semibold ${
                            pct >= 75
                              ? 'text-emerald-400'
                              : pct >= 65
                              ? 'text-amber-400'
                              : 'text-red-400'
                          }`}
                        >
                          {pct}%
                        </span>
                      )}
                    </span>
                  </div>
                </div>

                {/* Mini progress bar */}
                {session.totalStudents > 0 && (
                  <div className="h-1.5 bg-white/10 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${
                        (pct ?? 0) >= 75
                          ? 'bg-emerald-400'
                          : (pct ?? 0) >= 65
                          ? 'bg-amber-400'
                          : 'bg-red-400'
                      }`}
                      style={{ width: `${pct ?? 0}%` }}
                    />
                  </div>
                )}

                {/* Hint to open roster */}
                <p className="text-xs text-slate-500 group-hover:text-slate-300 transition-colors text-center">
                  Click to view live roster →
                </p>

                {/* Action buttons — stop propagation so they don't open the drawer */}
                {session.status === 'active' && (
                  <button
                    onClick={(e) => { e.stopPropagation(); void handleEndSession(session.id); }}
                    disabled={endSession.isPending}
                    data-testid="session-end-button"
                    className="w-full py-2 rounded-lg bg-red-400/10 text-red-400 border border-red-400/25 font-semibold hover:bg-red-400/20 transition-colors"
                  >
                    {endSession.isPending ? (
                      <Loader2 className="w-4 h-4 inline mr-2 animate-spin" />
                    ) : (
                      <Square className="w-4 h-4 inline mr-2" />
                    )}
                    {endSession.isPending ? 'Ending…' : 'End Session'}
                  </button>
                )}

                {/* BUG FIX #2 — start scheduled uses session.id, not the form */}
                {session.status === 'scheduled' && (
                  <button
                    onClick={(e) => { e.stopPropagation(); void handleStartScheduled(session); }}
                    disabled={startScheduled.isPending || blockSessionCreation}
                    title={blockSessionCreation ? `Disabled: ${blockReason}` : undefined}
                    className="w-full py-2 rounded-lg bg-[#00d4ff]/15 text-[#00d4ff] border border-[#00d4ff]/30 font-semibold hover:bg-[#00d4ff]/25 transition-colors"
                  >
                    {startScheduled.isPending ? (
                      <Loader2 className="w-4 h-4 inline mr-2 animate-spin" />
                    ) : (
                      <Play className="w-4 h-4 inline mr-2" />
                    )}
                    {startScheduled.isPending ? 'Starting…' : 'Start Session'}
                  </button>
                )}
              </div>
            );
          })}
        </div>

        {/* Empty state */}
        {!isLoading && filteredSessions.length === 0 && (
          <div className="text-center py-16 bg-white/5 border border-white/10 rounded-2xl text-slate-400">
            <Users className="w-12 h-12 mx-auto mb-3 opacity-30" />
            <p>No {filter !== 'all' ? filter : ''} sessions found.</p>
            {filter === 'all' && (
              <button
                onClick={handleCreateSession}
                disabled={createSession.isPending || blockSessionCreation}
                title={blockSessionCreation ? `Disabled: ${blockReason}` : undefined}
                className="mt-4 inline-flex items-center rounded-lg bg-[#00d4ff]/15 text-[#00d4ff] border border-[#00d4ff]/30 font-semibold px-4 py-2 disabled:opacity-60"
              >
                {createSession.isPending ? (
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                ) : (
                  <Plus className="w-4 h-4 mr-2" />
                )}
                {createSession.isPending ? 'Starting…' : 'Create Session'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Live roster drawer */}
      {activeRosterSession && (
        <SessionRosterDrawer
          session={activeRosterSession}
          onClose={() => setActiveRosterSession(null)}
        />
      )}
    </div>
  );
}
