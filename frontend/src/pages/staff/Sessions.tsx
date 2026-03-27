import { useMemo, useState } from 'react';
import { format } from 'date-fns';
import { Calendar, Clock, Loader2, Play, Plus, Square, Users } from 'lucide-react';
import toast from 'react-hot-toast';
import { useCreateSession, useEndSession, useSessions } from '@/hooks/useSessions';
import { useHolidays } from '@/hooks/useHolidays';
import { useAuthStore } from '@/store/authStore';

type SessionFilter = 'all' | 'active' | 'ended' | 'scheduled';

function parseSessionDate(value?: string | null): Date | null {
  if (!value) return null;

  const direct = new Date(value);
  if (!Number.isNaN(direct.getTime())) {
    return direct;
  }

  // Accept plain time strings like "08:30" from older API responses.
  if (/^\d{2}:\d{2}(:\d{2})?$/.test(value)) {
    const normalized = value.length === 5 ? `${value}:00` : value;
    const withAnchorDate = new Date(`1970-01-01T${normalized}`);
    if (!Number.isNaN(withAnchorDate.getTime())) {
      return withAnchorDate;
    }
  }

  return null;
}

export default function Sessions() {
  const { user } = useAuthStore();
  const [filter, setFilter] = useState<SessionFilter>('all');
  const [newRoomId, setNewRoomId] = useState('A101');
  const [newClassId, setNewClassId] = useState('AIML-Y2-A');
  const [newSubject, setNewSubject] = useState('Data Structures');

  const { data: sessions = [], isLoading, isError, refetch } = useSessions();
  const { getHolidaysOnDate, isExamPeriod } = useHolidays();
  const createSession = useCreateSession();
  const endSession = useEndSession();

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

  const normalizedSessions = useMemo(
    () => {
      return sessions.map((session) => {
        const endTime = parseSessionDate(session.end_time);
        const startTime = parseSessionDate(session.start_time);
        const status = endTime ? 'ended' : session.status === 'scheduled' ? 'scheduled' : 'active';
        return {
          ...session,
          startTime,
          endTime,
          startLabel: startTime ? format(startTime, 'dd MMM HH:mm') : session.start_time || '-',
          status,
          displayTitle: session.subject_name ?? session.subject_code ?? session.id,
          displayRoom: session.room_name ?? session.room_id,
          attendanceCount: session.attendance_count ?? 0,
          totalStudents: session.total_students ?? 0,
        };
      });
    },
    [sessions]
  );

  const filteredSessions = normalizedSessions.filter((session) => filter === 'all' || session.status === filter);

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
      const message = error instanceof Error ? error.message : 'Failed to start session.';
      toast.error(message);
    }
  };

  const handleEndSession = async (sessionId: string) => {
    try {
      await endSession.mutateAsync({ sessionId, backfillAbsent: true });
      toast.success('Session ended successfully.');
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to end session.';
      toast.error(message);
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans" data-testid="sessions-page">
      <div className="max-w-7xl mx-auto space-y-8">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white">Session Management</h1>
            <p className="text-slate-400 mt-1">Start and end live sessions from backend APIs.</p>
          </div>
        </div>

        {todayIsBlocked && (
          <div className="rounded-xl border border-amber-400/35 bg-amber-500/10 p-4 text-amber-100">
            <p className="font-medium">
              Session creation is disabled - {blockReason}.
              {canOverrideCalendarBlock ? ' Override is enabled for your role/permissions.' : ''}
            </p>
          </div>
        )}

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
              {createSession.isPending ? 'Starting...' : 'Start'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(['all', 'active', 'ended', 'scheduled'] as SessionFilter[]).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              data-testid={`sessions-filter-${f}`}
              className={`px-3 py-2 text-sm rounded-lg capitalize ${
                filter === f ? 'bg-white/15 text-white' : 'bg-white/5 text-slate-400 hover:bg-white/10'
              }`}
            >
              {f}
            </button>
          ))}
        </div>

        {isLoading && <div className="text-slate-300">Loading sessions...</div>}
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

        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
          {filteredSessions.map((session) => (
            <div key={session.id} data-testid="session-card" className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur-xl p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs text-slate-400">{session.id}</p>
                  <h3 className="text-lg font-semibold text-white">{session.displayTitle}</h3>
                </div>
                <span
                  className={`px-2 py-1 rounded text-xs font-semibold ${
                    session.status === 'active'
                      ? 'bg-[#10b981]/20 text-[#10b981]'
                      : session.status === 'ended'
                      ? 'bg-white/10 text-slate-300'
                      : 'bg-[#f59e0b]/20 text-[#f59e0b]'
                  }`}
                >
                  {session.status}
                </span>
              </div>

              <div className="space-y-2 text-sm text-slate-300">
                <div className="flex items-center justify-between">
                  <span className="flex items-center"><Calendar className="w-4 h-4 mr-2" /> Room</span>
                  <span>{session.displayRoom}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center"><Clock className="w-4 h-4 mr-2" /> Start</span>
                  <span>{session.startLabel}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center"><Users className="w-4 h-4 mr-2" /> Attendance</span>
                  <span>
                    {session.attendanceCount}
                    {session.totalStudents ? ` / ${session.totalStudents}` : ''}
                  </span>
                </div>
              </div>

              {session.status === 'active' && (
                <button
                  onClick={() => handleEndSession(session.id)}
                  disabled={endSession.isPending}
                  data-testid="session-end-button"
                  className="w-full py-2 rounded-lg bg-[#ef4444]/15 text-[#ef4444] border border-[#ef4444]/30 font-semibold"
                >
                  {endSession.isPending ? (
                    <Loader2 className="w-4 h-4 inline mr-2 animate-spin" />
                  ) : (
                    <Square className="w-4 h-4 inline mr-2" />
                  )}
                  {endSession.isPending ? 'Ending...' : 'End Session'}
                </button>
              )}

              {session.status === 'scheduled' && (
                <button
                  onClick={handleCreateSession}
                  disabled={createSession.isPending || blockSessionCreation}
                  title={blockSessionCreation ? `Disabled: ${blockReason}` : undefined}
                  className="w-full py-2 rounded-lg bg-[#00d4ff]/15 text-[#00d4ff] border border-[#00d4ff]/30 font-semibold"
                >
                  {createSession.isPending ? (
                    <Loader2 className="w-4 h-4 inline mr-2 animate-spin" />
                  ) : (
                    <Play className="w-4 h-4 inline mr-2" />
                  )}
                  {createSession.isPending ? 'Starting...' : 'Start Session'}
                </button>
              )}
            </div>
          ))}
        </div>

        {!isLoading && sessions.length === 0 && (
          <div className="text-center py-16 bg-white/5 border border-white/10 rounded-2xl text-slate-400">
            <p>No active sessions</p>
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
              {createSession.isPending ? 'Starting...' : 'Create Session'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
