import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import { motion } from 'framer-motion';
import { Bell, AlertTriangle, CheckCircle2, Calendar, Lock, Check } from 'lucide-react';
import toast from 'react-hot-toast';

export interface NotificationItem {
  id: string;
  type: 'warning' | 'attendance' | 'schedule' | 'security';
  title: string;
  message: string;
  timestamp: string;
  read: boolean;
  category: 'Warnings' | 'System' | 'Classes';
}

const MOCK_NOTIFICATIONS: NotificationItem[] = [
  {
    id: 'n1',
    type: 'warning',
    category: 'Warnings',
    title: 'Low Attendance Alert: NLP & LLMs (CS405)',
    message: 'Your current attendance in CS405 is 61.2% (below 75% minimum requirement). Attend 4 consecutive sessions to reach safe threshold.',
    timestamp: '10 minutes ago',
    read: false,
  },
  {
    id: 'n2',
    type: 'attendance',
    category: 'Classes',
    title: 'Attendance Marked Successfully',
    message: 'Face verified via SCRFD AdaFace node in LH-204 for CS402 (Computer Vision). Verified at 10:16 AM.',
    timestamp: '2 hours ago',
    read: false,
  },
  {
    id: 'n3',
    type: 'schedule',
    category: 'Classes',
    title: 'Class Rescheduled: Distributed Microservices',
    message: 'Lecture session CS404 rescheduled from 02:00 PM to 03:30 PM in Seminar Hall B.',
    timestamp: 'Yesterday at 04:30 PM',
    read: true,
  },
  {
    id: 'n4',
    type: 'security',
    category: 'System',
    title: 'Face Verification Audit Log',
    message: 'New MobileFaceNet feature embedding synced to edge node FAISS index #402.',
    timestamp: '2 days ago',
    read: true,
  },
];

export default function NotificationsPage() {
  const [notifications, setNotifications] = useState<NotificationItem[]>(MOCK_NOTIFICATIONS);
  const [filter, setFilter] = useState<'All' | 'Warnings' | 'System' | 'Classes'>('All');

  const filteredList = notifications.filter((n) => (filter === 'All' ? true : n.category === filter));

  const markAllRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
    toast.success('All notifications marked as read');
  };

  const getIcon = (type: NotificationItem['type']) => {
    switch (type) {
      case 'warning':
        return <AlertTriangle className="w-5 h-5 text-rose-500" />;
      case 'attendance':
        return <CheckCircle2 className="w-5 h-5 text-emerald-500" />;
      case 'schedule':
        return <Calendar className="w-5 h-5 text-amber-500" />;
      case 'security':
        return <Lock className="w-5 h-5 text-[#0ea5e9]" />;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <GlassCard className="p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-3 rounded-2xl bg-[#6366f1]/15 text-[#0ea5e9] border border-[#0ea5e9]/30 shadow-md">
              <Bell className="size-icon-section animate-bounce" />
            </div>
            <div>
              <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white">SmartClass Notifications</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">Real-time attendance warnings, timetable shifts, and verification alerts</p>
            </div>
          </div>

          <button
            type="button"
            onClick={markAllRead}
            className="flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 text-xs font-sora font-semibold text-slate-800 dark:text-slate-200 cursor-pointer transition-all self-start sm:self-auto"
          >
            <Check className="w-4 h-4 text-emerald-600 dark:text-[#00E896]" /> Mark All as Read
          </button>
        </div>

        {/* Filter Chips */}
        <div className="flex items-center gap-2 mt-6 pt-4 border-t border-slate-200 dark:border-white/10 overflow-x-auto scrollbar-hide">
          {(['All', 'Warnings', 'System', 'Classes'] as const).map((chip) => (
            <button
              key={chip}
              type="button"
              onClick={() => setFilter(chip)}
              className={`px-4 py-1.5 rounded-full text-xs font-sora font-semibold transition-all cursor-pointer whitespace-nowrap ${
                filter === chip
                  ? 'bg-[#6366f1] text-white shadow-md border border-[#0ea5e9]/40'
                  : 'bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-white/10 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {chip}
            </button>
          ))}
        </div>
      </GlassCard>

      {/* Notifications Timeline List */}
      <div className="space-y-4">
        {filteredList.map((item, idx) => (
          <motion.div
            key={item.id}
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: idx * 0.05 }}
          >
            <GlassCard
              className={`p-5 transition-all duration-300 ${
                !item.read ? 'border-l-4 border-l-[#0ea5e9] bg-slate-50 dark:bg-white/[0.07]' : 'opacity-85'
              }`}
            >
              <div className="flex items-start gap-4">
                <div className="p-2.5 rounded-xl bg-slate-100 dark:bg-slate-900/80 border border-slate-200 dark:border-white/10 shrink-0">
                  {getIcon(item.type)}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <h4 className="text-sm font-sora font-semibold text-slate-900 dark:text-white truncate">{item.title}</h4>
                    <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400 whitespace-nowrap">{item.timestamp}</span>
                  </div>

                  <p className="text-xs text-slate-600 dark:text-slate-300 font-mono leading-relaxed">{item.message}</p>
                </div>

                {!item.read && (
                  <span className="w-2.5 h-2.5 rounded-full bg-[#0ea5e9] shrink-0 mt-1.5 animate-pulse" />
                )}
              </div>
            </GlassCard>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
