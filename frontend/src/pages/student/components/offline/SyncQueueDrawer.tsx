import { useState, useEffect } from 'react';
import Modal from '@/components/ui/Modal';
import { Wifi, WifiOff, RefreshCw, CheckCircle2, Cloud, Clock } from 'lucide-react';
import toast from 'react-hot-toast';

export interface PendingSyncAction {
  id: string;
  type: 'attendance_log' | 'dispute_submission' | 'activity_upload';
  title: string;
  timestamp: string;
  payload: string;
}

const MOCK_PENDING_QUEUE: PendingSyncAction[] = [
  { id: 'q1', type: 'attendance_log', title: 'SCRFD Face Scan Log (LH-204)', timestamp: '10:16 AM Today', payload: 'Vector #402 embedding payload' },
  { id: 'q2', type: 'activity_upload', title: 'NSS Volunteer Certificate Upload', timestamp: 'Yesterday 04:30 PM', payload: 'Certificate_Scan_NSS.pdf (1.2MB)' },
];

export function OfflineBanner() {
  const [isOnline, setIsOnline] = useState(true);

  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  if (isOnline) return null;

  return (
    <div className="bg-amber-500 text-slate-950 px-4 py-2 text-xs font-mono font-bold flex items-center justify-center gap-2 shadow-md">
      <WifiOff className="w-4 h-4 animate-bounce" />
      <span>⚠️ You are offline. Viewing cached local data. Actions will queue for sync.</span>
    </div>
  );
}

interface SyncQueueDrawerProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function SyncQueueDrawer({ isOpen, onClose }: SyncQueueDrawerProps) {
  const [queue, setQueue] = useState<PendingSyncAction[]>(MOCK_PENDING_QUEUE);
  const [isSyncing, setIsSyncing] = useState(false);
  const [lastSyncTime, setLastSyncTime] = useState('2 minutes ago');

  const handleSyncNow = () => {
    setIsSyncing(true);
    setTimeout(() => {
      setQueue([]);
      setIsSyncing(false);
      setLastSyncTime('Just now');
      toast.success('Offline queue synced cleanly with VFSTR edge server!');
    }, 1500);
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Offline Data Sync Queue & Status">
      <div className="space-y-4 text-slate-900 dark:text-white font-mono text-xs">
        {/* Status Indicator */}
        <div className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]">
              <Wifi className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold font-sora">Network Status: Online</div>
              <div className="text-slate-500 text-[11px]">Last synced: {lastSyncTime}</div>
            </div>
          </div>

          <button
            type="button"
            disabled={queue.length === 0 || isSyncing}
            onClick={handleSyncNow}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-40 shadow-xs"
          >
            <RefreshCw className={`w-4 h-4 ${isSyncing ? 'animate-spin' : ''}`} />
            <span>Sync Now ({queue.length})</span>
          </button>
        </div>

        {/* Pending Actions List */}
        <div>
          <h4 className="font-sora font-semibold text-slate-700 dark:text-slate-300 mb-2">Pending Offline Actions</h4>

          {queue.length > 0 ? (
            <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
              {queue.map((item) => (
                <div key={item.id} className="p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex items-center justify-between">
                  <div>
                    <div className="font-bold text-slate-900 dark:text-white">{item.title}</div>
                    <div className="text-[11px] text-slate-500">{item.timestamp} • {item.payload}</div>
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] bg-amber-500/20 text-amber-500 border border-amber-500/30">
                    Pending
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-8 text-center text-slate-500 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10">
              <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
              All offline records are 100% synced with server.
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
