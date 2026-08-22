/**
 * Sessions.tsx — Ultra-Premium Staff Session Management & Live Attendance Roster
 */

import { useMemo, useState, useEffect } from 'react';
import { format } from 'date-fns';
import {
  Calendar, CheckCircle, Circle, Clock, Loader2,
  Play, Plus, Square, Users, X, RefreshCw, UserCog, UserCheck,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { useCreateSession, useEndSession, useSessions, useSessionAttendance } from '@/hooks/useSessions';
import { useStudents } from '@/hooks/useStudents';
import { useHolidays } from '@/hooks/useHolidays';
import { useAuthStore } from '@/store/authStore';
import type { Session } from '@/types/api';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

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

// ─── SubstituteBadge ──────────────────────────────────────────────────────────

interface SubstituteBadgeProps {
  substituteName?: string | null;
  substituteId?: string | null;
  reason?: string | null;
}

function SubstituteBadge({ substituteName, substituteId, reason }: SubstituteBadgeProps) {
  if (!substituteId && !substituteName) return null;
  return (
    <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-purple-500/15 border border-purple-500/30 text-xs">
      <UserCheck className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400 shrink-0" />
      <div className="min-w-0">
        <p className="font-semibold text-purple-700 dark:text-purple-300 truncate">
          Sub: {substituteName ?? substituteId}
        </p>
        {reason && (
          <p className="text-[11px] text-purple-600/80 dark:text-purple-400/70 truncate">{reason}</p>
        )}
      </div>
    </div>
  );
}

// ─── SubstituteAssignmentModal ────────────────────────────────────────────────

interface SubstituteModalProps {
  session: NormalizedSession;
  faculties: Array<{ id: string; name: string }>;
  onClose: () => void;
  onAssigned: () => void;
}

const SUBSTITUTE_REASONS = [
  'Sick leave',
  'Conference / Workshop',
  'University duty',
  'Personal emergency',
  'Official deputation',
  'Other',
];

function SubstituteAssignmentModal({ session, faculties, onClose, onAssigned }: SubstituteModalProps) {
  const [selectedFacultyId, setSelectedFacultyId] = useState(session.substitute_faculty_id ?? '');
  const [reason, setReason] = useState(session.substitute_reason ?? SUBSTITUTE_REASONS[0]);
  const [customReason, setCustomReason] = useState('');
  const [notify, setNotify] = useState(true);
  const [saving, setSaving] = useState(false);

  const effectiveReason = reason === 'Other' ? customReason : reason;

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.patch(`${ENDPOINTS.SESSIONS.BASE}/${session.id}/substitute`, {
        substitute_faculty_id: selectedFacultyId || null,
        substitute_reason: selectedFacultyId ? effectiveReason : null,
        notify_substitute: notify && !!selectedFacultyId,
      });
      toast.success(
        selectedFacultyId
          ? `Substitute assigned${notify ? ' — notification sent' : ''}.`
          : 'Substitute cleared.'
      );
      onAssigned();
      onClose();
    } catch {
      toast.error('Failed to update substitute assignment.');
    } finally {
      setSaving(false);
    }
  };

  const selectedFacultyName = faculties.find((f) => f.id === selectedFacultyId)?.name;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" aria-modal="true" role="dialog">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />

      <div className="relative bg-white dark:bg-[#0d1424] border border-slate-200 dark:border-white/10 rounded-2xl shadow-2xl w-full max-w-md overflow-hidden text-slate-900 dark:text-white">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-white/10">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-purple-500/15 rounded-xl border border-purple-500/20">
              <UserCog className="w-5 h-5 text-purple-600 dark:text-purple-400" />
            </div>
            <div>
              <h2 className="font-sora font-semibold text-base">Assign Substitute Faculty</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{session.displayTitle} · {session.department} Y{session.year} {session.section}</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-6 py-5 space-y-4 font-mono text-xs">
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wide">Substitute Faculty</label>
            <select
              value={selectedFacultyId}
              onChange={(e) => setSelectedFacultyId(e.target.value)}
              className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-purple-500 cursor-pointer"
            >
              <option value="" className="bg-white dark:bg-slate-900">— Remove substitute —</option>
              {faculties.map((f) => (
                <option key={f.id} value={f.id} className="bg-white dark:bg-slate-900">{f.name}</option>
              ))}
            </select>
          </div>

          {selectedFacultyId && (
            <>
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wide">Reason for Substitution</label>
                <select
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-purple-500 cursor-pointer"
                >
                  {SUBSTITUTE_REASONS.map((r) => (
                    <option key={r} value={r} className="bg-white dark:bg-slate-900">{r}</option>
                  ))}
                </select>
              </div>

              {reason === 'Other' && (
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wide">Custom Reason</label>
                  <input
                    type="text"
                    value={customReason}
                    onChange={(e) => setCustomReason(e.target.value)}
                    placeholder="Describe the reason…"
                    className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-purple-500"
                  />
                </div>
              )}

              <label className="flex items-center gap-3 cursor-pointer">
                <div
                  onClick={() => setNotify((v) => !v)}
                  className={`w-10 h-6 rounded-full transition-colors flex items-center px-1 ${notify ? 'bg-purple-500' : 'bg-slate-300 dark:bg-slate-700'}`}
                >
                  <div className={`w-4 h-4 rounded-full bg-white shadow transition-transform ${notify ? 'translate-x-4' : 'translate-x-0'}`} />
                </div>
                <div>
                  <p className="text-xs font-bold text-slate-900 dark:text-white">Notify substitute</p>
                  <p className="text-[11px] text-slate-500">Send an alert to {selectedFacultyName ?? 'selected faculty'}</p>
                </div>
              </label>
            </>
          )}

          {session.substitute_faculty_id && (
            <div className="rounded-xl bg-purple-500/10 border border-purple-500/20 px-4 py-3">
              <p className="text-xs text-purple-600 dark:text-purple-300 font-semibold mb-0.5">Currently assigned</p>
              <p className="text-sm font-bold text-slate-900 dark:text-white">{session.substitute_faculty_name ?? session.substitute_faculty_id}</p>
              {session.substitute_reason && (
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{session.substitute_reason}</p>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-slate-200 dark:border-white/10">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-sora text-slate-700 dark:text-slate-300 cursor-pointer"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-purple-600 text-white font-sora font-semibold text-xs cursor-pointer shadow-md disabled:opacity-50"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}
            {saving ? 'Saving…' : selectedFacultyId ? 'Assign Substitute' : 'Clear Substitute'}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── SessionRosterDrawer ──────────────────────────────────────────────────────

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
  const {
    data: events = [],
    isLoading: eventsLoading,
    refetch: refetchEvents,
    dataUpdatedAt,
  } = useSessionAttendance(session?.id ?? null);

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

  const presentIds = useMemo(
    () => new Set(events.filter((e) => e.status === 'present' || e.status === 'od_present').map((e) => e.student_id)),
    [events]
  );

  const roster = useMemo(() => {
    if (enrolledStudents.length === 0) {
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
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />

      <div className="relative ml-auto w-full max-w-xl h-full bg-white dark:bg-[#0d1424] border-l border-slate-200 dark:border-white/10 flex flex-col overflow-hidden shadow-2xl text-slate-900 dark:text-white font-mono">

        {/* Header */}
        <div className="flex items-start justify-between gap-4 p-6 border-b border-slate-200 dark:border-white/10 shrink-0">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                  session.status === 'active'
                    ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]'
                    : session.status === 'ended'
                    ? 'bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-300'
                    : 'bg-amber-500/20 text-amber-500'
                }`}
              >
                {session.status}
              </span>
              {session.status === 'active' && (
                <span className="flex items-center gap-1 text-xs text-slate-500">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live • refreshed {lastRefresh}
                </span>
              )}
            </div>
            <h2 className="text-xl font-bold font-sora text-slate-900 dark:text-white truncate">{session.displayTitle}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {session.displayRoom} • {session.department} Y{session.year} {session.section} • {session.startLabel}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => void refetchEvents()}
              className="p-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer"
              title="Refresh now"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Stats bar */}
        <div className="grid grid-cols-4 divide-x divide-slate-200 dark:divide-white/10 border-b border-slate-200 dark:border-white/10 shrink-0">
          {[
            { label: 'Enrolled', value: totalCount, color: 'text-slate-900 dark:text-white' },
            { label: 'Present', value: presentCount, color: 'text-emerald-600 dark:text-[#00E896]' },
            { label: 'Absent', value: absentCount, color: 'text-rose-500' },
            { label: 'Rate', value: `${percentage}%`, color: percentage >= 75 ? 'text-emerald-500' : percentage >= 65 ? 'text-amber-500' : 'text-rose-500' },
          ].map((stat) => (
            <div key={stat.label} className="px-4 py-3 text-center">
              <p className={`text-xl font-extrabold font-sora ${stat.color}`}>{isLoading ? '–' : stat.value}</p>
              <p className="text-[10px] text-slate-500 uppercase mt-0.5">{stat.label}</p>
            </div>
          ))}
        </div>

        {/* Attendance progress bar */}
        <div className="px-6 py-3 border-b border-slate-200 dark:border-white/10 shrink-0 text-xs">
          <div className="flex items-center justify-between text-slate-500 mb-1.5">
            <span>Attendance progress</span>
            <span>{presentCount} / {totalCount}</span>
          </div>
          <div className="h-2 bg-slate-100 dark:bg-white/10 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                percentage >= 75 ? 'bg-emerald-500' : percentage >= 65 ? 'bg-amber-500' : 'bg-rose-500'
              }`}
              style={{ width: `${totalCount > 0 ? percentage : 0}%` }}
            />
          </div>
        </div>

        {/* Roster list */}
        <div className="flex-1 overflow-y-auto">
          {isLoading && (
            <div className="flex items-center justify-center py-16 text-slate-500 text-xs">
              <Loader2 className="w-5 h-5 mr-2 animate-spin text-[#0ea5e9]" />
              Loading student roster…
            </div>
          )}

          {!isLoading && roster.length === 0 && (
            <div className="flex flex-col items-center justify-center py-16 text-slate-500 text-xs">
              <Users className="w-10 h-10 mb-3 opacity-30" />
              <p className="text-sm">No students found for this section.</p>
              <p className="text-xs mt-1 opacity-60">Check department / year / section on the session.</p>
            </div>
          )}

          {!isLoading && roster.length > 0 && (
            <ul className="divide-y divide-slate-100 dark:divide-white/5 text-xs">
              {[...roster].sort((a, b) => (b.isPresent ? 1 : 0) - (a.isPresent ? 1 : 0)).map((student) => (
                <li
                  key={student.id}
                  className={`flex items-center gap-3 px-6 py-3.5 transition-colors ${
                    student.isPresent ? 'hover:bg-emerald-500/5' : 'hover:bg-rose-500/5'
                  }`}
                >
                  <div className="shrink-0">
                    {student.isPresent ? (
                      <CheckCircle className="w-5 h-5 text-emerald-500" strokeWidth={2.5} />
                    ) : (
                      <Circle className="w-5 h-5 text-rose-400/60" strokeWidth={1.5} />
                    )}
                  </div>

                  <div
                    className={`w-8 h-8 rounded-full shrink-0 flex items-center justify-center text-xs font-bold ${
                      student.isPresent
                        ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]'
                        : 'bg-rose-500/10 text-rose-500'
                    }`}
                  >
                    {student.name.split(' ').map((n) => n[0]).join('').slice(0, 2)}
                  </div>

                  <div className="flex-1 min-w-0">
                    <p className={`text-xs font-semibold truncate ${student.isPresent ? 'text-slate-900 dark:text-white' : 'text-slate-500 dark:text-slate-400'}`}>
                      {student.name}
                    </p>
                    <p className="text-[11px] text-slate-400 truncate">
                      {student.roll_number ?? student.id}
                    </p>
                  </div>

                  <div className="shrink-0 text-right">
                    {student.isPresent ? (
                      <>
                        <span className="text-xs font-bold text-emerald-600 dark:text-[#00E896]">
                          {student.isOD ? 'OD' : student.isOverride ? 'Override' : 'Present'}
                        </span>
                        {student.time && (
                          <p className="text-[11px] text-slate-500 mt-0.5">
                            {format(new Date(student.time), 'HH:mm:ss')}
                          </p>
                        )}
                        {student.confidence != null && (
                          <p className="text-[10px] text-slate-400">
                            {(student.confidence * 100).toFixed(0)}% conf
                          </p>
                        )}
                      </>
                    ) : (
                      <span className="text-xs font-semibold text-rose-500">Absent</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Footer legend */}
        <div className="px-6 py-3 border-t border-slate-200 dark:border-white/10 flex items-center gap-6 text-[11px] text-slate-500 shrink-0">
          <span className="flex items-center gap-1.5">
            <CheckCircle className="w-3.5 h-3.5 text-emerald-500" /> Present (face scan)
          </span>
          <span className="flex items-center gap-1.5">
            <Circle className="w-3.5 h-3.5 text-rose-400/60" /> Absent / not scanned
          </span>
          {session.status === 'active' && (
            <span className="ml-auto text-slate-400">Auto-refreshes every 10s</span>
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

  const [activeRosterSession, setActiveRosterSession] = useState<NormalizedSession | null>(null);
  const [substituteModalSession, setSubstituteModalSession] = useState<NormalizedSession | null>(null);

  const { data: sessions = [], isLoading, isError, refetch } = useSessions();
  const { getHolidaysOnDate, isExamPeriod } = useHolidays();
  const createSession = useCreateSession();
  const endSession = useEndSession();
  const startScheduled = useStartScheduledSession();

  const { data: faculties = [] } = useQuery<Array<{ id: string; name: string }>>({
    queryKey: ['faculties'],
    queryFn: async () => (await api.get(ENDPOINTS.FILTERS.FACULTY)).data,
    staleTime: 5 * 60 * 1000,
  });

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
        attendanceCount: session.attendance_count ?? 0,
        totalStudents: session.total_students ?? 0,
      };
    });
  }, [sessions]);

  const mySubstituteSessions = useMemo(
    () => normalizedSessions.filter((s) => s.substitute_faculty_id === user?.id),
    [normalizedSessions, user?.id]
  );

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
      if (activeRosterSession?.id === sessionId) setActiveRosterSession(null);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Failed to end session.');
    }
  };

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
    <div className="space-y-6 text-slate-900 dark:text-white">
      <PageHeader
        title="Session Management"
        subtitle="Start and end live sessions · click a card to view live attendance roster"
      />

      {/* ── 1. Hero Faculty & Session Command Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Play className="w-5 h-5 text-cyan-400 fill-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-indigo-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-400/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Live Edge Fleet Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  <Clock className="w-3 h-3 text-indigo-400" />
                  {format(new Date(), 'EEEE, dd MMM yyyy')}
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <CheckCircle className="w-3 h-3 text-emerald-500" />
                  SCRFD AdaFace Ready
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Live Classroom Session Operations
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Initiate automated attendance runs, view real-time biometric feeds, and assign verified faculty substitutions.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => void refetch()}
              className="p-3 rounded-2xl bg-white dark:bg-white/5 border border-slate-200 dark:border-white/15 text-slate-700 dark:text-white hover:bg-slate-100 dark:hover:bg-white/10 transition-all cursor-pointer shadow-sm group"
              title="Refresh Live Session States"
            >
              <RefreshCw className="w-5 h-5 text-cyan-400 group-hover:rotate-180 transition-transform duration-500" />
            </button>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Active Sessions Now
            </span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400">
              <Play className="w-4 h-4 fill-cyan-400" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {normalizedSessions.filter((s) => s.status === 'active').length}
            </span>
            <span className="text-xs font-mono font-bold text-emerald-500">Live Telemetry</span>
          </div>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Total Today's Schedule
            </span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400">
              <Calendar className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {normalizedSessions.length}
            </span>
            <span className="text-xs font-mono font-bold text-indigo-400">Slots Allocated</span>
          </div>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Biometric Attendance
            </span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400">
              <Users className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {normalizedSessions.reduce((acc, s) => acc + s.attendanceCount, 0)}
            </span>
            <span className="text-xs font-mono font-bold text-emerald-400">Verified Faces</span>
          </div>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">
              Substitutions
            </span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400">
              <UserCog className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">
              {normalizedSessions.filter((s) => Boolean(s.substitute_faculty_id)).length}
            </span>
            <span className="text-xs font-mono font-bold text-amber-500">Coverage Active</span>
          </div>
        </GlassCard>
      </div>

      {/* My Substitute Sessions section */}
      {mySubstituteSessions.length > 0 && (
        <div className="rounded-2xl border border-purple-500/30 bg-purple-500/10 p-5 space-y-3 font-mono text-xs shadow-md">
          <div className="flex items-center gap-2">
            <UserCheck className="w-4 h-4 text-purple-400" />
            <h2 className="text-sm font-semibold text-purple-300 font-sora">You are covering {mySubstituteSessions.length} session{mySubstituteSessions.length > 1 ? 's' : ''} as substitute</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {mySubstituteSessions.map((s) => (
              <div key={s.id} className="px-3 py-1.5 rounded-xl bg-purple-500/15 border border-purple-500/30 text-purple-300 font-mono flex items-center gap-2">
                <span className="font-bold">{s.displayTitle}</span>
                <span className="text-purple-400/80">• {s.department} Y{s.year} {s.section}</span>
                {s.substitute_reason && (
                  <span className="text-purple-400/60 font-medium">({s.substitute_reason})</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Holiday / exam freeze banner */}
      {todayIsBlocked && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs font-mono text-amber-500 shadow-sm flex items-center justify-between">
          <p className="font-medium flex items-center gap-2">
            <Clock className="w-4 h-4 text-amber-400 shrink-0" />
            <span>Session creation is disabled — {blockReason}.</span>
            {canOverrideCalendarBlock ? ' Override is enabled for your role/permissions.' : ''}
          </p>
        </div>
      )}

      {/* New session form */}
      <GlassCard className="p-6">
        <h2 className="text-sm font-sora font-bold text-slate-900 dark:text-white mb-4 flex items-center gap-2">
          <Plus className="w-4 h-4 text-cyan-400" /> Start Live Classroom Attendance Session
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 font-mono text-xs">
          <input
            id="session-room-id"
            name="room_id"
            value={newRoomId}
            onChange={(e) => setNewRoomId(e.target.value)}
            placeholder="Room ID (e.g. A101 / LAB-2)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <input
            id="session-class-id"
            name="class_id"
            value={newClassId}
            onChange={(e) => setNewClassId(e.target.value)}
            placeholder="Class ID (e.g. AIML-Y2-A)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <input
            id="session-subject"
            name="subject"
            value={newSubject}
            onChange={(e) => setNewSubject(e.target.value)}
            placeholder="Subject Name (e.g. Deep Learning)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <button
            onClick={handleCreateSession}
            disabled={createSession.isPending || blockSessionCreation}
            className="flex items-center justify-center rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold px-4 py-2.5 disabled:opacity-50 cursor-pointer shadow-md hover:scale-[1.02] active:scale-[0.98] transition-all"
          >
            {createSession.isPending ? (
              <Loader2 className="w-4 h-4 mr-2 animate-spin" />
            ) : (
              <Plus className="w-4 h-4 mr-2" />
            )}
            {createSession.isPending ? 'Starting…' : 'Start Session'}
          </button>
        </div>
      </GlassCard>

      {/* Filter tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10">
          {(['all', 'active', 'ended', 'scheduled'] as SessionFilter[]).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-4 py-2 text-xs font-sora capitalize transition-all cursor-pointer rounded-lg ${
                filter === f
                  ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-bold shadow-xs'
                  : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {f}
              {f !== 'all' && (
                <span className="ml-1 opacity-70 font-mono">
                  ({normalizedSessions.filter((s) => s.status === f).length})
                </span>
              )}
            </button>
          ))}
        </div>

        <span className="text-xs font-mono text-slate-500 dark:text-slate-400">
          {normalizedSessions.length} total scheduled sessions
        </span>
      </div>

      {isLoading && <div className="text-slate-500 font-mono text-xs">Loading sessions…</div>}
      {isError && (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs font-mono text-rose-500 flex items-center justify-between gap-3">
          <span>Failed to load sessions.</span>
          <button
            onClick={() => void refetch()}
            className="rounded-xl border border-rose-500/40 px-3 py-1 font-semibold hover:bg-rose-500/20 cursor-pointer font-sora"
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
            <GlassCard
              key={session.id}
              glow={session.status === 'active' ? 'cyan' : session.status === 'scheduled' ? 'amber' : 'none'}
              onClick={() => setActiveRosterSession(session)}
              className="p-6 space-y-4 cursor-pointer hover:-translate-y-1 transition-all group"
            >
              {/* Card header */}
              <div className="flex items-center justify-between">
                <div className="min-w-0">
                  <p className="text-[10px] font-mono text-slate-500 uppercase tracking-wide truncate">{session.id}</p>
                  <h3 className="text-base font-bold font-sora text-slate-900 dark:text-white truncate group-hover:text-cyan-400 transition-colors">
                    {session.displayTitle}
                  </h3>
                  <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
                    {session.department} • Y{session.year} • Sec {session.section}
                  </p>
                </div>
                <span
                  className={`ml-2 shrink-0 px-3 py-1 rounded-full text-[10px] font-bold font-mono uppercase ${
                    session.status === 'active'
                      ? 'bg-emerald-500/15 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30 shadow-xs'
                      : session.status === 'ended'
                      ? 'bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-300'
                      : 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30'
                  }`}
                >
                  {session.status === 'active' && (
                    <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse mr-1" />
                  )}
                  {session.status}
                </span>
              </div>

              {/* Metadata */}
              <div className="space-y-2 text-xs font-mono text-slate-600 dark:text-slate-300">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-500">
                    <Calendar className="w-3.5 h-3.5 text-[#0ea5e9]" /> Room
                  </span>
                  <span className="font-bold text-slate-900 dark:text-white">{session.displayRoom}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-500">
                    <Clock className="w-3.5 h-3.5 text-[#6366f1]" /> Start
                  </span>
                  <span>{session.startLabel}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-slate-500">
                    <Users className="w-3.5 h-3.5 text-emerald-500" /> Attendance
                  </span>
                  <span className="font-mono">
                    <strong className="text-slate-900 dark:text-white">{session.attendanceCount}</strong>
                    {session.totalStudents > 0 && (
                      <span className="text-slate-500"> / {session.totalStudents}</span>
                    )}
                    {pct !== null && (
                      <span
                        className={`ml-2 text-xs font-bold ${
                          pct >= 75
                            ? 'text-emerald-600 dark:text-[#00E896]'
                            : pct >= 65
                            ? 'text-amber-500'
                            : 'text-rose-500'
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
                <div className="h-1.5 bg-slate-100 dark:bg-white/10 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${
                      (pct ?? 0) >= 75
                        ? 'bg-emerald-500'
                        : (pct ?? 0) >= 65
                        ? 'bg-amber-500'
                        : 'bg-rose-500'
                    }`}
                    style={{ width: `${pct ?? 0}%` }}
                  />
                </div>
              )}

              {/* Substitute Faculty */}
              {(hasRoleOverride || user?.id === session.faculty_id) && (
                <div className="space-y-1.5 pt-1" onClick={(e) => e.stopPropagation()}>
                  <SubstituteBadge
                    substituteId={session.substitute_faculty_id}
                    substituteName={session.substitute_faculty_name}
                    reason={session.substitute_reason}
                  />
                  <button
                    onClick={(e) => { e.stopPropagation(); setSubstituteModalSession(session); }}
                    className="w-full flex items-center justify-center gap-1.5 py-2 rounded-xl bg-purple-500/10 border border-purple-500/20 text-xs font-sora font-semibold text-purple-600 dark:text-purple-400 hover:bg-purple-500/20 cursor-pointer transition-colors"
                  >
                    <UserCog className="w-3.5 h-3.5" />
                    {session.substitute_faculty_id ? 'Change Substitute' : 'Assign Substitute'}
                  </button>
                </div>
              )}

              {/* Hint to open roster */}
              <p className="text-[11px] font-mono text-slate-400 group-hover:text-cyan-400 transition-colors text-center font-medium">
                Click card to view live attendance roster →
              </p>

              {/* Action buttons */}
              {session.status === 'active' && (
                <button
                  onClick={(e) => { e.stopPropagation(); void handleEndSession(session.id); }}
                  disabled={endSession.isPending}
                  className="w-full py-2.5 rounded-xl bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30 font-sora font-semibold text-xs hover:bg-rose-500/25 cursor-pointer transition-all flex items-center justify-center gap-2 shadow-xs"
                >
                  {endSession.isPending ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Square className="w-4 h-4" />
                  )}
                  {endSession.isPending ? 'Ending…' : 'End Session'}
                </button>
              )}

              {session.status === 'scheduled' && (
                <button
                  onClick={(e) => { e.stopPropagation(); void handleStartScheduled(session); }}
                  disabled={startScheduled.isPending || blockSessionCreation}
                  className="w-full py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 text-white font-sora font-semibold text-xs hover:opacity-95 cursor-pointer transition-all flex items-center justify-center gap-2 shadow-md hover:scale-[1.02]"
                >
                  {startScheduled.isPending ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Play className="w-4 h-4 fill-white" />
                  )}
                  {startScheduled.isPending ? 'Starting…' : 'Start Scheduled Session'}
                </button>
              )}
            </GlassCard>
          );
        })}
      </div>

      {/* Empty state */}
      {!isLoading && filteredSessions.length === 0 && (
        <GlassCard className="text-center py-16">
          <Users className="w-12 h-12 mx-auto mb-3 opacity-30 text-slate-400" />
          <p className="text-sm font-mono text-slate-500">No {filter !== 'all' ? filter : ''} sessions found.</p>
        </GlassCard>
      )}

      {/* Live roster drawer */}
      {activeRosterSession && (
        <SessionRosterDrawer
          session={activeRosterSession}
          onClose={() => setActiveRosterSession(null)}
        />
      )}

      {/* Substitute assignment modal */}
      {substituteModalSession && (
        <SubstituteAssignmentModal
          session={substituteModalSession}
          faculties={faculties}
          onClose={() => setSubstituteModalSession(null)}
          onAssigned={() => void refetch()}
        />
      )}
    </div>
  );
}
