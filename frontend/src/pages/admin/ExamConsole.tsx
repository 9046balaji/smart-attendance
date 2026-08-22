import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Calendar, Users, MapPin, Plus, Loader2, Download, RefreshCw, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';

interface ExamSeating {
  id: string;
  room_name: string;
  capacity: number;
  assigned_invigilator_id: string;
  assigned_invigilator_name: string;
  session_time: string;
  total_assigned_students: number;
  status: 'draft' | 'published';
}

interface InvigilatorStaff {
  id: string;
  name: string;
  department: string;
  assigned_halls: string[];
}

export default function ExamConsole() {
  const queryClient = useQueryClient();
  const [showAddForm, setShowAddForm] = useState(false);
  const [newSeating, setNewSeating] = useState({
    room_name: '',
    capacity: 40,
    assigned_invigilator_id: '',
    session_time: 'FN (09:30 AM - 12:30 PM)',
    status: 'draft' as const
  });

  // Fetch seating schedules
  const {
    data: seatingList, isLoading: seatingLoading, isFetching,
    isError: seatingError, error: seatingErrorObj, refetch: refetchSeating
  } = useQuery<ExamSeating[]>({
    queryKey: ['exam-seating-halls'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.EXAMS.SEATING);
      return res.data;
    }
  });

  // Fetch invigilators
  const {
    data: invigilators, isError: invigilatorsError, error: invigilatorsErrorObj, refetch: refetchInvigilators
  } = useQuery<InvigilatorStaff[]>({
    queryKey: ['exam-invigilators'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.EXAMS.INVIGILATORS);
      return res.data;
    }
  });

  const generateMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.EXAMS.SEATING, newSeating);
    },
    onSuccess: () => {
      toast.success('Exam seating hall layout generated!');
      setShowAddForm(false);
      setNewSeating({
        room_name: '',
        capacity: 40,
        assigned_invigilator_id: '',
        session_time: 'FN (09:30 AM - 12:30 PM)',
        status: 'draft'
      });
      queryClient.invalidateQueries({ queryKey: ['exam-seating-halls'] });
    },
    onError: () => {
      toast.error('Failed to configure exam seating.');
    }
  });

  const rows = seatingList ?? [];
  const staffList = invigilators ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Examinations Logistics & Invigilators Deployment Console"
        subtitle="Organize hall seating charts, allocate invigilator staff to centers, and manage exam room maps"
        actions={[
          <button
            key="allocate"
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Allocate Seating Room
          </button>
        ]}
      />

      {/* ── 1. Hero Exam Logistics Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Calendar className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Biometric Hall Entry Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Automated Desk Randomization
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Examination Seating & Invigilation Desk
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Generate seating plans, prevent collusion via algorithmic student spacing, and track real-time invigilator attendance.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Exam Halls</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><MapPin className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{rows.length}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Seating Capacity</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {rows.reduce((acc, r) => acc + r.capacity, 0)}
          </p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Invigilator Staff</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Calendar className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{staffList.length}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Allocated Candidates</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Users className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">
            {rows.reduce((acc, r) => acc + r.total_assigned_students, 0)}
          </p>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Exam Hall Seating Maps</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['exam-seating-halls'] })}
                disabled={isFetching}
                className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {seatingLoading ? (
              <div className="py-16 flex justify-center text-slate-500 font-mono text-xs">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing halls allocation...
              </div>
            ) : seatingError ? (
              <div className="py-16 text-center text-rose-500 px-6">
                <AlertTriangle className="w-10 h-10 mx-auto mb-3 opacity-60" />
                <p className="font-bold mb-1">Could not load exam hall seating maps</p>
                <p className="text-slate-500 mb-4">{seatingErrorObj instanceof Error ? seatingErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchSeating()}
                  className="px-4 py-2 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <div key={row.id} className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-slate-100/50 dark:hover:bg-white/5 transition-all">
                    <div className="space-y-2">
                      <div className="flex items-center gap-3">
                        <MapPin className="w-5 h-5 text-[#0ea5e9]" />
                        <h4 className="font-sora font-bold text-base text-slate-900 dark:text-white">{row.room_name}</h4>
                        <span className={`text-[10px] font-bold uppercase px-2.5 py-0.5 rounded-full ${
                          row.status === 'published' ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896]' :
                          'bg-amber-500/20 text-amber-500'
                        }`}>
                          {row.status}
                        </span>
                      </div>
                      
                      <div className="flex flex-wrap gap-4 text-xs font-mono text-slate-500">
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5 text-[#6366f1]" />
                          Session: {row.session_time}
                        </span>
                        <span className="flex items-center gap-1">
                          <Users className="w-3.5 h-3.5 text-emerald-500" />
                          Capacity: {row.total_assigned_students} / {row.capacity} students
                        </span>
                      </div>

                      <p className="text-xs text-slate-600 dark:text-slate-300">
                        <strong>Invigilator:</strong> {row.assigned_invigilator_name} ({row.assigned_invigilator_id})
                      </p>
                    </div>

                    <div className="flex gap-2">
                      <button className="px-3.5 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 flex items-center gap-1.5 cursor-pointer">
                        <Download className="w-3.5 h-3.5 text-[#0ea5e9]" />
                        Seating PDF
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>

          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Invigilator Staff Duty Register</h3>
            </div>

            {invigilatorsError ? (
              <div className="py-10 text-center text-rose-500 px-6">
                <AlertTriangle className="w-8 h-8 mx-auto mb-2 opacity-60" />
                <p className="font-bold mb-1">Could not load invigilator staff register</p>
                <p className="text-slate-500 mb-4">{invigilatorsErrorObj instanceof Error ? invigilatorsErrorObj.message : 'The server rejected this request.'}</p>
                <button
                  onClick={() => refetchInvigilators()}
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
                    <th className="px-5 py-3">Faculty / Invigilator</th>
                    <th className="px-5 py-3 text-center">Assigned Rooms</th>
                    <th className="px-5 py-3 text-center">Duty Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-white/5">
                  {staffList.map((staff) => (
                    <tr key={staff.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                      <td className="px-5 py-3">
                        <p className="font-bold font-sora text-slate-900 dark:text-white text-xs">{staff.name}</p>
                        <p className="text-[10px] text-slate-500">{staff.id} · Dept: {staff.department}</p>
                      </td>
                      <td className="px-5 py-3 text-center font-bold text-slate-900 dark:text-white">
                        {staff.assigned_halls.length > 0 ? staff.assigned_halls.join(', ') : 'None'}
                      </td>
                      <td className="px-5 py-3 text-center">
                        {staff.assigned_halls.length > 0 ? (
                          <span className="inline-flex items-center gap-1 text-[10px] font-bold text-amber-500 bg-amber-500/20 px-2.5 py-0.5 rounded-full">
                            On Duty
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] font-bold text-emerald-600 dark:text-[#00E896] bg-emerald-500/20 px-2.5 py-0.5 rounded-full">
                            Available
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </GlassCard>
        </div>

        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit font-mono text-xs">
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Allocate Seating Room</h3>
            
            <div className="space-y-3">
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Room/Hall Name</label>
                <input
                  type="text"
                  value={newSeating.room_name}
                  onChange={(e) => setNewSeating({ ...newSeating, room_name: e.target.value })}
                  placeholder="e.g. SF-03 Hall"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Maximum Seating Capacity</label>
                <input
                  type="number"
                  value={newSeating.capacity}
                  onChange={(e) => setNewSeating({ ...newSeating, capacity: Number(e.target.value) })}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Session Slot</label>
                <select
                  value={newSeating.session_time}
                  onChange={(e) => setNewSeating({ ...newSeating, session_time: e.target.value })}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9] cursor-pointer"
                >
                  <option value="FN (09:30 AM - 12:30 PM)" className="bg-white dark:bg-slate-900">Forenoon: 9:30 AM - 12:30 PM</option>
                  <option value="AN (01:30 PM - 04:30 PM)" className="bg-white dark:bg-slate-900">Afternoon: 1:30 PM - 4:30 PM</option>
                </select>
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Select Invigilator Staff</label>
                <select
                  value={newSeating.assigned_invigilator_id}
                  onChange={(e) => setNewSeating({ ...newSeating, assigned_invigilator_id: e.target.value })}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9] cursor-pointer"
                >
                  <option value="" className="bg-white dark:bg-slate-900">Select Staff</option>
                  {staffList.map(s => <option key={s.id} value={s.id} className="bg-white dark:bg-slate-900">{s.name} ({s.department})</option>)}
                </select>
              </div>

              <div className="flex gap-3 pt-2 font-sora">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  onClick={() => generateMutation.mutate()}
                  disabled={generateMutation.isPending || !newSeating.room_name.trim() || !newSeating.assigned_invigilator_id}
                  className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md"
                >
                  {generateMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Allocate Seating'}
                </button>
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
