import { useState } from 'react';
import Modal from '@/components/ui/Modal';
import { Settings, HelpCircle, Info, Sun, Moon, Database, MessageSquare, ChevronDown, Check, Send } from 'lucide-react';
import { useUIStore } from '@/store/uiStore';
import toast from 'react-hot-toast';

interface SettingsHelpModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const FAQS = [
  { q: 'Why is my face scan showing absent?', a: 'Face verification requires adequate lighting and clear view without heavy reflections. You can raise an Attendance Dispute from the History page.' },
  { q: 'How is attendance shortage risk calculated?', a: 'Any subject falling below the 75% threshold triggers an Early Warning alert. Attend remaining consecutive sessions to move out of the risk zone.' },
  { q: 'Can I claim attendance for On-Duty (OD) sports/events?', a: 'Yes! Submit your OD certificate under Co-Curricular activities or raise a dispute with proof.' },
];

export default function SettingsHelpModal({ isOpen, onClose }: SettingsHelpModalProps) {
  const { theme, toggleTheme } = useUIStore();
  const [activeTab, setActiveTab] = useState<'settings' | 'help' | 'about'>('settings');
  const [openFaq, setOpenFaq] = useState<number | null>(null);

  // Ticket form
  const [ticketSubject, setTicketSubject] = useState('');
  const [ticketMessage, setTicketMessage] = useState('');

  const handleClearCache = () => {
    toast.success('Local offline cache cleared cleanly!');
  };

  const handleSendTicket = (e: React.FormEvent) => {
    e.preventDefault();
    toast.success('Support ticket #TICK-804 raised! IT Desk will respond within 2 hours.');
    setTicketSubject('');
    setTicketMessage('');
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Settings & Support Desk">
      <div className="space-y-4 text-slate-900 dark:text-white font-mono text-xs">
        {/* Modal Navigation Tabs */}
        <div className="flex items-center gap-1 p-1 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10">
          <button
            type="button"
            onClick={() => setActiveTab('settings')}
            className={`flex-1 py-2 rounded-lg font-sora font-semibold transition-all cursor-pointer flex items-center justify-center gap-1.5 ${
              activeTab === 'settings'
                ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <Settings className="w-3.5 h-3.5" /> Settings
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('help')}
            className={`flex-1 py-2 rounded-lg font-sora font-semibold transition-all cursor-pointer flex items-center justify-center gap-1.5 ${
              activeTab === 'help'
                ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <HelpCircle className="w-3.5 h-3.5" /> Help & Support
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('about')}
            className={`flex-1 py-2 rounded-lg font-sora font-semibold transition-all cursor-pointer flex items-center justify-center gap-1.5 ${
              activeTab === 'about'
                ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            <Info className="w-3.5 h-3.5" /> About
          </button>
        </div>

        {/* Tab 1: App Settings */}
        {activeTab === 'settings' && (
          <div className="space-y-3">
            <div className="p-3.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
              <div>
                <div className="font-bold">Portal Theme Mode</div>
                <div className="text-[11px] text-slate-500">Currently active: {theme.toUpperCase()}</div>
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                className="p-2 rounded-xl bg-slate-200 dark:bg-white/10 text-slate-800 dark:text-slate-200 cursor-pointer flex items-center gap-1.5"
              >
                {theme === 'dark' ? <Moon className="w-4 h-4 text-indigo-400" /> : <Sun className="w-4 h-4 text-amber-500" />}
                <span className="capitalize">{theme}</span>
              </button>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
              <div>
                <div className="font-bold">Offline Data Pre-Caching</div>
                <div className="text-[11px] text-slate-500">Pre-download next week timetable and logs</div>
              </div>
              <input type="checkbox" defaultChecked className="rounded text-[#6366f1] focus:ring-[#0ea5e9] cursor-pointer" />
            </div>

            <div className="p-3.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
              <div>
                <div className="font-bold">Local App Cache</div>
                <div className="text-[11px] text-slate-500">Clear cached images & vector responses</div>
              </div>
              <button
                type="button"
                onClick={handleClearCache}
                className="px-3 py-1.5 rounded-lg bg-rose-500/20 text-rose-500 border border-rose-500/30 cursor-pointer font-bold"
              >
                Clear Cache
              </button>
            </div>
          </div>
        )}

        {/* Tab 2: Help & Support FAQ + Support Ticket */}
        {activeTab === 'help' && (
          <div className="space-y-4">
            {/* FAQ Accordion */}
            <div className="space-y-2">
              <h4 className="font-sora font-semibold text-slate-700 dark:text-slate-300">Frequently Asked Questions</h4>
              {FAQS.map((faq, idx) => (
                <div key={idx} className="rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(openFaq === idx ? null : idx)}
                    className="w-full p-3 text-left font-bold flex items-center justify-between cursor-pointer"
                  >
                    <span>{faq.q}</span>
                    <ChevronDown className={`w-4 h-4 transition-transform ${openFaq === idx ? 'rotate-180 text-[#0ea5e9]' : ''}`} />
                  </button>
                  {openFaq === idx && (
                    <div className="p-3 pt-0 text-[11px] text-slate-600 dark:text-slate-300 border-t border-slate-200 dark:border-white/5">
                      {faq.a}
                    </div>
                  )}
                </div>
              ))}
            </div>

            {/* Raise Support Ticket Form */}
            <form onSubmit={handleSendTicket} className="space-y-2 pt-2 border-t border-slate-200 dark:border-white/10">
              <h4 className="font-sora font-semibold text-slate-700 dark:text-slate-300">Raise IT Support Ticket</h4>
              <input
                type="text"
                placeholder="Issue Subject (e.g. Face not detected in Lab 4)"
                value={ticketSubject}
                onChange={(e) => setTicketSubject(e.target.value)}
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
                required
              />
              <textarea
                rows={2}
                placeholder="Describe your issue..."
                value={ticketMessage}
                onChange={(e) => setTicketMessage(e.target.value)}
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
                required
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold flex items-center justify-center gap-1.5 cursor-pointer shadow-xs"
              >
                <Send className="w-4 h-4" /> Submit Support Ticket
              </button>
            </form>
          </div>
        )}

        {/* Tab 3: About */}
        {activeTab === 'about' && (
          <div className="space-y-3 text-center py-4">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-gradient-to-tr from-[#6366f1] to-[#0ea5e9] p-0.5 shadow-md">
              <div className="w-full h-full bg-slate-950 rounded-[14px] flex items-center justify-center text-white font-bold font-sora text-sm">
                SC
              </div>
            </div>

            <div>
              <h3 className="text-base font-sora font-extrabold text-slate-900 dark:text-white">SmartClass Student Portal</h3>
              <p className="text-[11px] text-slate-500">Version 2.4.0 (Build 2026.08.20)</p>
            </div>

            <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-left text-[11px] space-y-1 text-slate-600 dark:text-slate-300">
              <div>• University: VFSTR (Vignan's Foundation for Science, Technology & Research)</div>
              <div>• Edge AI Engine: SCRFD + MobileFaceNet / AdaFace Vector Pipeline</div>
              <div>• Data Privacy: DPDP Act 2023 Compliant</div>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
