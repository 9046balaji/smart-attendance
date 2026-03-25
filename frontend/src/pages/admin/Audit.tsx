import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import { Search, Download, ShieldAlert, Activity, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { useAudit } from '@/hooks/useAudit';
import { useDebounce } from '@/hooks/useDebounce';
import { track } from '@/utils/telemetry';

export const Audit = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 500);
  const { data: auditLogs, isLoading, isFetching } = useAudit(debouncedSearch);

  return (
    <div className="space-y-6">
    <PageHeader
      title="Audit Log"
      subtitle="System-wide activity ledger. Required for compliance and security reviews."
      actions={
        <Button
          variant="ghost"
          onClick={() =>
            track('export.clicked', {
              page: 'audit',
              format: 'csv',
            })
          }
        >
          <Download className="mr-2 h-4 w-4" /> Export Logs
        </Button>
      }
    />

      <div className="flex gap-4 items-center">
        <div className="relative flex-1 max-w-md">
           <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted" />
           <input type="text" placeholder="Search specific actions or users..." value={searchTerm} onChange={e => setSearchTerm(e.target.value)} className="w-full bg-slate border border-white/10 rounded-xl pl-9 pr-4 py-2 text-sm focus:outline-none focus:border-cyan text-white" />
        </div>
        {isFetching && <RefreshCw className="animate-spin text-muted w-4 h-4" />}
      </div>

      <div className="glass overflow-hidden relative">
        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-navy/50 backdrop-blur-sm z-10 min-h-[300px]">
            <RefreshCw className="animate-spin text-cyan w-8 h-8 mb-4"/>
          </div>
        )}
        <div className="overflow-x-auto min-h-[300px]">
          <table className="w-full text-left border-collapse min-w-[600px]">
            <thead>
              <tr className="border-b border-white/10 bg-white/5 text-xs text-muted uppercase tracking-wider">
                <th className="p-4 font-medium">Timestamp</th>
                <th className="p-4 font-medium">Action</th>
                <th className="p-4 font-medium">User & Network</th>
                <th className="p-4 font-medium">Details</th>
              </tr>
            </thead>
            <tbody>
              {!isLoading && auditLogs?.map((log) => {
                 const severity = log.action === 'SYSTEM_CONFIG' ? 'danger' : 
                                  log.action.includes('FAIL') || log.action.includes('OVERRIDE') ? 'warning' : 'info';
                 return (
                  <tr key={log.id} className="border-b border-white/5 hover:bg-white/5 transition-colors text-sm">
                    <td className="p-4 text-muted whitespace-nowrap">
                       {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="p-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs font-semibold
                        ${severity === 'danger' ? 'bg-danger/10 text-danger border-danger/20' : 
                          severity === 'warning' ? 'bg-warning/10 text-warning border-warning/20' : 
                          'bg-cyan/10 text-cyan border-cyan/20'}
                      `}>
                        {severity === 'danger' || severity === 'warning' ? <ShieldAlert size={12}/> : <Activity size={12}/>}
                        {log.action}
                      </span>
                    </td>
                    <td className="p-4">
                      <div className="font-medium text-white">{log.user_name}</div>
                      <div className="text-xs text-muted">{log.ip_address}</div>
                    </td>
                    <td className="p-4 text-muted">{String((log.details as { note?: unknown } | undefined)?.note ?? '-')}</td>
                  </tr>
                )
              })}
              {!isLoading && auditLogs?.length === 0 && (
                <tr>
                  <td colSpan={4} className="p-8 text-center text-muted">No audit logs found</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
