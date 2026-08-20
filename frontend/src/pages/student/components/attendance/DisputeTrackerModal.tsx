import { useState } from 'react';
import Modal from '@/components/ui/Modal';
import { AlertCircle, CheckCircle2, XCircle, Clock, Upload, Send, MessageSquare } from 'lucide-react';
import toast from 'react-hot-toast';

export interface DisputeRecord {
  id: string;
  subject_code: string;
  subject_name: string;
  date: string;
  period: string;
  reason: string;
  status: 'pending' | 'accepted' | 'rejected';
  teacher_response?: string;
  submitted_at: string;
}

const MOCK_DISPUTES: DisputeRecord[] = [
  {
    id: 'disp-1',
    subject_code: 'CS405',
    subject_name: 'Natural Language Processing & LLMs',
    date: '2026-08-18',
    period: 'Period 1 (09:00 AM - 10:00 AM)',
    reason: 'Edge camera missed scan during late arrival due to campus bus delay',
    status: 'pending',
    submitted_at: '2026-08-18 10:30 AM',
  },
  {
    id: 'disp-2',
    subject_code: 'CS404',
    subject_name: 'Distributed Cloud Microservices',
    date: '2026-08-14',
    period: 'Period 4 (02:00 PM - 03:30 PM)',
    reason: 'Attended On-Duty (OD) Hackathon in Seminar Hall B',
    status: 'accepted',
    teacher_response: 'Verified OD certificate with Dean office. Attendance marked Present.',
    submitted_at: '2026-08-14 04:00 PM',
  },
  {
    id: 'disp-3',
    subject_code: 'CS401',
    subject_name: 'Deep Learning & Neural Networks',
    date: '2026-08-10',
    period: 'Period 2 (10:15 AM - 11:15 AM)',
    reason: 'Medical Leave submitted to HOD office',
    status: 'rejected',
    teacher_response: 'Medical certificate lacked physician stamp. Please resubmit at HOD desk.',
    submitted_at: '2026-08-10 11:45 AM',
  },
];

interface DisputeTrackerModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function DisputeTrackerModal({ isOpen, onClose }: DisputeTrackerModalProps) {
  const [activeTab, setActiveTab] = useState<'raise' | 'tracker'>('raise');
  const [disputes, setDisputes] = useState<DisputeRecord[]>(MOCK_DISPUTES);

  // Form State
  const [selectedSubject, setSelectedSubject] = useState('CS405');
  const [sessionDate, setSessionDate] = useState('2026-08-18');
  const [sessionPeriod, setSessionPeriod] = useState('Period 1 (09:00 AM - 10:00 AM)');
  const [reasonCategory, setReasonCategory] = useState('Face scanner missed detection');
  const [customReason, setCustomReason] = useState('');
  const [fileName, setFileName] = useState<string | null>(null);

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setFileName(e.target.files[0].name);
      toast.success(`Attached ${e.target.files[0].name}`);
    }
  };

  const handleSubmitDispute = (e: React.FormEvent) => {
    e.preventDefault();
    const newDispute: DisputeRecord = {
      id: `disp-${Date.now()}`,
      subject_code: selectedSubject,
      subject_name: selectedSubject === 'CS405' ? 'Natural Language Processing & LLMs' : 'Deep Learning',
      date: sessionDate,
      period: sessionPeriod,
      reason: `${reasonCategory}: ${customReason}`,
      status: 'pending',
      submitted_at: new Date().toLocaleString(),
    };

    setDisputes([newDispute, ...disputes]);
    toast.success('Dispute raised successfully! Sent to course faculty for review.');
    setActiveTab('tracker');
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Attendance Dispute Manager">
      <div className="space-y-4 text-slate-900 dark:text-white">
        {/* Navigation Tabs */}
        <div className="flex items-center gap-2 p-1 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10">
          <button
            type="button"
            onClick={() => setActiveTab('raise')}
            className={`flex-1 py-2 rounded-lg text-xs font-sora font-semibold transition-all cursor-pointer ${
              activeTab === 'raise'
                ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-md'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            ➕ Raise New Dispute
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('tracker')}
            className={`flex-1 py-2 rounded-lg text-xs font-sora font-semibold transition-all cursor-pointer ${
              activeTab === 'tracker'
                ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-md'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            📋 Dispute Status Tracker ({disputes.length})
          </button>
        </div>

        {/* Tab 1: Raise Dispute Form */}
        {activeTab === 'raise' && (
          <form onSubmit={handleSubmitDispute} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-mono text-slate-600 dark:text-slate-400 mb-1">SELECT SUBJECT</label>
                <select
                  value={selectedSubject}
                  onChange={(e) => setSelectedSubject(e.target.value)}
                  className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                >
                  <option value="CS405" className="bg-white dark:bg-slate-900">CS405 - NLP & LLMs</option>
                  <option value="CS401" className="bg-white dark:bg-slate-900">CS401 - Deep Learning</option>
                  <option value="CS402" className="bg-white dark:bg-slate-900">CS402 - Computer Vision</option>
                  <option value="CS404" className="bg-white dark:bg-slate-900">CS404 - Microservices</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-600 dark:text-slate-400 mb-1">SESSION DATE</label>
                <input
                  type="date"
                  value={sessionDate}
                  onChange={(e) => setSessionDate(e.target.value)}
                  className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-mono text-slate-600 dark:text-slate-400 mb-1">REASON CATEGORY</label>
              <select
                value={reasonCategory}
                onChange={(e) => setReasonCategory(e.target.value)}
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
              >
                <option value="Face scanner missed detection">Face scanner missed detection</option>
                <option value="On-Duty (OD) Participation">On-Duty (OD) Event / Sports</option>
                <option value="Medical Leave Approved">Medical Leave Approved</option>
                <option value="Edge Sensor Network Timeout">Edge Sensor Network Timeout</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-mono text-slate-600 dark:text-slate-400 mb-1">ADDITIONAL REASON DETAILS</label>
              <textarea
                rows={3}
                value={customReason}
                onChange={(e) => setCustomReason(e.target.value)}
                placeholder="Explain why your attendance was marked absent..."
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-mono text-slate-900 dark:text-white placeholder:text-slate-400 focus:outline-none focus:border-[#0ea5e9]"
                required
              />
            </div>

            {/* Proof Document Upload */}
            <div>
              <label className="block text-xs font-mono text-slate-600 dark:text-slate-400 mb-1">ATTACH PROOF (OPTIONAL PHOTO/PDF)</label>
              <label className="flex items-center justify-center gap-2 p-3 rounded-xl border-2 border-dashed border-slate-300 dark:border-white/15 bg-slate-100/50 dark:bg-white/[0.02] hover:bg-slate-200/50 dark:hover:bg-white/5 cursor-pointer text-xs font-mono text-slate-600 dark:text-slate-300">
                <Upload className="w-4 h-4 text-[#0ea5e9]" />
                <span>{fileName ? `Attached: ${fileName}` : 'Upload OD certificate or medical slip (Max 5MB)'}</span>
                <input type="file" onChange={handleFileUpload} className="hidden" accept="image/*,.pdf" />
              </label>
            </div>

            <button
              type="submit"
              className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs flex items-center justify-center gap-2 cursor-pointer shadow-md"
            >
              <Send className="w-4 h-4" /> Submit Dispute to Course Faculty
            </button>
          </form>
        )}

        {/* Tab 2: Dispute Tracker List */}
        {activeTab === 'tracker' && (
          <div className="space-y-3 max-h-[380px] overflow-y-auto pr-1">
            {disputes.map((disp) => (
              <div
                key={disp.id}
                className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-2 text-xs font-mono"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#0ea5e9]">{disp.subject_code} — {disp.date}</span>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold flex items-center gap-1 uppercase ${
                      disp.status === 'pending'
                        ? 'bg-amber-500/20 text-amber-500 border border-amber-500/30'
                        : disp.status === 'accepted'
                        ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30'
                        : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'
                    }`}
                  >
                    {disp.status === 'pending' && <Clock className="w-3 h-3" />}
                    {disp.status === 'accepted' && <CheckCircle2 className="w-3 h-3" />}
                    {disp.status === 'rejected' && <XCircle className="w-3 h-3" />}
                    {disp.status}
                  </span>
                </div>

                <div className="text-slate-800 dark:text-slate-200">{disp.reason}</div>

                {disp.teacher_response && (
                  <div className="p-2.5 rounded-xl bg-slate-200 dark:bg-slate-900/80 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300 text-[11px] flex items-start gap-2">
                    <MessageSquare className="w-4 h-4 text-indigo-500 shrink-0 mt-0.5" />
                    <div>
                      <strong className="text-indigo-600 dark:text-indigo-400">Teacher Response:</strong> {disp.teacher_response}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </Modal>
  );
}
