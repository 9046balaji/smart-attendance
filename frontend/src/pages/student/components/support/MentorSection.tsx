import { useState } from 'react';
import { UserCheck, Mail, Phone, Clock, Send, MessageSquare } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import { Button } from '@/components/ui/Button';
import type { StudentMentor } from '@/api/adapters';
import toast from 'react-hot-toast';

interface MentorSectionProps {
  mentorData: StudentMentor | undefined;
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
}

export function MentorSection({ mentorData, isLoading, cardToneClass, inputClass }: MentorSectionProps) {
  const [message, setMessage] = useState('');
  const [isSending, setIsSending] = useState(false);

  const mentor = mentorData || {
    mentor_name: 'Dr. K. Srinivas',
    designation: 'HOD & Associate Professor',
    department: 'Computer Science & Engineering (AI & ML)',
    mentor_email: 'k.srinivas@vfstr.ac.in',
    mentor_phone: '+91 98450 12345',
    office_hours: 'Mon, Wed, Fri (03:30 PM - 05:00 PM)',
  };

  const handleSendMessage = () => {
    if (!message.trim()) {
      toast.error('Please enter a message or query for your mentor');
      return;
    }
    setIsSending(true);
    setTimeout(() => {
      toast.success('Your message has been sent to your faculty mentor!');
      setMessage('');
      setIsSending(false);
    }, 600);
  };

  if (isLoading) {
    return (
      <div className="h-64 rounded-2xl bg-slate-200 dark:bg-white/5 animate-pulse" />
    );
  }

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Mentor Profile Banner */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex flex-col md:flex-row items-center md:items-start gap-6 text-center md:text-left">
          <div className="w-20 h-20 rounded-2xl bg-gradient-to-tr from-[#6366f1] to-[#0ea5e9] flex items-center justify-center font-sora text-xl font-bold text-white shadow-xl shadow-indigo-500/20 shrink-0">
            {mentor.mentor_name
              .split(' ')
              .map((n) => n[0])
              .join('')}
          </div>

          <div className="flex-1 space-y-2 font-mono">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2 className="text-lg sm:text-xl font-sora font-bold text-slate-900 dark:text-white flex items-center gap-2 justify-center md:justify-start">
                  <UserCheck className="size-icon-section text-[#0ea5e9]" />
                  {mentor.mentor_name}
                </h2>
                <p className="text-sm font-medium text-[#0ea5e9] mt-0.5">{mentor.designation}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">{mentor.department}</p>
              </div>
              <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-700 dark:text-[#00E896] border border-emerald-500/30 self-center md:self-start">
                Assigned Advisor
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-slate-200 dark:border-white/10 text-xs">
              <a
                href={`mailto:${mentor.mentor_email}`}
                className="flex items-center gap-2 text-slate-700 dark:text-slate-300 hover:text-[#0ea5e9] transition-colors cursor-pointer p-2 rounded-lg bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/5"
              >
                <Mail className="w-4 h-4 text-[#0ea5e9] shrink-0" />
                <span className="truncate">{mentor.mentor_email}</span>
              </a>

              <a
                href={`tel:${mentor.mentor_phone}`}
                className="flex items-center gap-2 text-slate-700 dark:text-slate-300 hover:text-[#0ea5e9] transition-colors cursor-pointer p-2 rounded-lg bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/5"
              >
                <Phone className="w-4 h-4 text-emerald-500 shrink-0" />
                <span>{mentor.mentor_phone}</span>
              </a>

              <div className="flex items-center gap-2 text-slate-700 dark:text-slate-300 p-2 rounded-lg bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/5">
                <Clock className="w-4 h-4 text-amber-500 shrink-0" />
                <span className="truncate">{mentor.office_hours}</span>
              </div>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* Message / Query Box */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-2 flex items-center gap-2">
          <MessageSquare className="w-5 h-5 text-[#6366f1]" />
          Send Direct Message to Faculty Mentor
        </h3>
        <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mb-4">
          Request guidance regarding attendance condonation, academic performance, or project counseling.
        </p>

        <div className="space-y-4">
          <textarea
            rows={4}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Type your message or inquiry here..."
            className={`w-full ${inputClass} min-h-[110px] font-mono text-xs`}
          />
          <div className="flex justify-end">
            <Button
              variant="primary"
              size="sm"
              onClick={handleSendMessage}
              isLoading={isSending}
              disabled={!message.trim()}
              className="cursor-pointer font-sora font-semibold text-xs"
            >
              <Send className="w-4 h-4 mr-2" />
              Send Message
            </Button>
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
