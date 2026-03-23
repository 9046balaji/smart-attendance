import { useMemo, useState } from 'react';
import { format } from 'date-fns';
import { Calendar, Clock, Play, Plus, Square, Users } from 'lucide-react';
import toast from 'react-hot-toast';
import { useCreateSession, useEndSession, useSessions } from '@/hooks/useSessions';

type SessionFilter = 'all' | 'active' | 'ended' | 'scheduled';

export default function Sessions() {
  const [filter, setFilter] = useState<SessionFilter>('all');
  const [newRoomId, setNewRoomId] = useState('A101');
  const [newClassId, setNewClassId] = useState('AIML-Y2-A');
  const [newSubject, setNewSubject] = useState('Data Structures');

  const sessionsQuery = useSessions({});
  const createSession = useCreateSession();
  const endSession = useEndSession();

  const normalizedSessions = useMemo(
    () => {
      const sessions = sessionsQuery.data ?? [];
      return sessions.map((session) => {
        const endTime = session.end_time ? new Date(session.end_time) : null;
        const startTime = new Date(session.start_time);
        const status = endTime ? 'ended' : session.status === 'scheduled' ? 'scheduled' : 'active';
        return {
          ...session,
          startTime,
          endTime,
          status,
          displayTitle: session.subject_name ?? session.subject_code ?? session.id,
          displayRoom: session.room_name ?? session.room_id,
          attendanceCount: session.attendance_count ?? 0,
          totalStudents: session.total_students ?? 0,
        };
      });
    },
    [sessionsQuery.data]
  );

  const filteredSessions = normalizedSessions.filter((session) => filter === 'all' || session.status === filter);

  const handleCreateSession = async () => {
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
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white">Session Management</h1>
            <p className="text-slate-400 mt-1">Start and end live sessions from backend APIs.</p>
          </div>
        </div>

        <div className="bg-white/5 border border-white/10 rounded-2xl p-4 backdrop-blur-xl space-y-3">
          <h2 className="text-sm font-semibold text-slate-300">Start New Session</h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              value={newRoomId}
              onChange={(e) => setNewRoomId(e.target.value)}
              placeholder="Room ID"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <input
              value={newClassId}
              onChange={(e) => setNewClassId(e.target.value)}
              placeholder="Class ID"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <input
              value={newSubject}
              onChange={(e) => setNewSubject(e.target.value)}
              placeholder="Subject"
              className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm"
            />
            <button
              onClick={handleCreateSession}
              disabled={createSession.isPending}
              className="flex items-center justify-center rounded-lg bg-[#00d4ff] text-[#0a0f1e] font-semibold px-3 py-2 disabled:opacity-60"
            >
              <Plus className="w-4 h-4 mr-2" />
              {createSession.isPending ? 'Starting...' : 'Start'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(['all', 'active', 'ended', 'scheduled'] as SessionFilter[]).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-3 py-2 text-sm rounded-lg capitalize ${
                filter === f ? 'bg-white/15 text-white' : 'bg-white/5 text-slate-400 hover:bg-white/10'
              }`}
            >
              {f}
            </button>
          ))}
        </div>

        {sessionsQuery.isLoading && <div className="text-slate-300">Loading sessions...</div>}
        {sessionsQuery.error && (
          <div className="rounded-lg border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-300">
            Failed to load sessions.
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
          {filteredSessions.map((session) => (
            <div key={session.id} className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur-xl p-6 space-y-4">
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
                  <span>{format(session.startTime, 'dd MMM HH:mm')}</span>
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
                  className="w-full py-2 rounded-lg bg-[#ef4444]/15 text-[#ef4444] border border-[#ef4444]/30 font-semibold"
                >
                  <Square className="w-4 h-4 inline mr-2" />
                  {endSession.isPending ? 'Ending...' : 'End Session'}
                </button>
              )}

              {session.status === 'scheduled' && (
                <button
                  onClick={handleCreateSession}
                  disabled={createSession.isPending}
                  className="w-full py-2 rounded-lg bg-[#00d4ff]/15 text-[#00d4ff] border border-[#00d4ff]/30 font-semibold"
                >
                  <Play className="w-4 h-4 inline mr-2" />
                  {createSession.isPending ? 'Starting...' : 'Start Session'}
                </button>
              )}
            </div>
          ))}
        </div>

        {!sessionsQuery.isLoading && filteredSessions.length === 0 && (
          <div className="text-center py-16 bg-white/5 border border-white/10 rounded-2xl text-slate-400">
            No sessions found for the selected filter.
          </div>
        )}
      </div>
    </div>
  );
}
