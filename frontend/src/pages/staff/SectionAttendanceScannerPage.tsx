import { useState, useMemo, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import SectionAttendanceScanner, { AttendanceScanResult } from '@/components/camera/SectionAttendanceScanner';
import {
  ArrowLeft, Calendar, CheckCircle2, Clock, WifiOff, QrCode,
  ClipboardList, CheckSquare, Square, Send, AlertTriangle, Loader2,
} from 'lucide-react';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import { ENDPOINTS } from '@/api/endpoints';
import { useStudents } from '@/hooks/useStudents';
import toast from 'react-hot-toast';

// ── QR Code helper (inline SVG, no extra dependency) ─────────────────────────

/**
 * Minimal inline QR code display component.
 * Shows the self-check-in URL as a scannable link + copy button.
 * (Full QR SVG rendering requires qrcode.react; for now we show the URL with a
 *  large monospace display so faculty can share it via screen or whiteboard.)
 */
function InlineQRDisplay({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error('Could not copy to clipboard.');
    }
  };

  return (
    <div className="flex flex-col items-center gap-4">
      {/* Visual placeholder mimicking a QR block */}
      <div className="w-52 h-52 rounded-2xl border-4 border-cyan-400/40 bg-[#0a0f1e] flex flex-col items-center justify-center gap-3 shadow-[0_0_40px_rgba(0,212,255,0.12)]">
        <QrCode className="w-16 h-16 text-cyan-400/70" strokeWidth={1.5} />
        <span className="text-xs text-slate-400 text-center px-3">
          Share this link with students or display on projector
        </span>
      </div>

      <div className="w-full max-w-sm">
        <p className="text-xs text-slate-400 mb-1">Self-check-in URL</p>
        <div className="flex gap-2">
          <input
            readOnly
            value={url}
            className="flex-1 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-xs font-mono text-cyan-300 truncate focus:outline-none focus:border-cyan-500/50"
          />
          <button
            onClick={handleCopy}
            className="shrink-0 px-3 py-2 bg-cyan-500/15 border border-cyan-500/30 rounded-lg text-xs font-semibold text-cyan-400 hover:bg-cyan-500/25 transition-colors"
          >
            {copied ? '✓ Copied' : 'Copy'}
          </button>
        </div>
        <p className="text-xs text-slate-500 mt-2">
          Students open this link on their phones to self-report attendance.
          Requires the backend self-check-in endpoint to be enabled.
        </p>
      </div>
    </div>
  );
}

// ── Manual Checklist Mode ─────────────────────────────────────────────────────

interface ManualChecklistProps {
  sectionId: string;
  sessionId: string | undefined;
  department?: string;
  year?: number;
  section?: string;
}

function ManualChecklist({ sessionId, department, year, section }: ManualChecklistProps) {
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const { data: enrolledData, isLoading } = useStudents({
    page: 1,
    per_page: 200,
    department: department ?? undefined,
    year: year ?? undefined,
    section: section ?? undefined,
  });

  const students = useMemo(() => enrolledData?.items ?? [], [enrolledData]);

  const toggleStudent = useCallback((id: string) => {
    setChecked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const toggleAll = () => {
    if (checked.size === students.length) {
      setChecked(new Set());
    } else {
      setChecked(new Set(students.map((s) => s.id)));
    }
  };

  const handleSubmit = async () => {
    if (!sessionId) {
      toast.error('No session ID available. Cannot submit attendance without a session.');
      return;
    }
    if (checked.size === 0) {
      toast.error('No students selected. Mark at least one student as present.');
      return;
    }

    setSubmitting(true);
    try {
      const payload = students.map((s) => ({
        student_id: s.id,
        status: checked.has(s.id) ? 'present' : 'absent',
        source: 'manual',
        override_reason: 'Edge-node offline — faculty manual checklist',
      }));

      await api.post(ENDPOINTS.ATTENDANCE.MARK_BULK, {
        session_id: sessionId,
        records: payload,
      });

      toast.success(`Attendance submitted: ${checked.size} present, ${students.length - checked.size} absent.`);
      setSubmitted(true);
    } catch {
      toast.error('Failed to submit attendance. Please retry.');
    } finally {
      setSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12 text-slate-400">
        <Loader2 className="w-5 h-5 mr-2 animate-spin" />
        Loading student roster…
      </div>
    );
  }

  if (students.length === 0) {
    return (
      <div className="text-center py-12 text-slate-400">
        <ClipboardList className="w-10 h-10 mx-auto mb-3 opacity-30" />
        <p className="text-sm">No students found for this section.</p>
        <p className="text-xs mt-1 opacity-60">Ensure department, year, and section are correctly set.</p>
      </div>
    );
  }

  if (submitted) {
    return (
      <div className="text-center py-12">
        <CheckCircle2 className="w-14 h-14 mx-auto mb-4 text-emerald-400" />
        <h3 className="text-lg font-semibold text-emerald-300 mb-1">Attendance Submitted</h3>
        <p className="text-sm text-slate-400">{checked.size} students marked present · {students.length - checked.size} absent</p>
        <button
          onClick={() => { setSubmitted(false); setChecked(new Set()); }}
          className="mt-4 px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-sm text-slate-300 hover:bg-white/10 transition-colors"
        >
          Submit Another Round
        </button>
      </div>
    );
  }

  const allChecked = checked.size === students.length;
  const someChecked = checked.size > 0 && !allChecked;

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={toggleAll}
            className="flex items-center gap-2 px-3 py-1.5 bg-white/5 border border-white/10 rounded-lg text-xs font-semibold text-slate-300 hover:bg-white/10 transition-colors"
          >
            {allChecked ? <CheckSquare className="w-4 h-4 text-emerald-400" /> : <Square className="w-4 h-4 text-slate-400" />}
            {allChecked ? 'Deselect All' : someChecked ? `${checked.size} selected` : 'Select All'}
          </button>
          <span className="text-xs text-slate-500">
            {checked.size} / {students.length} present
          </span>
        </div>
        <button
          onClick={handleSubmit}
          disabled={submitting}
          className="flex items-center gap-2 px-4 py-2 bg-emerald-500/20 border border-emerald-500/30 rounded-lg text-sm font-semibold text-emerald-400 hover:bg-emerald-500/30 disabled:opacity-50 transition-colors"
        >
          {submitting ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Send className="w-4 h-4" />
          )}
          {submitting ? 'Submitting…' : 'Submit Attendance'}
        </button>
      </div>

      {/* Student list */}
      <div className="rounded-xl border border-white/10 overflow-hidden max-h-[28rem] overflow-y-auto">
        <ul className="divide-y divide-white/5">
          {[...students]
            .sort((a, b) => (a.roll_number ?? a.name).localeCompare(b.roll_number ?? b.name))
            .map((student) => {
              const isPresent = checked.has(student.id);
              return (
                <li
                  key={student.id}
                  onClick={() => toggleStudent(student.id)}
                  className={`flex items-center gap-4 px-5 py-3.5 cursor-pointer transition-colors select-none ${
                    isPresent
                      ? 'bg-emerald-500/8 hover:bg-emerald-500/12'
                      : 'hover:bg-white/5'
                  }`}
                >
                  {isPresent ? (
                    <CheckSquare className="w-5 h-5 text-emerald-400 shrink-0" />
                  ) : (
                    <Square className="w-5 h-5 text-slate-600 shrink-0" />
                  )}
                  <div
                    className={`w-8 h-8 rounded-full shrink-0 flex items-center justify-center text-xs font-bold ${
                      isPresent ? 'bg-emerald-500/20 text-emerald-300' : 'bg-white/5 text-slate-400'
                    }`}
                  >
                    {student.name.split(' ').map((n) => n[0]).join('').slice(0, 2)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className={`text-sm font-medium truncate ${isPresent ? 'text-slate-100' : 'text-slate-400'}`}>
                      {student.name}
                    </p>
                    <p className="text-xs text-slate-500">{student.roll_number ?? student.id}</p>
                  </div>
                  <span className={`text-xs font-semibold shrink-0 ${isPresent ? 'text-emerald-400' : 'text-slate-600'}`}>
                    {isPresent ? 'Present' : 'Absent'}
                  </span>
                </li>
              );
            })}
        </ul>
      </div>

      {!sessionId && (
        <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 px-4 py-3 text-xs text-amber-300">
          <AlertTriangle className="w-3.5 h-3.5 inline mr-1.5 mb-0.5" />
          No session ID is available. Attendance submission requires an active session. Create a session first, or enter the session ID below.
        </div>
      )}
    </div>
  );
}

// ── Offline Fallback Panel ────────────────────────────────────────────────────

interface OfflineFallbackPanelProps {
  sectionId: string;
  sessionId: string | undefined;
  isForced?: boolean; // true when user manually activates fallback
  onDismiss?: () => void;
  department?: string;
  year?: number;
  section?: string;
}

type FallbackTab = 'qr' | 'checklist';

function OfflineFallbackPanel({
  sectionId,
  sessionId,
  isForced = false,
  onDismiss,
  department,
  year,
  section,
}: OfflineFallbackPanelProps) {
  const [tab, setTab] = useState<FallbackTab>('checklist');

  const selfCheckInUrl = sessionId
    ? `${window.location.origin}/student/self-checkin?session=${sessionId}&section=${sectionId}`
    : null;

  return (
    <div className="rounded-2xl border border-amber-500/30 bg-amber-500/5 overflow-hidden">
      {/* Banner */}
      <div className="flex items-start gap-3 px-6 py-4 border-b border-amber-500/20 bg-amber-500/8">
        <WifiOff className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-amber-300 text-sm">
            {isForced ? 'Manual Fallback Mode' : 'Edge-Node Offline — Fallback Mode Active'}
          </h3>
          <p className="text-xs text-amber-300/70 mt-0.5">
            {isForced
              ? 'You have activated manual attendance mode. Use QR or checklist to record attendance.'
              : 'No face-recognition scanner session is available. Use a fallback method below to record attendance for this class period.'}
          </p>
        </div>
        {onDismiss && (
          <button
            onClick={onDismiss}
            className="shrink-0 text-xs text-amber-400/60 hover:text-amber-300 transition-colors underline"
          >
            Dismiss
          </button>
        )}
      </div>

      {/* Tab bar */}
      <div className="flex border-b border-amber-500/20">
        {([
          { id: 'checklist' as FallbackTab, label: 'Manual Checklist', icon: ClipboardList },
          { id: 'qr' as FallbackTab, label: 'QR Self-Check-in', icon: QrCode },
        ] as const).map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`flex items-center gap-2 px-6 py-3 text-sm font-medium transition-colors border-r border-amber-500/10 last:border-r-0 ${
              tab === id
                ? 'bg-amber-500/15 text-amber-300'
                : 'text-amber-400/60 hover:text-amber-300 hover:bg-amber-500/8'
            }`}
          >
            <Icon className="w-4 h-4" />
            {label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="p-6">
        {tab === 'checklist' && (
          <ManualChecklist
            sectionId={sectionId}
            sessionId={sessionId}
            department={department}
            year={year}
            section={section}
          />
        )}
        {tab === 'qr' && (
          <div className="flex flex-col items-center gap-6">
            {selfCheckInUrl ? (
              <InlineQRDisplay url={selfCheckInUrl} />
            ) : (
              <div className="text-center py-8 text-amber-300/60">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-50" />
                <p className="text-sm">A session must be created before students can self-check-in.</p>
                <p className="text-xs mt-2 opacity-70">Start a session via Session Management, then return here.</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function SectionAttendanceScannerPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [fallbackForced, setFallbackForced] = useState(false);

  const sectionParam = searchParams.get('section');
  const sectionId = useMemo(() => sectionParam || '', [sectionParam]);

  // Session can be provided via URL (?session=<uuid>) or auto-fetched from the active session.
  const sessionIdFromUrl = searchParams.get('session') || undefined;

  const { data: activeSessionData, isLoading: sessionLoading, isError: sessionError } = useQuery({
    queryKey: ['active-session', sectionId],
    queryFn: async () => {
      const response = await api.get(ENDPOINTS.SESSIONS.ACTIVE_FOR_SECTION(sectionId));
      return response.data as {
        session_id: string | null;
        active: boolean;
        subject?: string;
        department?: string;
        year?: number;
        section?: string;
      };
    },
    enabled: !!sectionId && !sessionIdFromUrl,
    refetchInterval: 30_000,
  });

  const sessionId = sessionIdFromUrl ?? activeSessionData?.session_id ?? undefined;
  const hasActiveSession = !!sessionId;

  const [lastAttendance, setLastAttendance] = useState<AttendanceScanResult | null>(null);

  const handleAttendanceMarked = (result: AttendanceScanResult) => {
    setLastAttendance(result);
  };

  const goBack = () => { navigate(-1); };

  // No section parameter provided
  if (!sectionParam) {
    return (
      <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
        <PageHeader
          title="Section Attendance Scanner"
          subtitle="Face recognition attendance for specific sections"
          actions={[
            <button
              key="back"
              type="button"
              onClick={goBack}
              className="flex items-center gap-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer"
            >
              <ArrowLeft className="h-4 w-4 text-[#0ea5e9]" />
              Back
            </button>,
          ]}
        />
        <div className="mx-auto max-w-7xl">
          <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 px-6 py-8 text-center text-rose-500 font-mono text-xs">
            <h2 className="text-base font-bold font-sora mb-2">No Section Selected</h2>
            <p className="leading-relaxed">
              Navigate to this page from the Attendance page by selecting a section first, or provide a{' '}
              <code className="font-mono bg-rose-500/20 px-1.5 py-0.5 rounded text-rose-400">?section=</code> query parameter.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const showFallback = fallbackForced || (!sessionLoading && !hasActiveSession && !sessionError);

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Live Section Attendance Biometric Scanner"
        subtitle="Edge camera face recognition and offline QR checklist fallback console"
        actions={[
          !fallbackForced && (
            <button
              key="fallback"
              type="button"
              onClick={() => setFallbackForced(true)}
              title="Switch to manual fallback mode (QR or checklist)"
              className="flex items-center gap-2 rounded-xl bg-amber-500/15 border border-amber-500/30 px-4 py-2 text-xs font-sora font-semibold text-amber-500 hover:bg-amber-500/25 transition-all cursor-pointer shadow-xs"
            >
              <WifiOff className="h-4 w-4" />
              Manual Fallback
            </button>
          ),
          <button
            key="back"
            type="button"
            onClick={goBack}
            className="flex items-center gap-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-all"
          >
            <ArrowLeft className="h-4 w-4 text-cyan-400" />
            Back
          </button>,
        ].filter(Boolean)}
      />

      <div className="mx-auto max-w-7xl space-y-6">

        {/* Session status banners — only shown when NOT in forced fallback */}
        {!fallbackForced && (
          <>
            {sessionLoading && (
              <div className="rounded-2xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-xs font-mono text-cyan-400 flex items-center gap-2 shadow-xs">
                <Loader2 className="w-4 h-4 animate-spin shrink-0 text-cyan-400" />
                Connecting to edge biometric inference session…
              </div>
            )}
            {sessionError && (
              <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs font-mono text-rose-500">
                Could not reach server to check session status. Please check network connection.
              </div>
            )}
          </>
        )}

        {/* Offline Fallback Panel */}
        {showFallback && (
          <OfflineFallbackPanel
            sectionId={sectionId}
            sessionId={sessionId}
            isForced={fallbackForced}
            onDismiss={fallbackForced ? () => setFallbackForced(false) : undefined}
            department={activeSessionData?.department}
            year={activeSessionData?.year}
            section={activeSessionData?.section ?? sectionParam}
          />
        )}

        {/* Face-recognition scanner — only shown when session is active AND fallback NOT forced */}
        {!fallbackForced && (
          <>
            {!sessionLoading && sessionId && (
              <SectionAttendanceScanner
                sectionId={sectionId}
                sessionId={sessionId}
                onAttendanceMarked={handleAttendanceMarked}
              />
            )}

            {/* Last Attendance Display */}
            {lastAttendance && (
              <GlassCard glow="green" animate className="p-6">
                <div className="flex items-center justify-between mb-4 border-b border-slate-200 dark:border-white/10 pb-3">
                  <h3 className="text-base font-bold font-sora text-slate-900 dark:text-white flex items-center gap-2">
                    <CheckCircle2 className="w-5 h-5 text-emerald-500" /> Most Recent Biometric Recognition
                  </h3>
                  <span className="text-[10px] font-mono font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/30 px-3 py-1 rounded-full">
                    MATCH CONFIRMED
                  </span>
                </div>

                <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 font-mono text-xs">
                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-emerald-500/20 text-emerald-500 flex items-center justify-center font-sora font-extrabold text-sm">
                      {lastAttendance.student_name ? lastAttendance.student_name.slice(0, 2).toUpperCase() : 'ST'}
                    </div>
                    <div className="min-w-0">
                      <p className="text-[10px] text-slate-500 uppercase">Verified Student</p>
                      <p className="font-bold font-sora text-slate-900 dark:text-white truncate">{lastAttendance.student_name}</p>
                    </div>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center gap-3">
                    <Clock className="h-5 w-5 text-cyan-400 shrink-0" />
                    <div>
                      <p className="text-[10px] text-slate-500 uppercase">Capture Time</p>
                      <p className="font-bold text-slate-900 dark:text-white">{new Date().toLocaleTimeString()}</p>
                    </div>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center gap-3">
                    <Calendar className="h-5 w-5 text-indigo-400 shrink-0" />
                    <div>
                      <p className="text-[10px] text-slate-500 uppercase">Timestamp</p>
                      <p className="font-bold text-slate-900 dark:text-white">{new Date().toLocaleDateString()}</p>
                    </div>
                  </div>

                  <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center gap-3">
                    <div className="h-8 w-8 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-bold text-xs">
                      {lastAttendance.confidence ? (lastAttendance.confidence * 100).toFixed(0) : 0}%
                    </div>
                    <div>
                      <p className="text-[10px] text-slate-500 uppercase">AdaFace Confidence</p>
                      <p className="font-bold text-emerald-600 dark:text-[#00E896]">
                        {lastAttendance.confidence ? (lastAttendance.confidence * 100).toFixed(1) : 'N/A'}%
                      </p>
                    </div>
                  </div>
                </div>
              </GlassCard>
            )}
          </>
        )}
      </div>
    </div>
  );
}
