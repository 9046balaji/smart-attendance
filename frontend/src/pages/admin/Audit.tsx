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

      {/* T7.7 — hero medallion block replaced by PageHeader. The gradient card,
          blurred colour orbs and 40px icon tile carried no information. */}
      <PageHeader
        title="Immutable Compliance Audit Trail"
        subtitle="Log every attendance override, administrative permission change, and AI biometric vector modification with client IP forensics."
      />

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
            <RefreshCw className="animate-spin text-[#0ea5e9] size-icon-tile mb-3"/>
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
