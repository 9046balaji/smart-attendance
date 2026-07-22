import React, { useState } from 'react';
import {
  Bot, Activity, Camera, Database, ShieldAlert, Cpu, RefreshCw, Upload, Play,
  Lock, Unlock, AlertTriangle, CheckCircle2, Download, History, Calendar as CalendarIcon,
  Loader2, Info, X,
} from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { agentApi } from '@/api/agentApi';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { toast } from 'react-hot-toast';
import { format, formatDistanceToNow } from 'date-fns';
import type { BackupHistoryItem, ScheduledBackupStatus, FaissLockStatus } from '@/types/api';

export default function AgentOps() {
  const [activeTab, setActiveTab] = useState<'health' | 'faiss' | 'photo' | 'backup'>('health');

  return (
    <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex items-center gap-3">
        <div className="p-2.5 bg-gradient-to-br from-indigo-500/20 to-purple-500/20 rounded-xl border border-indigo-500/20">
          <Bot className="w-6 h-6 text-indigo-400" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-100 tracking-tight">Agent Operations</h1>
          <p className="text-sm text-slate-400 mt-1">Manage AI agents, FAISS lifecycle, backup/restore, and system diagnostics.</p>
        </div>
      </div>

      <div className="flex space-x-1 bg-slate-900/50 p-1 rounded-lg border border-slate-800 w-fit flex-wrap gap-1">
        {[
          { id: 'health', label: 'Diagnostics', icon: Activity },
          { id: 'faiss', label: 'FAISS Lifecycle', icon: Database },
          { id: 'photo', label: 'Photo Quality Test', icon: Camera },
          { id: 'backup', label: 'Disaster Recovery', icon: ShieldAlert },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-2 rounded-md text-sm font-medium transition-all duration-200 ${
                isActive
                  ? 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl relative overflow-hidden">
        {/* Glow effect */}
        <div className="absolute top-0 right-0 -mr-20 -mt-20 w-64 h-64 bg-indigo-500/10 blur-3xl rounded-full pointer-events-none" />

        {activeTab === 'health' && <HealthTab />}
        {activeTab === 'faiss' && <FaissTab />}
        {activeTab === 'photo' && <PhotoQualityTab />}
        {activeTab === 'backup' && <BackupTab />}
      </div>
    </div>
  );
}

// ── Health Tab ─────────────────────────────────────────────────────────────────

function HealthTab() {
  const { data: healthData, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['detailedHealth'],
    queryFn: agentApi.getDetailedHealth,
  });

  const diagnoseMutation = useMutation({
    mutationFn: agentApi.diagnoseHealth,
    onSuccess: () => {
      toast.success('Agent health diagnosis completed.');
      refetch();
    },
  });

  const gpuMutation = useMutation({
    mutationFn: agentApi.diagnoseGpu,
    onSuccess: (data) => {
      toast.success('GPU diagnosis completed.');
      console.log('GPU Status:', data);
    },
  });

  return (
    <div className="space-y-6 relative z-10">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-200">System Diagnostics</h2>
          <p className="text-sm text-slate-400">Run detailed health checks across all components.</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => gpuMutation.mutate()}
            disabled={gpuMutation.isPending}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 font-medium text-sm transition-colors flex items-center gap-2"
          >
            <Cpu className="w-4 h-4" />
            {gpuMutation.isPending ? 'Checking...' : 'Check GPU'}
          </button>
          <button
            onClick={() => diagnoseMutation.mutate()}
            disabled={diagnoseMutation.isPending}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg font-medium text-sm transition-colors shadow-lg shadow-indigo-500/20 flex items-center gap-2"
          >
            <Play className="w-4 h-4" />
            {diagnoseMutation.isPending ? 'Running Agent...' : 'Agent Health Check'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {isLoading ? (
          <div className="col-span-4 text-center py-8 text-slate-400">Loading health data...</div>
        ) : healthData ? (
          <>
            <StatusCard title="Database" status={healthData.checks.database?.status} latency={healthData.checks.database?.latency_ms} />
            <StatusCard title="Redis" status={healthData.checks.redis?.status} latency={healthData.checks.redis?.latency_ms} />
            <StatusCard title="FAISS Index" status={healthData.checks.faiss_index?.status} detail={healthData.checks.faiss_index?.size_mb ? `${healthData.checks.faiss_index.size_mb} MB` : 'Missing'} />
            <StatusCard title="Edge Nodes" status={healthData.checks.edge_nodes?.status} detail={`${healthData.checks.edge_nodes?.active || 0} / ${healthData.checks.edge_nodes?.total || 0} Active`} />
          </>
        ) : null}
      </div>
      
      <div className="flex justify-end">
         <button onClick={() => refetch()} disabled={isRefetching} className="text-sm text-indigo-400 hover:text-indigo-300 flex items-center gap-1">
            <RefreshCw className={`w-3.5 h-3.5 ${isRefetching ? 'animate-spin' : ''}`} /> Refresh Details
         </button>
      </div>
    </div>
  );
}

function StatusCard({ title, status, latency, detail }: { title: string; status?: string; latency?: number; detail?: string }) {
  const isOk = status === 'ok';
  return (
    <div className="p-4 bg-slate-800/50 rounded-xl border border-slate-700/50">
      <h3 className="text-sm font-medium text-slate-400">{title}</h3>
      <div className="mt-2 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className={`w-2.5 h-2.5 rounded-full ${isOk ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.5)]' : 'bg-rose-500 shadow-[0_0_8px_rgba(244,63,94,0.5)]'}`} />
          <span className="text-slate-200 font-medium capitalize">{status || 'Unknown'}</span>
        </div>
        {(latency !== undefined || detail) && (
          <span className="text-xs text-slate-500 font-mono bg-slate-900 px-2 py-0.5 rounded">
            {detail || `${latency}ms`}
          </span>
        )}
      </div>
    </div>
  );
}

// ── FAISS Tab with Concurrency Lock ───────────────────────────────────────────

interface FaissConfirmModalProps {
  operation: string;
  onConfirm: () => void;
  onCancel: () => void;
  activeScanners: number;
}

function FaissConfirmModal({ operation, onConfirm, onCancel, activeScanners }: FaissConfirmModalProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center" aria-modal="true">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onCancel} />
      <div className="relative bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl w-full max-w-md mx-4 overflow-hidden">
        <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-700 bg-amber-500/8">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
          <div>
            <h2 className="font-semibold text-slate-100">Confirm FAISS {operation}</h2>
            <p className="text-xs text-slate-400 mt-0.5">This is a potentially disruptive operation</p>
          </div>
          <button onClick={onCancel} className="ml-auto p-1.5 rounded-lg hover:bg-white/10 text-slate-400 transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-6 py-5 space-y-4">
          {activeScanners > 0 && (
            <div className="rounded-lg bg-rose-500/10 border border-rose-500/25 px-4 py-3 flex items-start gap-3">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-semibold text-rose-300">
                  {activeScanners} active scanner session{activeScanners > 1 ? 's' : ''} detected
                </p>
                <p className="text-xs text-rose-400/80 mt-0.5">
                  Running {operation} while cameras are scanning may cause recognition failures or data corruption.
                  Consider scheduling this during off-hours.
                </p>
              </div>
            </div>
          )}

          <div className="rounded-lg bg-slate-800/50 border border-slate-700/50 px-4 py-3">
            <p className="text-sm text-slate-300">
              <strong className="text-amber-300">{operation}</strong> will acquire an exclusive lock on the FAISS index.
              All recognition scans will be paused until the operation completes.
            </p>
          </div>
        </div>

        <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-slate-700">
          <button
            onClick={onCancel}
            className="px-4 py-2 rounded-lg bg-slate-800 border border-slate-700 text-sm text-slate-300 hover:bg-slate-700 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="px-4 py-2 rounded-lg bg-amber-500/20 border border-amber-500/30 text-sm font-semibold text-amber-300 hover:bg-amber-500/30 transition-colors"
          >
            Proceed with {operation}
          </button>
        </div>
      </div>
    </div>
  );
}

function FaissTab() {
  const queryClient = useQueryClient();
  const [confirmOp, setConfirmOp] = useState<string | null>(null);
  const [pendingMutate, setPendingMutate] = useState<(() => void) | null>(null);

  // FAISS status
  const { data: statusData, isLoading, refetch } = useQuery({
    queryKey: ['faissStatus'],
    queryFn: agentApi.getFaissStatus,
  });

  // FAISS lock status (P1-2: concurrency lock polling)
  const { data: lockData } = useQuery<FaissLockStatus>({
    queryKey: ['faissLockStatus'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.FAISS.LOCK_STATUS);
        return res.data as FaissLockStatus;
      } catch {
        // Graceful degradation: endpoint may not exist yet
        return { is_locked: false, active_scanner_sessions: 0 };
      }
    },
    refetchInterval: 15_000, // poll every 15s
  });

  const lockStatus: FaissLockStatus = lockData ?? { is_locked: false, active_scanner_sessions: 0 };
  const activeScanners = lockStatus.active_scanner_sessions;

  const mutationOpts = {
    onSuccess: (data: any) => {
      toast.success(`Job Started: ${data.job_id}`);
      refetch();
      queryClient.invalidateQueries({ queryKey: ['faissLockStatus'] });
    },
  };

  const validateMutation = useMutation({ mutationFn: agentApi.validateFaiss, onSuccess: () => { toast.success('Validation complete.'); refetch(); } });
  const backupMutation = useMutation({ mutationFn: agentApi.backupFaiss, ...mutationOpts });
  const restoreMutation = useMutation({ mutationFn: () => agentApi.restoreFaiss(), ...mutationOpts });
  const rebuildMutation = useMutation({ mutationFn: agentApi.rebuildFaiss, ...mutationOpts });
  const compactMutation = useMutation({ mutationFn: agentApi.compactFaiss, ...mutationOpts });

  // Wrap destructive operations with confirmation modal
  const requireConfirm = (op: string, mutate: () => void) => {
    setConfirmOp(op);
    setPendingMutate(() => mutate);
  };

  const handleConfirm = () => {
    pendingMutate?.();
    setConfirmOp(null);
    setPendingMutate(null);
  };

  return (
    <div className="space-y-6 relative z-10">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-200">FAISS Lifecycle Management</h2>
          <p className="text-sm text-slate-400">Manage vector embeddings and index integrity.</p>
        </div>
      </div>

      {/* Lock status banner (P1-2) */}
      <div className={`rounded-xl border px-5 py-4 flex items-start gap-4 ${
        lockStatus.is_locked
          ? 'bg-rose-500/8 border-rose-500/25'
          : activeScanners > 0
            ? 'bg-amber-500/8 border-amber-500/25'
            : 'bg-emerald-500/8 border-emerald-500/20'
      }`}>
        <div className={`p-2 rounded-lg shrink-0 ${
          lockStatus.is_locked ? 'bg-rose-500/15' : activeScanners > 0 ? 'bg-amber-500/15' : 'bg-emerald-500/15'
        }`}>
          {lockStatus.is_locked ? (
            <Lock className="w-5 h-5 text-rose-400" />
          ) : activeScanners > 0 ? (
            <AlertTriangle className="w-5 h-5 text-amber-400" />
          ) : (
            <Unlock className="w-5 h-5 text-emerald-400" />
          )}
        </div>
        <div className="flex-1 min-w-0">
          <p className={`font-semibold text-sm ${
            lockStatus.is_locked ? 'text-rose-300' : activeScanners > 0 ? 'text-amber-300' : 'text-emerald-300'
          }`}>
            {lockStatus.is_locked
              ? `FAISS Index Locked — ${lockStatus.operation ?? 'Operation in progress'}`
              : activeScanners > 0
                ? `${activeScanners} active scanner session${activeScanners > 1 ? 's' : ''} — proceed with caution`
                : 'FAISS Index Available — safe for operations'}
          </p>
          <p className="text-xs text-slate-400 mt-0.5">
            {lockStatus.is_locked && lockStatus.locked_at
              ? `Locked since ${formatDistanceToNow(new Date(lockStatus.locked_at), { addSuffix: true })} by ${lockStatus.locked_by ?? 'system'}`
              : lockStatus.estimated_safe_window
                ? `Safe rebuild window: ${lockStatus.estimated_safe_window}`
                : activeScanners > 0
                  ? 'Rebuild/Compact will interrupt active recognition scans. Schedule during off-hours if possible.'
                  : 'No active scanners. All FAISS operations are safe to run.'}
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="text-center py-8 text-slate-400">Loading FAISS status...</div>
      ) : (
        <div className="p-4 bg-slate-800/50 rounded-xl border border-slate-700/50 font-mono text-sm text-slate-300">
          <pre>{JSON.stringify(statusData, null, 2)}</pre>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <FaissActionButton
          label="Validate"
          onClick={() => validateMutation.mutate()}
          isLoading={validateMutation.isPending}
          disabled={lockStatus.is_locked}
        />
        <FaissActionButton
          label="Backup"
          onClick={() => backupMutation.mutate()}
          isLoading={backupMutation.isPending}
          disabled={lockStatus.is_locked}
        />
        <FaissActionButton
          label="Restore"
          onClick={() => restoreMutation.mutate()}
          isLoading={restoreMutation.isPending}
          disabled={lockStatus.is_locked}
        />
        <FaissActionButton
          label="Rebuild"
          onClick={() => requireConfirm('Rebuild', () => rebuildMutation.mutate())}
          isLoading={rebuildMutation.isPending}
          disabled={lockStatus.is_locked}
          className="border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
          destructive
          activeScanners={activeScanners}
        />
        <FaissActionButton
          label="Compact"
          onClick={() => requireConfirm('Compact', () => compactMutation.mutate())}
          isLoading={compactMutation.isPending}
          disabled={lockStatus.is_locked}
          className="border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10"
          destructive
          activeScanners={activeScanners}
        />
      </div>

      {/* Confirmation modal */}
      {confirmOp && pendingMutate && (
        <FaissConfirmModal
          operation={confirmOp}
          activeScanners={activeScanners}
          onConfirm={handleConfirm}
          onCancel={() => { setConfirmOp(null); setPendingMutate(null); }}
        />
      )}
    </div>
  );
}

function FaissActionButton({
  label, onClick, isLoading, className = '', disabled = false, destructive = false, activeScanners = 0,
}: {
  label: string;
  onClick: () => void;
  isLoading: boolean;
  className?: string;
  disabled?: boolean;
  destructive?: boolean;
  activeScanners?: number;
}) {
  const hasWarning = destructive && activeScanners > 0;
  return (
    <button
      onClick={onClick}
      disabled={isLoading || disabled}
      title={disabled ? 'FAISS index is locked' : hasWarning ? `Warning: ${activeScanners} active scanner(s)` : undefined}
      className={`relative px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 font-medium text-sm transition-colors disabled:opacity-50 ${className}`}
    >
      {hasWarning && !isLoading && (
        <span className="absolute -top-1.5 -right-1.5 w-3.5 h-3.5 bg-amber-500 rounded-full border-2 border-slate-900" />
      )}
      {isLoading ? 'Wait...' : label}
    </button>
  );
}

// ── Photo Quality Tab ──────────────────────────────────────────────────────────

function PhotoQualityTab() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);

  const analyzeMutation = useMutation({
    mutationFn: agentApi.analyzePhotoQuality,
    onSuccess: () => {
      toast.success('Photo analyzed successfully.');
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selected = e.target.files[0];
      setFile(selected);
      setPreview(URL.createObjectURL(selected));
    }
  };

  const handleAnalyze = () => {
    if (file) {
      analyzeMutation.mutate(file);
    }
  };

  return (
    <div className="space-y-6 relative z-10 grid grid-cols-1 md:grid-cols-2 gap-8">
      <div>
        <div>
          <h2 className="text-lg font-semibold text-slate-200">Photo Quality Assessment</h2>
          <p className="text-sm text-slate-400 mb-6">Test the agent's photo validation pipeline.</p>
        </div>

        <div className="border-2 border-dashed border-slate-700 rounded-xl p-8 text-center bg-slate-800/30 hover:bg-slate-800/50 transition-colors">
          <input type="file" id="photo-upload" className="hidden" accept="image/*" onChange={handleFileChange} />
          <label htmlFor="photo-upload" className="cursor-pointer flex flex-col items-center">
            <div className="p-3 bg-slate-700 rounded-full mb-3">
              <Upload className="w-6 h-6 text-slate-300" />
            </div>
            <span className="text-sm font-medium text-slate-300">Click to upload photo</span>
            <span className="text-xs text-slate-500 mt-1">JPEG, PNG up to 5MB</span>
          </label>
        </div>

        <button
          onClick={handleAnalyze}
          disabled={!file || analyzeMutation.isPending}
          className="mt-4 w-full px-4 py-2.5 bg-indigo-600 disabled:bg-slate-700 hover:bg-indigo-500 text-white disabled:text-slate-400 rounded-lg font-medium text-sm transition-colors shadow-lg shadow-indigo-500/20 flex items-center justify-center gap-2"
        >
          {analyzeMutation.isPending ? <RefreshCw className="w-4 h-4 animate-spin" /> : <ShieldAlert className="w-4 h-4" />}
          {analyzeMutation.isPending ? 'Analyzing...' : 'Run Quality Checks'}
        </button>
      </div>

      <div className="bg-slate-800/50 rounded-xl border border-slate-700/50 p-4">
        {preview && (
          <div className="mb-4 aspect-square rounded-lg overflow-hidden bg-black/50 border border-slate-700 flex items-center justify-center">
            <img src={preview} alt="Preview" className="max-h-full max-w-full object-contain" />
          </div>
        )}
        
        {analyzeMutation.data ? (
          <div className="space-y-4">
             <div className="flex items-center justify-between pb-3 border-b border-slate-700/50">
               <span className="text-sm text-slate-400">Verdict</span>
               <span className={`px-2 py-1 rounded text-xs font-bold ${
                 analyzeMutation.data.verdict === 'ACCEPTED' ? 'bg-emerald-500/20 text-emerald-400' :
                 analyzeMutation.data.verdict === 'NEEDS IMPROVEMENT' ? 'bg-amber-500/20 text-amber-400' :
                 'bg-rose-500/20 text-rose-400'
               }`}>
                 {analyzeMutation.data.verdict}
               </span>
             </div>
             <div>
               <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-2">Feedback</h4>
               <p className="text-sm text-slate-300 whitespace-pre-wrap">{analyzeMutation.data.feedback}</p>
             </div>
             <div>
               <h4 className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-2">Metrics</h4>
               <pre className="text-xs text-slate-400 bg-slate-900 p-2 rounded overflow-x-auto">
                 {JSON.stringify(analyzeMutation.data.metrics, null, 2)}
               </pre>
             </div>
          </div>
        ) : (
          <div className="h-full flex items-center justify-center text-sm text-slate-500 text-center p-8">
            Upload an image and run checks to see the agent's analysis here.
          </div>
        )}
      </div>
    </div>
  );
}

// ── Backup Tab with History & Schedule ────────────────────────────────────────

function BackupTab() {
  const [restoring, setRestoring] = useState(false);
  const [restoredDetails, setRestoredDetails] = useState<any>(null);

  // Backup history (P0-4)
  const { data: historyData, isLoading: historyLoading, refetch: refetchHistory } = useQuery<BackupHistoryItem[]>({
    queryKey: ['backupHistory'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SYSTEM.BACKUP_HISTORY);
        return res.data as BackupHistoryItem[];
      } catch {
        return []; // graceful degradation
      }
    },
  });

  // Scheduled backup status (P0-4)
  const { data: scheduleData } = useQuery<ScheduledBackupStatus>({
    queryKey: ['backupSchedule'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.SYSTEM.BACKUP_SCHEDULE);
        return res.data as ScheduledBackupStatus;
      } catch {
        return { enabled: false };
      }
    },
  });

  const handleBackup = async () => {
    try {
      const response = await api.get(ENDPOINTS.SYSTEM.BACKUP, { responseType: 'blob' });
      const blob = new Blob([response.data], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `smartclass-db-backup-${new Date().toISOString().split('T')[0]}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast.success('Database backup JSON downloaded successfully!');
      setTimeout(() => refetchHistory(), 1500);
    } catch (err) {
      console.error(err);
      toast.error('Failed to export database backup');
    }
  };

  const handleRestore = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const proceed = window.confirm(
      'WARNING: Restoring the database backup will completely erase all current relational database tables (users, sessions, students, attendance, etc.) before restoring. Are you sure you want to proceed?'
    );
    if (!proceed) {
      e.target.value = '';
      return;
    }

    setRestoring(true);
    setRestoredDetails(null);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await api.post(ENDPOINTS.SYSTEM.RESTORE, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      toast.success('Database restoration complete!');
      setRestoredDetails(response.data.counts);
      refetchHistory();
    } catch (err) {
      console.error(err);
      toast.error('Database restoration failed. Check file format.');
    } finally {
      setRestoring(false);
      e.target.value = '';
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
  };

  return (
    <div className="space-y-6 relative z-10">
      <div>
        <h2 className="text-lg font-semibold text-slate-200">Disaster Recovery (Relational DB)</h2>
        <p className="text-sm text-slate-400">Export or restore the complete relational database state (users, students, subjects, rooms, sessions, attendance records, condonations, and ODs).</p>
      </div>

      {/* Scheduled backup status banner */}
      {scheduleData && (
        <div className={`rounded-xl border px-5 py-4 flex items-center gap-4 ${
          scheduleData.enabled ? 'bg-emerald-500/8 border-emerald-500/20' : 'bg-slate-800/50 border-slate-700/50'
        }`}>
          <div className={`p-2 rounded-lg shrink-0 ${scheduleData.enabled ? 'bg-emerald-500/15' : 'bg-slate-700/50'}`}>
            <CalendarIcon className={`w-5 h-5 ${scheduleData.enabled ? 'text-emerald-400' : 'text-slate-400'}`} />
          </div>
          <div className="flex-1">
            <p className={`font-semibold text-sm ${scheduleData.enabled ? 'text-emerald-300' : 'text-slate-400'}`}>
              {scheduleData.enabled ? 'Scheduled Backups Active' : 'Scheduled Backups Disabled'}
            </p>
            <p className="text-xs text-slate-500 mt-0.5">
              {scheduleData.enabled && scheduleData.next_run_at
                ? `Next backup: ${formatDistanceToNow(new Date(scheduleData.next_run_at), { addSuffix: true })} (${scheduleData.cron_expression})`
                : scheduleData.enabled
                  ? `Schedule: ${scheduleData.cron_expression ?? 'configured'}`
                  : 'Enable automatic backups in the backend configuration.'}
              {scheduleData.last_run_at && (
                <span className="ml-2 text-slate-600">· Last run: {formatDistanceToNow(new Date(scheduleData.last_run_at), { addSuffix: true })}</span>
              )}
            </p>
          </div>
          {scheduleData.last_run_status && (
            <span className={`shrink-0 px-2.5 py-1 rounded-full text-xs font-semibold ${
              scheduleData.last_run_status === 'success'
                ? 'bg-emerald-500/20 text-emerald-400'
                : 'bg-rose-500/20 text-rose-400'
            }`}>
              Last: {scheduleData.last_run_status}
            </span>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Backup Card */}
        <div className="p-6 bg-slate-800/50 rounded-xl border border-slate-700/50 space-y-4">
          <h3 className="font-semibold text-slate-200">Export System Database</h3>
          <p className="text-sm text-slate-400 font-normal">Download the complete database state as a portable JSON file. This includes all student records, timetables, active sessions, and attendance events.</p>
          <button
            onClick={handleBackup}
            className="flex items-center gap-2 px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg font-medium text-sm transition-colors shadow-lg shadow-indigo-500/20"
          >
            <Download className="w-4 h-4" />
            Download Database Backup (.json)
          </button>
        </div>

        {/* Restore Card */}
        <div className="p-6 bg-slate-800/50 rounded-xl border border-slate-700/50 space-y-4">
          <h3 className="font-semibold text-slate-200">Restore System Database</h3>
          <p className="text-sm text-slate-400 font-normal">Upload a previously exported JSON backup file to overwrite the current database tables. Warning: this will completely erase existing records before inserting backup data.</p>
          <div className="flex items-center gap-3">
            <input
              type="file"
              id="restore-upload"
              accept=".json"
              onChange={handleRestore}
              className="hidden"
              disabled={restoring}
            />
            <label
              htmlFor="restore-upload"
              className={`cursor-pointer flex items-center gap-2 px-5 py-2.5 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium text-sm transition-colors border border-slate-600 ${restoring ? 'opacity-50 pointer-events-none' : ''}`}
            >
              <Upload className="w-4 h-4" />
              {restoring ? 'Restoring...' : 'Upload & Restore Backup'}
            </label>
          </div>
        </div>
      </div>

      {/* Restoration Summary */}
      {restoredDetails && (
        <div className="p-4 bg-emerald-500/8 border border-emerald-500/20 rounded-xl font-mono text-xs text-slate-300">
          <div className="flex items-center gap-2 mb-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            <h4 className="font-semibold text-slate-200">Restoration Summary (Rows Inserted):</h4>
          </div>
          <pre>{JSON.stringify(restoredDetails, null, 2)}</pre>
        </div>
      )}

      {/* Backup History (P0-4) */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <History className="w-4 h-4 text-slate-400" />
            <h3 className="font-semibold text-slate-300 text-sm">Backup History</h3>
          </div>
          <button
            onClick={() => refetchHistory()}
            className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 transition-colors"
          >
            <RefreshCw className="w-3 h-3" /> Refresh
          </button>
        </div>

        {historyLoading ? (
          <div className="text-center py-6 text-slate-500 text-sm flex items-center justify-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin" />
            Loading backup history…
          </div>
        ) : !historyData || historyData.length === 0 ? (
          <div className="rounded-xl border border-slate-700/50 bg-slate-800/30 px-6 py-8 text-center">
            <Info className="w-8 h-8 mx-auto mb-2 text-slate-500 opacity-50" />
            <p className="text-sm text-slate-500">No backup history available.</p>
            <p className="text-xs text-slate-600 mt-1">
              {scheduleData?.enabled
                ? 'Scheduled backups are active — history will appear here.'
                : 'The backup history endpoint may not be configured, or no backups have been run yet.'}
            </p>
          </div>
        ) : (
          <div className="rounded-xl border border-slate-700/50 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-700/50 bg-slate-800/50">
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">Date / Time</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">File</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">Size</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">Trigger</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-700/30">
                {historyData.slice(0, 10).map((item) => (
                  <tr key={item.id} className="hover:bg-slate-800/40 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">
                      <div>{format(new Date(item.created_at), 'dd MMM yyyy')}</div>
                      <div className="text-slate-500">{format(new Date(item.created_at), 'HH:mm:ss')}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400 truncate max-w-[200px]" title={item.filename}>
                      {item.filename}
                    </td>
                    <td className="px-4 py-3 text-xs font-mono text-slate-300">
                      {formatBytes(item.size_bytes)}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                        item.triggered_by === 'scheduled'
                          ? 'bg-blue-500/15 text-blue-400'
                          : 'bg-slate-700 text-slate-300'
                      }`}>
                        {item.triggered_by}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`flex items-center gap-1.5 text-xs font-semibold ${
                        item.status === 'success' ? 'text-emerald-400' : 'text-rose-400'
                      }`}>
                        {item.status === 'success'
                          ? <CheckCircle2 className="w-3.5 h-3.5" />
                          : <AlertTriangle className="w-3.5 h-3.5" />}
                        {item.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
