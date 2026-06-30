import React, { useState } from 'react';
import { Bot, Activity, Camera, Database, ShieldAlert, Cpu, RefreshCw, Upload, Play } from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { agentApi } from '@/api/agentApi';
import { toast } from 'react-hot-toast';

export default function AgentOps() {
  const [activeTab, setActiveTab] = useState<'health' | 'faiss' | 'photo'>('health');

  return (
    <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <div className="flex items-center gap-3">
        <div className="p-2.5 bg-gradient-to-br from-indigo-500/20 to-purple-500/20 rounded-xl border border-indigo-500/20">
          <Bot className="w-6 h-6 text-indigo-400" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-slate-100 tracking-tight">Agent Operations</h1>
          <p className="text-sm text-slate-400 mt-1">Manage AI agents, FAISS lifecycle, and system diagnostics.</p>
        </div>
      </div>

      <div className="flex space-x-1 bg-slate-900/50 p-1 rounded-lg border border-slate-800 w-fit">
        {[
          { id: 'health', label: 'Diagnostics', icon: Activity },
          { id: 'faiss', label: 'FAISS Lifecycle', icon: Database },
          { id: 'photo', label: 'Photo Quality Test', icon: Camera },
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
      </div>
    </div>
  );
}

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

function FaissTab() {
  const queryClient = useQueryClient();
  const { data: statusData, isLoading, refetch } = useQuery({
    queryKey: ['faissStatus'],
    queryFn: agentApi.getFaissStatus,
  });

  const mutationOpts = {
    onSuccess: (data: any) => {
      toast.success(`Job Started: ${data.job_id}`);
      refetch();
    },
  };

  const validateMutation = useMutation({ mutationFn: agentApi.validateFaiss, onSuccess: (d) => { toast.success('Validation complete.'); refetch(); } });
  const backupMutation = useMutation({ mutationFn: agentApi.backupFaiss, ...mutationOpts });
  const restoreMutation = useMutation({ mutationFn: () => agentApi.restoreFaiss(), ...mutationOpts });
  const rebuildMutation = useMutation({ mutationFn: agentApi.rebuildFaiss, ...mutationOpts });
  const compactMutation = useMutation({ mutationFn: agentApi.compactFaiss, ...mutationOpts });

  return (
    <div className="space-y-6 relative z-10">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-200">FAISS Lifecycle Management</h2>
          <p className="text-sm text-slate-400">Manage vector embeddings and index integrity.</p>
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
        <FaissActionButton label="Validate" onClick={() => validateMutation.mutate()} isLoading={validateMutation.isPending} />
        <FaissActionButton label="Backup" onClick={() => backupMutation.mutate()} isLoading={backupMutation.isPending} />
        <FaissActionButton label="Restore" onClick={() => restoreMutation.mutate()} isLoading={restoreMutation.isPending} />
        <FaissActionButton label="Rebuild" onClick={() => rebuildMutation.mutate()} isLoading={rebuildMutation.isPending} className="border-amber-500/30 text-amber-400 hover:bg-amber-500/10" />
        <FaissActionButton label="Compact" onClick={() => compactMutation.mutate()} isLoading={compactMutation.isPending} className="border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10" />
      </div>
    </div>
  );
}

function FaissActionButton({ label, onClick, isLoading, className = "" }: { label: string, onClick: () => void, isLoading: boolean, className?: string }) {
  return (
    <button
      onClick={onClick}
      disabled={isLoading}
      className={`px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 font-medium text-sm transition-colors ${className}`}
    >
      {isLoading ? 'Wait...' : label}
    </button>
  );
}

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
