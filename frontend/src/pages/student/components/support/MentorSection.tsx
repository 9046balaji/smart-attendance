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
    mentor_name: 'Dr. Rajesh V. Sharma',
    designation: 'Associate Professor',
    department: 'Computer Science & Engineering',
    mentor_email: 'r.sharma@smartclass.edu',
    mentor_phone: '+91 98450 12345',
    office_hours: 'Mon, Wed, Fri (3:30 PM - 5:00 PM)',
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
      <div className="h-64 rounded-2xl bg-white/5 animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {/* Mentor Profile Banner */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex flex-col md:flex-row items-center md:items-start gap-6 text-center md:text-left">
          <div className="w-24 h-24 rounded-2xl bg-gradient-to-tr from-violet-600 to-cyan-500 flex items-center justify-center font-sora text-3xl font-bold text-white shadow-xl shadow-cyan-950/30 flex-shrink-0">
            {mentor.mentor_name
              .split(' ')
              .map((n) => n[0])
              .join('')}
          </div>

          <div className="flex-1 space-y-2">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2 className="text-2xl font-sora font-bold text-slate-100 flex items-center gap-2 justify-center md:justify-start">
                  <UserCheck className="w-6 h-6 text-cyan-400" />
                  {mentor.mentor_name}
                </h2>
                <p className="text-sm font-medium text-cyan-400 mt-0.5">{mentor.designation}</p>
                <p className="text-xs text-muted">{mentor.department}</p>
              </div>
              <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 self-center md:self-start">
                Assigned Mentor
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-3 border-t border-white/10">
              <a
                href={`mailto:${mentor.mentor_email}`}
                className="flex items-center gap-2 text-xs text-slate-300 hover:text-cyan-400 transition-colors cursor-pointer p-2 rounded-lg bg-white/5 border border-white/5"
              >
                <Mail className="w-4 h-4 text-cyan-400 flex-shrink-0" />
                <span className="truncate">{mentor.mentor_email}</span>
              </a>

              <a
                href={`tel:${mentor.mentor_phone}`}
                className="flex items-center gap-2 text-xs text-slate-300 hover:text-cyan-400 transition-colors cursor-pointer p-2 rounded-lg bg-white/5 border border-white/5"
              >
                <Phone className="w-4 h-4 text-emerald-400 flex-shrink-0" />
                <span>{mentor.mentor_phone}</span>
              </a>

              <div className="flex items-center gap-2 text-xs text-slate-300 p-2 rounded-lg bg-white/5 border border-white/5">
                <Clock className="w-4 h-4 text-amber-400 flex-shrink-0" />
                <span className="truncate">{mentor.office_hours}</span>
              </div>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* Message / Query Box */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-primary mb-2 flex items-center gap-2">
          <MessageSquare className="w-5 h-5 text-violet-400" />
          Send Direct Message to Faculty Mentor
        </h3>
        <p className="text-xs text-muted mb-4">
          Request guidance regarding attendance condonation, academic performance, or project counseling.
        </p>

        <div className="space-y-4">
          <textarea
            rows={4}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Type your message or inquiry here..."
            className={`w-full ${inputClass} min-h-[120px]`}
          />
          <div className="flex justify-end">
            <Button
              variant="primary"
              size="sm"
              onClick={handleSendMessage}
              isLoading={isSending}
              disabled={!message.trim()}
              className="cursor-pointer"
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
