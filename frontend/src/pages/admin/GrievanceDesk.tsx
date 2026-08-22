import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  CheckCircle2, Loader2, RefreshCw, User, MessageSquare
} from 'lucide-react';
import toast from 'react-hot-toast';
import { formatDistanceToNow, parseISO, differenceInDays } from 'date-fns';

interface GrievanceTicket {
  id: string;
  student_id: string;
  student_name: string;
  subject_name?: string;
  category: 'attendance_correction' | 'medical_rejection' | 'biometric_issue' | 'other';
  title: string;
  description: string;
  status: 'open' | 'assigned' | 'resolved' | 'closed';
  created_at: string;
  resolved_at?: string;
  assigned_staff_name?: string;
  resolution_remarks?: string;
  sla_days_deadline: number;
}

export default function GrievanceDesk() {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<'open' | 'resolved'>('open');
  const [selectedTicket, setSelectedTicket] = useState<GrievanceTicket | null>(null);
  const [resolutionRemarks, setResolutionRemarks] = useState('');

  // Fetch tickets
  const { data: tickets, isLoading, isFetching } = useQuery<GrievanceTicket[]>({
    queryKey: ['grievances-tickets'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.GRIEVANCES.LIST);
        return res.data;
      } catch {
        return [
          { id: 'GRV-9821', student_id: '221FA04001', student_name: 'D. Ananya', category: 'attendance_correction', title: 'Camera missed recognition on July 10', description: 'I attended DBMS class at period 3 but was marked absent. The logs say face recognition failed due to lighting issues.', status: 'open', created_at: '2026-07-11T10:00:00Z', sla_days_deadline: 7 },
          { id: 'GRV-9784', student_id: '221FA04015', student_name: 'G. Vignesh', category: 'medical_rejection', title: 'Medical condonation certificate pending re-review', description: 'Submitted medical certificate for sick leave but got rejected by HOD. Requesting VC committee intervention.', status: 'resolved', created_at: '2026-07-08T09:00:00Z', resolved_at: '2026-07-10T15:00:00Z', assigned_staff_name: 'Dr. A. Srinivas', resolution_remarks: 'Reviewed and forwarded to the VC Condonation Committee for final decision.', sla_days_deadline: 7 }
        ];
      }
    }
  });

  const resolveMutation = useMutation({
    mutationFn: async (ticketId: string) => {
      await api.patch(ENDPOINTS.GRIEVANCES.RESOLVE(ticketId), {
        remarks: resolutionRemarks
      });
    },
    onSuccess: () => {
      toast.success('Grievance resolved successfully!');
      setSelectedTicket(null);
      setResolutionRemarks('');
      queryClient.invalidateQueries({ queryKey: ['grievances-tickets'] });
    },
    onError: () => {
      toast.error('Failed to resolve grievance.');
    }
  });

  const rows = tickets ?? [];
  const openTickets = rows.filter(t => t.status === 'open' || t.status === 'assigned');
  const resolvedTickets = rows.filter(t => t.status === 'resolved' || t.status === 'closed');
  const visibleTickets = activeTab === 'open' ? openTickets : resolvedTickets;

  const getSlaTimer = (ticket: GrievanceTicket) => {
    const created = parseISO(ticket.created_at);
    const deadline = new Date(created.getTime() + ticket.sla_days_deadline * 24 * 60 * 60 * 1000);
    const daysLeft = differenceInDays(deadline, new Date());
    
    if (daysLeft < 0) {
      return { text: `Overdue by ${Math.abs(daysLeft)} days`, color: 'text-rose-500 bg-rose-500/10 border-rose-500/30' };
    }
    return { text: `${daysLeft} days remaining`, color: 'text-amber-500 bg-amber-500/10 border-amber-500/30' };
  };

  const getCategoryLabel = (cat: string) => {
    return cat.replace('_', ' ').toUpperCase();
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Student Grievance & SLA Support Resolution Desk"
        subtitle="Manage student attendance dispute petitions, log biometric camera mismatches, and enforce 7-day SLA deadlines"
      />

      {/* ── 1. Hero Grievance Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-amber-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-amber-500 to-cyan-500 p-0.5 shadow-md shadow-amber-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-amber-500 dark:text-white">
                <MessageSquare className="w-5 h-5 text-amber-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
                  7-Day Regulatory SLA Clock Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Academic Ombudsman Desk
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Attendance Dispute Redressal Portal
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Investigate classroom camera detection gaps, audit edge node timestamps, and issue authorized biometric corrections.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Grievances</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><MessageSquare className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{rows.length}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Open In-Review</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><MessageSquare className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{openTickets.length}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Resolved Archive</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><CheckCircle2 className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{resolvedTickets.length}</p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">SLA Breaches</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><MessageSquare className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">
            {openTickets.filter(t => differenceInDays(new Date(parseISO(t.created_at).getTime() + t.sla_days_deadline * 86400000), new Date()) < 0).length}
          </p>
        </GlassCard>
      </div>

      {/* Tabs bar */}
      <div className="flex gap-1 bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 p-1 rounded-xl w-fit font-sora">
        <button
          onClick={() => { setActiveTab('open'); setSelectedTicket(null); }}
          className={`px-4 py-2 rounded-lg text-xs transition-all cursor-pointer ${
            activeTab === 'open' ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-bold shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
          }`}
        >
          Open Tickets ({openTickets.length})
        </button>
        <button
          onClick={() => { setActiveTab('resolved'); setSelectedTicket(null); }}
          className={`px-4 py-2 rounded-lg text-xs transition-all cursor-pointer ${
            activeTab === 'resolved' ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-bold shadow-xs' : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
          }`}
        >
          Resolved Archive ({resolvedTickets.length})
        </button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <GlassCard className="xl:col-span-2 p-0 overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Grievance Register</h3>
            <button
              onClick={() => queryClient.invalidateQueries({ queryKey: ['grievances-tickets'] })}
              disabled={isFetching}
              className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
            </button>
          </div>

          {isLoading ? (
            <div className="py-16 flex justify-center text-slate-500 font-mono text-xs">
              <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Loading grievances...
            </div>
          ) : visibleTickets.length === 0 ? (
            <div className="py-16 text-center text-slate-500 font-mono text-xs">
              <MessageSquare className="w-10 h-10 mx-auto mb-3 opacity-30" />
              <p>No grievances recorded in current filter view.</p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-white/5">
              {visibleTickets.map((ticket) => {
                const sla = getSlaTimer(ticket);
                const isSelected = selectedTicket?.id === ticket.id;
                return (
                  <div
                    key={ticket.id}
                    onClick={() => setSelectedTicket(ticket)}
                    className={`p-5 cursor-pointer transition-all flex items-start justify-between gap-4 ${
                      isSelected ? 'bg-indigo-500/10 border-l-4 border-[#0ea5e9]' : 'hover:bg-slate-100/50 dark:hover:bg-white/5'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[10px] bg-[#0ea5e9]/15 text-[#0ea5e9] border border-[#0ea5e9]/30 px-2 py-0.5 rounded-full font-mono font-bold">
                          {ticket.id}
                        </span>
                        <h4 className="font-sora font-bold text-slate-900 dark:text-white text-sm">{ticket.title}</h4>
                      </div>
                      
                      <p className="text-[11px] text-slate-500">
                        Submitted by: <strong className="text-slate-900 dark:text-white">{ticket.student_name}</strong> ({ticket.student_id}) • {formatDistanceToNow(parseISO(ticket.created_at), { addSuffix: true })}
                      </p>
                      
                      <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-1 mt-1">{ticket.description}</p>
                    </div>

                    <div className="flex flex-col items-end gap-1.5 shrink-0">
                      <span className="text-[9px] font-bold uppercase tracking-wider bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 border border-slate-300 dark:border-white/10 px-2 py-0.5 rounded-full">
                        {getCategoryLabel(ticket.category)}
                      </span>
                      {ticket.status !== 'resolved' && ticket.status !== 'closed' && (
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${sla.color}`}>
                          {sla.text}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </GlassCard>

        {/* Selected ticket detail panel */}
        <div>
          {selectedTicket ? (
            <GlassCard className="p-5 space-y-4">
              <div className="border-b border-slate-200 dark:border-white/10 pb-3">
                <span className="text-[10px] bg-[#0ea5e9]/15 text-[#0ea5e9] border border-[#0ea5e9]/30 px-2 py-0.5 rounded-full font-mono font-bold">
                  {selectedTicket.id}
                </span>
                <h4 className="font-sora font-bold text-slate-900 dark:text-white mt-2 text-sm">{selectedTicket.title}</h4>
                <p className="text-[11px] text-slate-500 mt-1">Submitted on {new Date(selectedTicket.created_at).toLocaleString()}</p>
              </div>

              <div className="space-y-3 text-xs leading-relaxed font-mono">
                <div className="flex gap-2 items-center">
                  <User className="w-4 h-4 text-[#0ea5e9] shrink-0" />
                  <div>
                    <p className="font-bold text-slate-900 dark:text-white">{selectedTicket.student_name}</p>
                    <p className="text-[11px] text-slate-500">Roll No: {selectedTicket.student_id}</p>
                  </div>
                </div>

                <div className="bg-slate-100 dark:bg-white/5 p-3 rounded-xl border border-slate-200 dark:border-white/10">
                  <span className="text-[10px] font-bold uppercase text-slate-500 block mb-1">Grievance Description</span>
                  <p className="text-slate-700 dark:text-slate-300">{selectedTicket.description}</p>
                </div>

                {selectedTicket.resolution_remarks && (
                  <div className="bg-emerald-500/10 p-3 rounded-xl border border-emerald-500/30">
                    <span className="text-[10px] font-bold uppercase text-emerald-600 dark:text-[#00E896] block mb-1">Resolution Audit Details</span>
                    <p className="text-slate-700 dark:text-slate-300">{selectedTicket.resolution_remarks}</p>
                    <p className="text-[10px] text-slate-500 mt-2">Resolved by: {selectedTicket.assigned_staff_name}</p>
                  </div>
                )}
              </div>

              {(selectedTicket.status === 'open' || selectedTicket.status === 'assigned') && (
                <div className="space-y-3 border-t border-slate-200 dark:border-white/10 pt-4 font-mono">
                  <span className="text-xs font-bold text-slate-700 dark:text-slate-300 uppercase">Write Resolution Remarks</span>
                  <textarea
                    rows={3}
                    value={resolutionRemarks}
                    onChange={(e) => setResolutionRemarks(e.target.value)}
                    placeholder="Enter official evaluation remarks to respond to student..."
                    className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl p-3 text-slate-900 dark:text-white text-xs focus:outline-none focus:border-[#0ea5e9] resize-none"
                  />
                  <button
                    onClick={() => resolveMutation.mutate(selectedTicket.id)}
                    disabled={resolveMutation.isPending || !resolutionRemarks.trim()}
                    className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md flex items-center justify-center gap-2"
                  >
                    {resolveMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
                    {resolveMutation.isPending ? 'Resolving…' : 'Resolve Grievance'}
                  </button>
                </div>
              )}
            </GlassCard>
          ) : (
            <GlassCard className="p-6 text-center text-slate-500 font-mono text-xs">
              <MessageSquare className="w-8 h-8 mx-auto mb-2 opacity-30" />
              <p>Select a ticket to review grievance details and enter resolution.</p>
            </GlassCard>
          )}
        </div>
      </div>
    </div>
  );
}
