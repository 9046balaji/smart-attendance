import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Calendar, Users, MapPin, Plus, Loader2, Download, RefreshCw
} from 'lucide-react';
import toast from 'react-hot-toast';

interface ExamSeating {
  id: string;
  room_name: string;
  capacity: number;
  assigned_invigilator_id: string;
  assigned_invigilator_name: string;
  session_time: string; // e.g. FN (9:30-12:30) or AN (1:30-4:30)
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
  const { data: seatingList, isLoading: seatingLoading, isFetching } = useQuery<ExamSeating[]>({
    queryKey: ['exam-seating-halls'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.EXAMS.SEATING);
        return res.data;
      } catch {
        // Fallback for visual mock
        return [
          { id: '1', room_name: 'Sora Hall A', capacity: 60, assigned_invigilator_id: 'FAC01', assigned_invigilator_name: 'Dr. A. Srinivas', session_time: 'FN (09:30 AM - 12:30 PM)', total_assigned_students: 45, status: 'published' },
          { id: '2', room_name: 'NUC Lab 3', capacity: 30, assigned_invigilator_id: 'FAC02', assigned_invigilator_name: 'Mrs. K. Radha', session_time: 'AN (01:30 PM - 04:30 PM)', total_assigned_students: 28, status: 'draft' }
        ];
      }
    }
  });

  // Fetch invigilators
  const { data: invigilators } = useQuery<InvigilatorStaff[]>({
    queryKey: ['exam-invigilators'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.EXAMS.INVIGILATORS);
        return res.data;
      } catch {
        return [
          { id: 'FAC01', name: 'Dr. A. Srinivas', department: 'CS', assigned_halls: ['Sora Hall A'] },
          { id: 'FAC02', name: 'Mrs. K. Radha', department: 'AI', assigned_halls: ['NUC Lab 3'] },
          { id: 'FAC03', name: 'Dr. M. Prasad', department: 'ECE', assigned_halls: [] }
        ];
      }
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
    <div className="space-y-6">
      <PageHeader
        title="Examinations Logistics & Invigilators Console"
        subtitle="Organize class seating charts, allocate staff to halls, and track student seating maps (P2-19)"
        actions={
          <button
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-sm rounded-lg bg-cyan-600 text-white hover:bg-cyan-500 flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Allocate Seating Room
          </button>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Seating map layout list */}
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-white/10 flex justify-between items-center">
              <h3 className="font-semibold text-slate-200">Exam Hall Seating Maps</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['exam-seating-halls'] })}
                disabled={isFetching}
                className="p-1.5 hover:bg-white/5 text-slate-400 rounded-lg transition-colors border border-white/10"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {seatingLoading ? (
              <div className="py-16 flex justify-center text-slate-400">
                <Loader2 className="w-6 h-6 animate-spin mr-2" /> Auditing halls allocation...
              </div>
            ) : (
              <div className="divide-y divide-white/5">
                {rows.map((row) => (
                  <div key={row.id} className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-white/2 transition-all">
                    <div className="space-y-2">
                      <div className="flex items-center gap-3">
                        <MapPin className="w-5 h-5 text-cyan-400" />
                        <h4 className="font-semibold text-slate-100">{row.room_name}</h4>
                        <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded tracking-wider ${
                          row.status === 'published' ? 'bg-emerald-500/10 text-emerald-400' :
                          'bg-amber-500/10 text-amber-400'
                        }`}>
                          {row.status}
                        </span>
                      </div>
                      
                      <div className="flex flex-wrap gap-4 text-xs text-slate-400">
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5 text-slate-500" />
                          Session: {row.session_time}
                        </span>
                        <span className="flex items-center gap-1">
                          <Users className="w-3.5 h-3.5 text-slate-500" />
                          Capacity: {row.total_assigned_students} / {row.capacity} students seated
                        </span>
                      </div>

                      <p className="text-xs text-slate-300">
                        <strong>Invigilator:</strong> {row.assigned_invigilator_name} ({row.assigned_invigilator_id})
                      </p>
                    </div>

                    <div className="flex gap-2">
                      <button className="px-3 py-1.5 rounded-lg border border-white/10 text-xs text-slate-300 hover:bg-white/5 flex items-center gap-1.5">
                        <Download className="w-3.5 h-3.5" />
                        Seating PDF
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>

          {/* Invigilators staff availability status */}
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-white/10">
              <h3 className="font-semibold text-slate-200">Invigilator Staff Duty Register</h3>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead>
                  <tr className="border-b border-white/10 text-slate-400">
                    <th className="px-5 py-3">Faculty / Invigilator</th>
                    <th className="px-5 py-3 text-center">Assigned Rooms</th>
                    <th className="px-5 py-3 text-center">Duty Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {staffList.map((staff) => (
                    <tr key={staff.id} className="hover:bg-white/4 transition-colors">
                      <td className="px-5 py-3">
                        <p className="font-bold text-slate-200 text-xs">{staff.name}</p>
                        <p className="text-[10px] text-slate-500">{staff.id} · Dept: {staff.department}</p>
                      </td>
                      <td className="px-5 py-3 text-center text-xs text-slate-300">
                        {staff.assigned_halls.length > 0 ? staff.assigned_halls.join(', ') : 'None'}
                      </td>
                      <td className="px-5 py-3 text-center">
                        {staff.assigned_halls.length > 0 ? (
                          <span className="inline-flex items-center gap-1 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 px-2.5 py-0.5 rounded-full font-semibold">
                            On Duty
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 rounded-full font-semibold">
                            Available
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </GlassCard>
        </div>

        {/* Allocate Room form */}
        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit">
            <h3 className="font-semibold text-primary">Allocate Seating Room</h3>
            
            <div className="space-y-3">
              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Room/Hall Name</label>
                <input
                  type="text"
                  value={newSeating.room_name}
                  onChange={(e) => setNewSeating({ ...newSeating, room_name: e.target.value })}
                  placeholder="e.g. SF-03 Hall"
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Maximum Seating Capacity</label>
                <input
                  type="number"
                  value={newSeating.capacity}
                  onChange={(e) => setNewSeating({ ...newSeating, capacity: Number(e.target.value) })}
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Session Slot</label>
                <select
                  value={newSeating.session_time}
                  onChange={(e) => setNewSeating({ ...newSeating, session_time: e.target.value })}
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                >
                  <option value="FN (09:30 AM - 12:30 PM)">Forenoon: 9:30 AM - 12:30 PM</option>
                  <option value="AN (01:30 PM - 04:30 PM)">Afternoon: 1:30 PM - 4:30 PM</option>
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide font-mono">Select Invigilator Staff</label>
                <select
                  value={newSeating.assigned_invigilator_id}
                  onChange={(e) => setNewSeating({ ...newSeating, assigned_invigilator_id: e.target.value })}
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                >
                  <option value="">Select Staff</option>
                  {staffList.map(s => <option key={s.id} value={s.id}>{s.name} ({s.department})</option>)}
                </select>
              </div>

              <div className="flex gap-3 pt-3">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={() => generateMutation.mutate()}
                  disabled={generateMutation.isPending || !newSeating.room_name.trim() || !newSeating.assigned_invigilator_id}
                  className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-sm font-semibold text-white disabled:opacity-50 transition-colors"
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
