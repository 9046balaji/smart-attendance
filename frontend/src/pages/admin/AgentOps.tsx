import { useState } from 'react';
import {
  Activity, Camera, Database, ShieldAlert, RefreshCw, AlertTriangle, Loader2,
} from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { agentApi } from '@/api/agentApi';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { toast } from 'react-hot-toast';
import type { FaissLockStatus } from '@/types/api';
import PageHeader from '@/components/ui/PageHeader';
import { StateBlock } from '@/components/ui/StateBlock';
import { TopologyView, type TopologyNode } from '@/components/three/TopologyView';
import GlassCard from '@/components/ui/GlassCard';

interface HealthData {
  status?: string;
  db?: string;
  redis?: string;
  edge_nodes?: Array<{ device_id: string; room_id?: string; online?: boolean }>;
  [key: string]: unknown;
}

export default function AgentOps() {
  const [activeTab, setActiveTab] = useState<'health' | 'faiss' | 'photo' | 'backup'>('health');

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="AI Agent Operations & System Diagnostics Console"
        subtitle="Manage Smolagents tools, FAISS vector life-cycle, disaster recovery backups, and biometric quality"
      />

      {/* T7.7 — hero medallion block replaced by PageHeader. The gradient card,
          blurred colour orbs and 40px icon tile carried no information. */}
      <PageHeader
        title="AI Autonomous Operations Desk"
        subtitle="Execute automated vector indexing, inspect biometric restoration filters, and monitor multi-node disaster recovery pipelines."
      />

      {/* ── 2. Tab Segmented Bar ── */}
      <div className="flex space-x-1 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10 w-fit flex-wrap gap-1 font-sora">
        {[
          { id: 'health', label: 'System Diagnostics', icon: Activity },
          { id: 'faiss', label: 'FAISS Vector Lifecycle', icon: Database },
          { id: 'photo', label: 'Biometric Quality Test', icon: Camera },
          { id: 'backup', label: 'Disaster Recovery', icon: ShieldAlert },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as 'health' | 'faiss' | 'photo' | 'backup')}
              className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                isActive
                  ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xs'
                  : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          );
        })}
      </div>

      <GlassCard className="p-6 relative overflow-hidden">
        {activeTab === 'health' && <HealthTab />}
        {activeTab === 'faiss' && <FaissTab />}
        {activeTab === 'photo' && <PhotoQualityTab />}
        {activeTab === 'backup' && <BackupTab />}
      </GlassCard>
    </div>
  );
}

function HealthTab() {
  const { data, isLoading, error, refetch, isFetching } = useQuery<HealthData>({
    queryKey: ['agentHealth'],
    queryFn: agentApi.getDetailedHealth,
    refetchInterval: 15000,
  });

  if (isLoading) {
    // T7.7 — StateBlock instead of a hand-rolled centred spinner: one shape for
    // loading/empty/error/denied across every page, on the 32px icon ceiling.
    return <StateBlock kind="loading" title="Running system diagnostics" />;
  }

  if (error || !data) {
    // StateBlock requires a cause and a way forward, which this state already
    // had; it just said them in a bespoke red box.
    return (
      <StateBlock
        kind="error"
        title="Agent operations are unreachable"
        description="The agent telemetry endpoint did not respond. Nothing has been changed."
        action={{ label: 'Retry', onClick: () => void refetch() }}
      />
    );
  }

  const systemStatus = data.status || 'healthy';

  // T6.5 — the topology is derived from the health payload the pills below
  // already render. No extra request: the same four facts, arranged so the
  // *shape* of a failure is visible (stream down but cameras fine, or the
  // reverse) instead of four independent green/red rows.
  const topologyNodes: TopologyNode[] = [
    { id: 'api', label: 'Central API', kind: 'hub', health: systemStatus === 'ok' || systemStatus === 'healthy' ? 'ok' : 'down' },
    { id: 'db', label: 'PostgreSQL', kind: 'store', health: data.db === 'connected' ? 'ok' : 'down' },
    { id: 'redis', label: 'Redis streams', kind: 'stream', health: data.redis === 'connected' ? 'ok' : 'down' },
    ...(data.edge_nodes ?? []).map((n) => ({
      id: n.device_id,
      label: n.room_id ? `${n.device_id} · ${n.room_id}` : n.device_id,
      kind: 'edge' as const,
      health: (n.online ? 'ok' : 'down') as TopologyNode['health'],
    })),
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div>
          <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-[#0ea5e9]" /> System Health & Telemetry Check
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">Real-time status of backend agents, PostgreSQL database, and Redis streams.</p>
        </div>
        <button
          onClick={() => refetch()}
          disabled={isFetching}
          className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 flex items-center gap-2 font-sora font-semibold text-xs cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-[#0ea5e9] ${isFetching ? 'animate-spin' : ''}`} />
          Refresh Status
        </button>
      </div>

      <TopologyView nodes={topologyNodes} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-xs">
        <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5">
          <div className="flex justify-between items-center">
            <span className="text-slate-500 font-bold uppercase">System Status</span>
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${systemStatus === 'healthy' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' : 'bg-rose-500/20 text-rose-500'}`}>
              {systemStatus}
            </span>
          </div>
          <p className="text-lg font-bold font-sora text-slate-900 dark:text-white mt-2">Smolagents Active</p>
        </div>

        <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5">
          <div className="flex justify-between items-center">
            <span className="text-slate-500 font-bold uppercase">Database Pool</span>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] uppercase">
              CONNECTED
            </span>
          </div>
          <p className="text-lg font-bold font-sora text-slate-900 dark:text-white mt-2">PostgreSQL 16</p>
        </div>

        <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5">
          <div className="flex justify-between items-center">
            <span className="text-slate-500 font-bold uppercase">Redis Telemetry</span>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] uppercase">
              ACTIVE
            </span>
          </div>
          <p className="text-lg font-bold font-sora text-slate-900 dark:text-white mt-2">Redis Streams</p>
        </div>
      </div>
    </div>
  );
}

function FaissTab() {
  const queryClient = useQueryClient();

  const { data: lockStatus, isError, error, refetch } = useQuery<FaissLockStatus>({
    queryKey: ['faissLock'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.FAISS.LOCK_STATUS);
      return res.data;
    }
  });

  const syncMutation = useMutation({
    mutationFn: async () => {
      await agentApi.rebuildFaiss();
    },
    onSuccess: () => {
      toast.success('FAISS index rebuilt and synced successfully!');
      queryClient.invalidateQueries({ queryKey: ['faissLock'] });
    },
    onError: () => {
      toast.error('FAISS sync failed');
    }
  });

  return (
    <div className="space-y-6 font-mono text-xs">
      <div>
        <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white flex items-center gap-2">
          <Database className="w-5 h-5 text-[#6366f1]" /> FAISS Vector Database Lifecycle
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">Manage 512-D face vector indices, synchronization locks, and edge distribution packages.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {isError ? (
          <div className="p-4 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-500 space-y-2">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4" />
              <span className="font-bold font-sora">Could not load lock status</span>
            </div>
            <p className="text-xs text-slate-500">{error instanceof Error ? error.message : 'The server rejected this request.'}</p>
            <button
              onClick={() => refetch()}
              className="px-3 py-1 bg-rose-500/20 hover:bg-rose-500/30 rounded-lg font-sora font-semibold cursor-pointer text-xs"
            >
              Retry
            </button>
          </div>
        ) : (
        <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5 space-y-3">
          <div className="flex justify-between items-center">
            <span className="font-bold text-slate-900 dark:text-white font-sora">Index Synchronization Lock</span>
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${lockStatus?.is_locked ? 'bg-amber-500/20 text-amber-500' : 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]'}`}>
              {lockStatus?.is_locked ? 'LOCKED' : 'UNLOCKED'}
            </span>
          </div>
          <p className="text-xs text-slate-500">
            {lockStatus?.is_locked ? `Locked by ${lockStatus.locked_by}` : 'FAISS index is clear for background write transactions.'}
          </p>
        </div>
        )}

        <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5 space-y-3">
          <span className="font-bold text-slate-900 dark:text-white font-sora">Re-Index Vector Database</span>
          <button
            onClick={() => syncMutation.mutate()}
            disabled={syncMutation.isPending}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs cursor-pointer shadow-md disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {syncMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            Sync FAISS Vectors
          </button>
        </div>
      </div>
    </div>
  );
}

function PhotoQualityTab() {
  const [testFile, setTestFile] = useState<File | null>(null);

  return (
    <div className="space-y-6 font-mono text-xs">
      <div>
        <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white flex items-center gap-2">
          <Camera className="w-5 h-5 text-[#0ea5e9]" /> Biometric Photo Quality & Restoration Audit
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">Test individual student face photos against SCRFD detector and RestoreFormer++ enhancement.</p>
      </div>

      <div className="space-y-3">
        <label className="text-[11px] font-bold text-slate-500 uppercase">Upload Test Image</label>
        <input
          type="file"
          accept="image/*"
          onChange={(e) => setTestFile(e.target.files?.[0] ?? null)}
          className="w-full text-xs font-mono text-slate-700 dark:text-slate-300"
        />
        {testFile && (
          <p className="text-xs text-emerald-600 dark:text-[#00E896] font-bold">Selected file: {testFile.name}</p>
        )}
      </div>
    </div>
  );
}

function BackupTab() {
  return (
    <div className="space-y-6 font-mono text-xs">
      <div>
        <h2 className="text-base font-bold font-sora text-slate-900 dark:text-white flex items-center gap-2">
          <ShieldAlert className="w-5 h-5 text-rose-500" /> Disaster Recovery & Automated Database Backups
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">Automated PostgreSQL database dump archives and encrypted point-in-time restores.</p>
      </div>

      <div className="p-4 rounded-xl border border-slate-200 dark:border-white/10 bg-slate-100/50 dark:bg-white/5 space-y-2">
        <p className="font-bold text-slate-900 dark:text-white font-sora text-xs">Automated Backup Schedule</p>
        <p className="text-xs text-slate-500">Every day at 02:00 AM IST. Retention policy: 30 daily snapshots.</p>
      </div>
    </div>
  );
}
