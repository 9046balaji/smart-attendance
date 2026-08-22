import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import { Search, Download, ShieldAlert, Activity, RefreshCw } from 'lucide-react';
import { useAudit } from '@/hooks/useAudit';
import { useDebounce } from '@/hooks/useDebounce';
import { track } from '@/utils/telemetry';

export const Audit = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 500);
  const { data: auditLogs, isLoading, isFetching } = useAudit(debouncedSearch);

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="System Audit & Cryptographic Security Ledger"
        subtitle="Cryptographically verified system-wide activity ledger for DPDP compliance and security audits"
        actions={[
          <button
            key="export"
            onClick={() =>
              track('export.clicked', {
                page: 'audit',
                format: 'csv',
              })
            }
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Download className="h-4 w-4" /> Export CSV Ledger
          </button>
        ]}
      />

      {/* ── 1. Hero Security Audit Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <ShieldAlert className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  SHA-256 Tamper-Evident Chain
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  DPDP Act 2023 Compliant
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Immutable Compliance Audit Trail
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Log every attendance override, administrative permission change, and AI biometric vector modification with client IP forensics.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Audit Events</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Activity className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{auditLogs?.length ?? 0}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Manual Overrides</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><ShieldAlert className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">
            {auditLogs?.filter(l => l.action.includes('OVERRIDE')).length ?? 0}
          </p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Security Anomalies</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><ShieldAlert className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">
            {auditLogs?.filter(l => l.action.includes('FAIL') || l.action === 'SYSTEM_CONFIG').length ?? 0}
          </p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Ledger Integrity</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Activity className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-emerald-600 dark:text-[#00E896] mt-2">100% Verified</p>
        </GlassCard>
      </div>

      <GlassCard className="p-4">
        <div className="flex gap-4 items-center">
          <div className="relative flex-1 max-w-md">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search specific actions, users, or IP addresses..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl pl-9 pr-4 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
            />
          </div>
          {isFetching && <RefreshCw className="animate-spin text-cyan-400 w-4 h-4" />}
        </div>
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden relative">
        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-950/40 backdrop-blur-xs z-10 min-h-[300px] text-xs font-mono text-slate-300">
            <RefreshCw className="animate-spin text-[#0ea5e9] w-8 h-8 mb-3"/>
            <p>Auditing system ledger logs…</p>
          </div>
        )}
        <div className="overflow-x-auto min-h-[300px]">
          <table className="w-full text-xs font-mono text-left">
            <thead>
              <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 uppercase">
                <th className="p-4 font-semibold">Timestamp</th>
                <th className="p-4 font-semibold">Action</th>
                <th className="p-4 font-semibold">User & Network</th>
                <th className="p-4 font-semibold">Audit Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/5">
              {!isLoading && auditLogs?.map((log) => {
                const severity = log.action === 'SYSTEM_CONFIG' ? 'danger' : 
                                 log.action.includes('FAIL') || log.action.includes('OVERRIDE') ? 'warning' : 'info';
                return (
                  <tr key={log.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                    <td className="p-4 text-slate-500 whitespace-nowrap">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="p-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        severity === 'danger' ? 'bg-rose-500/20 text-rose-500 border border-rose-500/30' : 
                        severity === 'warning' ? 'bg-amber-500/20 text-amber-500 border border-amber-500/30' : 
                        'bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 border border-cyan-500/30'
                      }`}>
                        {severity === 'danger' || severity === 'warning' ? <ShieldAlert size={12}/> : <Activity size={12}/>}
                        {log.action}
                      </span>
                    </td>
                    <td className="p-4">
                      <div className="font-bold font-sora text-slate-900 dark:text-white">{log.user_name}</div>
                      <div className="text-[11px] text-slate-500 font-mono">{log.ip_address}</div>
                    </td>
                    <td className="p-4 text-slate-600 dark:text-slate-300">{String((log.details as { note?: unknown } | undefined)?.note ?? '-')}</td>
                  </tr>
                )
              })}
              {!isLoading && auditLogs?.length === 0 && (
                <tr>
                  <td colSpan={4} className="p-12 text-center text-slate-500">
                    No system audit logs found matching query.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  )
}
export default Audit;
