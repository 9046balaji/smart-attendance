import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  ShieldAlert, RefreshCw, Loader2, CheckCircle2, User,
  Clock, Calendar, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

interface HostelAnomaly {
  id: string;
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  date: string;
  hostel_status: 'outing' | 'home_leave' | 'absent_without_leave';
  attendance_status: 'present' | 'absent';
  reported_sessions: string[];
  hostel_log_details: {
    out_time: string;
    expected_in_time: string;
    gate_approved_by: string;
  };
}

export default function HostelSync() {
  const queryClient = useQueryClient();
  const [filterDate, setFilterDate] = useState(new Date().toISOString().slice(0, 10));

  const { data: anomalies, isLoading, isFetching } = useQuery<HostelAnomaly[]>({
    queryKey: ['hostel-anomalies', filterDate],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.HOSTEL.ANOMALIES, {
          params: { date: filterDate }
        });
        return res.data;
      } catch {
        return [];
      }
    }
  });

  const syncMutation = useMutation({
    mutationFn: async () => {
      await api.get(ENDPOINTS.HOSTEL.OUTING_LOGS, {
        params: { sync: true, date: filterDate }
      });
    },
    onSuccess: () => {
      toast.success('Hostel gate register synced for selected date!');
      queryClient.invalidateQueries({ queryKey: ['hostel-anomalies', filterDate] });
    },
    onError: () => {
      toast.error('Sync failed. Remote Hostel Registry API could not be reached.');
    }
  });

  const rows = anomalies ?? [];
  const criticalCount = rows.filter(r => r.hostel_status === 'outing' || r.hostel_status === 'home_leave').length;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hostel Gate Registry Coordinator"
        subtitle="Cross-reference class attendance with warden gate out-passes to audit geofencing & curfew logs"
        actions={
          <button
            onClick={() => syncMutation.mutate()}
            disabled={syncMutation.isPending}
            className="px-4 py-2 text-sm rounded-lg bg-cyan-600 text-white hover:bg-cyan-500 flex items-center gap-2"
          >
            {syncMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            Sync Warden Registry
          </button>
        }
      />

      {/* Date Filter Bar */}
      <GlassCard className="p-4 flex gap-4 flex-wrap items-center">
        <div className="flex flex-col">
          <span className="text-xs text-slate-400 font-semibold mb-1">AUDIT DATE</span>
          <input
            type="date"
            value={filterDate}
            onChange={(e) => setFilterDate(e.target.value)}
            className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none"
          />
        </div>
        <button
          onClick={() => queryClient.invalidateQueries({ queryKey: ['hostel-anomalies', filterDate] })}
          disabled={isFetching}
          className="px-3 py-2 rounded-lg border border-white/10 bg-white/5 text-sm text-slate-300 hover:bg-white/10 flex items-center gap-2 mt-auto"
        >
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} />
          Reload logs
        </button>
      </GlassCard>

      {/* Stats bar */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4 flex items-center gap-3">
          <div className="p-3 bg-rose-500/10 text-rose-400 rounded-xl">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-semibold">Active Geofence Discrepancies</p>
            <p className="text-xl font-bold text-rose-400 mt-0.5">{criticalCount}</p>
          </div>
        </GlassCard>

        <GlassCard className="p-4 flex items-center gap-3">
          <div className="p-3 bg-amber-500/10 text-amber-400 rounded-xl">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-semibold">Unlawful Hostel Absence</p>
            <p className="text-xl font-bold text-amber-400 mt-0.5">
              {rows.filter(r => r.hostel_status === 'absent_without_leave').length}
            </p>
          </div>
        </GlassCard>

        <GlassCard className="p-4 flex items-center gap-3">
          <div className="p-3 bg-emerald-500/10 text-emerald-400 rounded-xl">
            <CheckCircle2 className="w-5 h-5" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-semibold">Gate Synced Status</p>
            <p className="text-xl font-bold text-emerald-400 mt-0.5">Healthy</p>
          </div>
        </GlassCard>
      </div>

      {criticalCount > 0 && (
        <div className="flex items-center gap-3 px-4 py-3 rounded-xl border border-rose-500/30 bg-rose-500/8">
          <ShieldAlert className="w-5 h-5 text-rose-400 shrink-0" />
          <p className="text-sm text-rose-300 font-semibold">
            Warning: Students are registered "Outing Approved" by Hostel Gate but marked "Present" in active class sessions on camera. Verify biometric accuracy or gate pass integrity.
          </p>
        </div>
      )}

      {/* Discrepancy details table */}
      <GlassCard className="p-0 overflow-hidden">
        <div className="px-5 py-4 border-b border-white/10">
          <h3 className="font-semibold text-slate-200">Class Attendance vs Outing Anomaly Audit Log</h3>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center py-16 text-slate-400">
            <Loader2 className="w-6 h-6 animate-spin mr-2" /> Loading hostel check data…
          </div>
        ) : rows.length === 0 ? (
          <div className="py-16 text-center text-slate-500">
            <CheckCircle2 className="w-10 h-10 mx-auto mb-3 text-emerald-500/50" />
            <p className="text-sm">No curfew or geofence mismatches identified for this date.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-white/10 text-slate-400 bg-white/2">
                  <th className="px-5 py-3">Student</th>
                  <th className="px-5 py-3">Hostel Pass Records</th>
                  <th className="px-5 py-3">Academic Logs</th>
                  <th className="px-5 py-3">Severity Check</th>
                  <th className="px-5 py-3">Warden Approval ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {rows.map((row) => (
                  <tr key={row.id} className="hover:bg-white/4 transition-colors">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2">
                        <User className="w-4 h-4 text-slate-400" />
                        <div>
                          <p className="font-semibold text-slate-200 text-sm">{row.student_name}</p>
                          <p className="text-xs text-slate-500">{row.student_id} · Y{row.year}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3 text-xs">
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <Clock className="w-3.5 h-3.5 text-slate-500" />
                        <span>Out: {row.hostel_log_details.out_time}</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-slate-400 mt-1">
                        <Calendar className="w-3.5 h-3.5 text-slate-500" />
                        <span>Expected In: {row.hostel_log_details.expected_in_time}</span>
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <span className="text-xs text-emerald-400 font-semibold bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 rounded-full uppercase tracking-wider">
                        {row.attendance_status}
                      </span>
                      <p className="text-[10px] text-slate-400 mt-1 line-clamp-1">
                        Classes: {row.reported_sessions.join(', ')}
                      </p>
                    </td>
                    <td className="px-5 py-3">
                      <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                        row.hostel_status === 'absent_without_leave'
                          ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                          : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                      }`}>
                        {row.hostel_status === 'outing' && 'Outing geofence breach'}
                        {row.hostel_status === 'home_leave' && 'Home Leave geofence breach'}
                        {row.hostel_status === 'absent_without_leave' && 'Absent without curfew pass'}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-xs font-mono text-slate-400">
                      {row.hostel_log_details.gate_approved_by || 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>
    </div>
  );
}
