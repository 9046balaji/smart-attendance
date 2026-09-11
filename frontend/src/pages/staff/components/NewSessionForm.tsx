import { Loader2, Plus } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';

/**
 * T7.2 — the "start a session" form, lifted out of Sessions.tsx.
 *
 * Sessions.tsx was 1,049 lines: the largest file in the app and the one most
 * often edited. This form was ~45 of them, reading and writing nine pieces of
 * the parent's state inline.
 *
 * The JSX is unchanged — a move, not a redesign. What changes is that the
 * form's inputs and outputs are now a signature you can read in one place,
 * instead of nine identifiers resolved from an 800-line enclosing scope.
 */

export interface NewSessionFormProps {
  roomId: string;
  onRoomIdChange: (value: string) => void;
  classId: string;
  onClassIdChange: (value: string) => void;
  subject: string;
  onSubjectChange: (value: string) => void;
  onSubmit: () => void;
  /** True while the create request is in flight. */
  isPending: boolean;
  /** True on a holiday or during exam freeze — creation is refused server-side too. */
  blocked: boolean;
}

export function NewSessionForm({
  roomId,
  onRoomIdChange,
  classId,
  onClassIdChange,
  subject,
  onSubjectChange,
  onSubmit,
  isPending,
  blocked,
}: NewSessionFormProps): JSX.Element {
  return (
      <GlassCard className="p-4">
        <h2 className="text-sm font-sora font-bold text-slate-900 dark:text-white mb-4 flex items-center gap-2">
          <Plus className="w-4 h-4 text-cyan-400" /> Start Live Classroom Attendance Session
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 font-mono text-xs">
          <input
            id="session-room-id"
            name="room_id"
            value={roomId}
            onChange={(e) => onRoomIdChange(e.target.value)}
            placeholder="Room ID (e.g. A101 / LAB-2)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <input
            id="session-class-id"
            name="class_id"
            value={classId}
            onChange={(e) => onClassIdChange(e.target.value)}
            placeholder="Class ID (e.g. AIML-Y2-A)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <input
            id="session-subject"
            name="subject"
            value={subject}
            onChange={(e) => onSubjectChange(e.target.value)}
            placeholder="Subject Name (e.g. Deep Learning)"
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3.5 py-2.5 text-slate-900 dark:text-white focus:outline-none focus:border-cyan-400 transition-colors"
          />
          <button
            onClick={onSubmit}
            disabled={isPending || blocked}
            className="flex items-center justify-center rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold px-4 py-2.5 disabled:opacity-50 cursor-pointer shadow-md hover:scale-[1.02] active:scale-[0.98] transition-all"
          >
            {isPending ? (
              <Loader2 className="w-4 h-4 mr-2 animate-spin" />
            ) : (
              <Plus className="w-4 h-4 mr-2" />
            )}
            {isPending ? 'Starting…' : 'Start Session'}
          </button>
        </div>
      </GlassCard>
  );
}

NewSessionForm.displayName = 'NewSessionForm';
export default NewSessionForm;
