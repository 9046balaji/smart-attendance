import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Database, Download, Archive, RefreshCw, Loader2,
  AlertTriangle, History, Calendar
} from 'lucide-react';
import toast from 'react-hot-toast';

interface TableSize {
  table_name: string;
  row_count: number;
  size_kb: number;
  index_size_kb: number;
  total_size_kb: number;
}

interface ArchiveTask {
  id: number;
  semester: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  rows_archived: number;
  file_name: string;
  file_size_bytes: number;
  created_at: string;
  completed_at?: string;
  triggered_by: string;
}

export default function ArchivalConsole() {
  const queryClient = useQueryClient();
  const [selectedSemester, setSelectedSemester] = useState('ODD 2023');
  const [purgeAfterArchive, setPurgeAfterArchive] = useState(false);

  // Fetch db sizes
  const {
    data: sizes, isLoading: sizeLoading, isError: sizeError, error: sizeErrorObj, refetch: refetchSizes
  } = useQuery<TableSize[]>({
    queryKey: ['system-db-sizes'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.SYSTEM.TABLE_SIZES);
      return res.data;
    }
  });

  // Fetch archival history
  const {
    data: history, isLoading: historyLoading, isError: historyError, error: historyErrorObj, refetch: refetchHistory
  } = useQuery<ArchiveTask[]>({
    queryKey: ['system-archive-history'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.SYSTEM.ARCHIVE_HISTORY);
      return res.data;
    }
  });

  const archiveMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.SYSTEM.ARCHIVE, {
        semester: selectedSemester,
        purge_after_archive: purgeAfterArchive
      });
    },
    onSuccess: () => {
      toast.success('Archival job triggered successfully!');
      queryClient.invalidateQueries({ queryKey: ['system-db-sizes'] });
      queryClient.invalidateQueries({ queryKey: ['system-archive-history'] });
    },
    onError: () => {
      toast.error('Failed to trigger database archival.');
    }
  });

  const totalBytes = (sizes ?? []).reduce((acc, curr) => acc + curr.total_size_kb, 0) * 1024;
  const totalRowSize = (sizes ?? []).reduce((acc, curr) => acc + curr.row_count, 0);

  const formatSize = (bytes: number) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizesArr = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizesArr[i];
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Semester Data Archival & Cold-Storage Management"
        subtitle="Manage database table volumes, export historical attendance registers, and run DPDP-compliant data retention cleanups"
      />

      {/* ── 1. Hero Archival Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-500 p-0.5 shadow-md shadow-indigo-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-indigo-600 dark:text-white">
                <Archive className="w-5 h-5 text-indigo-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-400/30 flex items-center gap-1">
                  <Database className="w-3 h-3 text-indigo-400" />
                  GZIP 9-Level Cold Storage
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Retention Policy Active
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Historical Attendance Ledger Archival
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Compress concluded semester records, free production PostgreSQL disk storage, and retain cryptographically verifiable archives.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total DB Volume</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Database className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{formatSize(totalBytes)}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Completed Archives</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Archive className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{(history ?? []).length}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Tracked Row Records</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><AlertTriangle className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{totalRowSize.toLocaleString()}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Archive Health</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><History className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-emerald-600 dark:text-[#00E896] mt-2">Optimal Partitioning</p>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <GlassCard className="p-5 space-y-4 h-fit">
          <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Trigger Archival Task</h3>
          <p className="text-xs text-slate-500 leading-relaxed font-mono">
            Choose a previous semester session to package, export to secure storage, and optionally purge from live lookup.
          </p>

          <div className="space-y-4 font-mono text-xs">
            <div>
              <label className="text-[11px] font-bold text-slate-500 uppercase">Target Semester</label>
              <select
                value={selectedSemester}
                onChange={(e) => setSelectedSemester(e.target.value)}
                className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9] cursor-pointer"
              >
                <option value="ODD 2023" className="bg-white dark:bg-slate-900">Odd Semester 2023</option>
                <option value="EVEN 2023" className="bg-white dark:bg-slate-900">Even Semester 2023</option>
                <option value="ODD 2024" className="bg-white dark:bg-slate-900">Odd Semester 2024</option>
                <option value="EVEN 2024" className="bg-white dark:bg-slate-900">Even Semester 2024</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="purgeCheck"
                checked={purgeAfterArchive}
                onChange={(e) => setPurgeAfterArchive(e.target.checked)}
                className="rounded border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-[#0ea5e9] cursor-pointer"
              />
              <label htmlFor="purgeCheck" className="text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
                Purge records from local DB after export
              </label>
            </div>

            {purgeAfterArchive && (
              <div className="flex items-start gap-2 p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-rose-500">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <p className="text-[11px] leading-relaxed">
                  <strong>Caution:</strong> Purging is irreversible. Ensure you verify the downloaded file package integrity.
                </p>
              </div>
            )}

            <button
              onClick={() => archiveMutation.mutate()}
              disabled={archiveMutation.isPending}
              className="w-full py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 text-rose-600 dark:text-rose-400 font-sora font-semibold text-xs border border-rose-500/30 transition-colors flex items-center justify-center gap-2 cursor-pointer shadow-md mt-4 disabled:opacity-50"
            >
              {archiveMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Archive className="w-4 h-4" />}
              {archiveMutation.isPending ? 'Archiving…' : 'Initiate Archival Job'}
            </button>
          </div>
        </GlassCard>

        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Database Space & Sizing Analysis</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['system-db-sizes'] })}
                disabled={sizeLoading}
                className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${sizeLoading ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {sizeLoading ? (
              <div className="py-16 flex justify-center text-slate-500 font-mono text-xs">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing tables...
              </div>
            ) : sizeError ? (
              <div className="py-16 text-center text-rose-500 font-mono text-xs px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load database size analysis</p>
                <p className="text-slate-500 mb-4">{sizeErrorObj instanceof Error ? sizeErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchSizes()}
                  className="px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono text-left">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-white/10 text-slate-500 uppercase">
                      <th className="px-5 py-3">Table Name</th>
                      <th className="px-5 py-3 text-right">Row Count</th>
                      <th className="px-5 py-3 text-right">Table size</th>
                      <th className="px-5 py-3 text-right">Index size</th>
                      <th className="px-5 py-3 text-right">Total volume</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {(sizes ?? []).map((row) => (
                      <tr key={row.table_name} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                        <td className="px-5 py-3 font-bold text-slate-900 dark:text-white">{row.table_name}</td>
                        <td className="px-5 py-3 text-right text-slate-600 dark:text-slate-300">{row.row_count.toLocaleString()}</td>
                        <td className="px-5 py-3 text-right text-slate-500">{formatSize(row.size_kb * 1024)}</td>
                        <td className="px-5 py-3 text-right text-slate-500">{formatSize(row.index_size_kb * 1024)}</td>
                        <td className="px-5 py-3 text-right font-bold text-[#0ea5e9]">{formatSize(row.total_size_kb * 1024)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>

          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                <History className="w-4 h-4 text-[#6366f1]" /> Archival Job Log & Download History
              </h3>
            </div>

            {historyLoading ? (
              <div className="py-8 flex justify-center text-slate-500 font-mono text-xs">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Loading log history...
              </div>
            ) : historyError ? (
              <div className="py-16 text-center text-rose-500 font-mono text-xs px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load archival job history</p>
                <p className="text-slate-500 mb-4">{historyErrorObj instanceof Error ? historyErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchHistory()}
                  className="px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono text-left">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-white/10 text-slate-500 uppercase">
                      <th className="px-5 py-3">Task Details</th>
                      <th className="px-5 py-3">Row Stats</th>
                      <th className="px-5 py-3">Status</th>
                      <th className="px-5 py-3 text-right">File Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                    {(history ?? []).map((task) => (
                      <tr key={task.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-2">
                            <Calendar className="w-4 h-4 text-[#0ea5e9]" />
                            <div>
                              <p className="font-bold text-slate-900 dark:text-white font-sora">Semester: {task.semester}</p>
                              <p className="text-[10px] text-slate-500">Initiated: {task.created_at}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-5 py-3">
                          <p className="font-bold text-slate-900 dark:text-white">{task.rows_archived.toLocaleString()} rows</p>
                          <p className="text-[10px] text-slate-500">{task.file_name}</p>
                        </td>
                        <td className="px-5 py-3">
                          <span className={`text-[10px] uppercase font-bold tracking-wider px-2.5 py-0.5 rounded-full ${
                            task.status === 'completed' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                            task.status === 'running' ? 'bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 animate-pulse' :
                            'bg-rose-500/20 text-rose-500'
                          }`}>
                            {task.status}
                          </span>
                        </td>
                        <td className="px-5 py-3 text-right">
                          <button className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 inline-flex items-center gap-1.5 text-xs font-sora font-semibold cursor-pointer">
                            <Download className="w-3.5 h-3.5 text-[#0ea5e9]" />
                            {formatSize(task.file_size_bytes)}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
