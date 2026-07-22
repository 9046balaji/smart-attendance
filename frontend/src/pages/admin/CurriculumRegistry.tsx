import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  BookOpen, Plus, Calendar, FileText, Loader2,
  Settings, Award, RefreshCw
} from 'lucide-react';
import toast from 'react-hot-toast';

interface CurriculumVersion {
  id: string;
  regulation_name: string; // e.g. R18, R22
  batch_start_year: number;
  batch_end_year: number;
  total_credits_required: number;
  applicable_departments: string[];
  regulation_pdf_url?: string;
  min_attendance_threshold: number;
  status: 'active' | 'archived' | 'draft';
}

export default function CurriculumRegistry() {
  const queryClient = useQueryClient();
  const [showAddForm, setShowAddForm] = useState(false);
  const [newReg, setNewReg] = useState({
    regulation_name: '',
    batch_start_year: new Date().getFullYear(),
    batch_end_year: new Date().getFullYear() + 4,
    total_credits_required: 160,
    min_attendance_threshold: 75,
    applicable_departments: 'CS,AI,EC,EE',
    status: 'draft' as const
  });

  const { data: versions, isLoading, isFetching } = useQuery<CurriculumVersion[]>({
    queryKey: ['curriculum-versions'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.CURRICULUM.VERSIONS);
        return res.data;
      } catch {
        // Fallback for visual mock
        return [
          { id: '1', regulation_name: 'R18 Regulation', batch_start_year: 2018, batch_end_year: 2022, total_credits_required: 160, applicable_departments: ['CS', 'EC', 'ME', 'EE'], min_attendance_threshold: 75, status: 'archived', regulation_pdf_url: '#' },
          { id: '2', regulation_name: 'R22 Regulation', batch_start_year: 2022, batch_end_year: 2026, total_credits_required: 160, applicable_departments: ['CS', 'AI', 'CY', 'DS', 'CB', 'EC', 'BM'], min_attendance_threshold: 75, status: 'active', regulation_pdf_url: '#' }
        ];
      }
    }
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.CURRICULUM.VERSIONS, {
        ...newReg,
        applicable_departments: newReg.applicable_departments.split(',').map(d => d.trim())
      });
    },
    onSuccess: () => {
      toast.success('Curriculum version registered successfully!');
      setShowAddForm(false);
      setNewReg({
        regulation_name: '',
        batch_start_year: new Date().getFullYear(),
        batch_end_year: new Date().getFullYear() + 4,
        total_credits_required: 160,
        min_attendance_threshold: 75,
        applicable_departments: 'CS,AI,EC,EE',
        status: 'draft'
      });
      queryClient.invalidateQueries({ queryKey: ['curriculum-versions'] });
    },
    onError: () => {
      toast.error('Failed to register curriculum regulation.');
    }
  });

  const rows = versions ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Curriculum & Regulations Registry"
        subtitle="Define course credit compliance rules, regulations schemas, and active batch structures"
        actions={
          <button
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-sm rounded-lg bg-cyan-600 text-white hover:bg-cyan-500 flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Register Regulation
          </button>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Regulation list */}
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-white/10 flex justify-between items-center">
              <h3 className="font-semibold text-slate-200">Regulation Schemas</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['curriculum-versions'] })}
                disabled={isFetching}
                className="p-1.5 hover:bg-white/5 text-slate-400 rounded-lg transition-colors border border-white/10"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {isLoading ? (
              <div className="py-16 flex justify-center text-slate-400">
                <Loader2 className="w-6 h-6 animate-spin mr-2" /> Auditing regulations...
              </div>
            ) : (
              <div className="divide-y divide-white/5">
                {rows.map((row) => (
                  <div key={row.id} className="p-5 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-white/2 transition-all">
                    <div className="space-y-2">
                      <div className="flex items-center gap-3">
                        <BookOpen className="w-5 h-5 text-cyan-400" />
                        <h4 className="font-semibold text-slate-100">{row.regulation_name}</h4>
                        <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded tracking-wider ${
                          row.status === 'active' ? 'bg-emerald-500/10 text-emerald-400' :
                          row.status === 'draft' ? 'bg-amber-500/10 text-amber-400' :
                          'bg-slate-500/10 text-slate-400'
                        }`}>
                          {row.status}
                        </span>
                      </div>
                      
                      <div className="flex flex-wrap gap-4 text-xs text-slate-400">
                        <span className="flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5 text-slate-500" />
                          Batch: {row.batch_start_year} – {row.batch_end_year}
                        </span>
                        <span className="flex items-center gap-1">
                          <Award className="w-3.5 h-3.5 text-slate-500" />
                          {row.total_credits_required} Credit Schema
                        </span>
                        <span className="flex items-center gap-1">
                          <Settings className="w-3.5 h-3.5 text-slate-500" />
                          Attendance threshold: {row.min_attendance_threshold}%
                        </span>
                      </div>

                      <div className="flex flex-wrap gap-1 mt-2">
                        {row.applicable_departments.map(dept => (
                          <span key={dept} className="text-[10px] bg-white/5 border border-white/10 px-1.5 py-0.5 rounded text-slate-400 font-semibold font-mono">
                            {dept}
                          </span>
                        ))}
                      </div>
                    </div>

                    {row.regulation_pdf_url && (
                      <a
                        href={row.regulation_pdf_url}
                        target="_blank"
                        rel="noreferrer"
                        className="px-3 py-1.5 rounded-lg border border-white/10 text-xs text-slate-300 hover:bg-white/5 flex items-center gap-1.5 self-start md:self-center"
                      >
                        <FileText className="w-3.5 h-3.5" />
                        Regulation PDF
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>

        {/* Add Form */}
        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit">
            <h3 className="font-semibold text-primary">Register New Schema</h3>
            
            <div className="space-y-3">
              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Regulation Name</label>
                <input
                  type="text"
                  value={newReg.regulation_name}
                  onChange={(e) => setNewReg({ ...newReg, regulation_name: e.target.value })}
                  placeholder="e.g. R25 Regulation"
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide font-mono">Start Year</label>
                  <input
                    type="number"
                    value={newReg.batch_start_year}
                    onChange={(e) => setNewReg({ ...newReg, batch_start_year: Number(e.target.value) })}
                    className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide font-mono">End Year</label>
                  <input
                    type="number"
                    value={newReg.batch_end_year}
                    onChange={(e) => setNewReg({ ...newReg, batch_end_year: Number(e.target.value) })}
                    className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Credits Required</label>
                  <input
                    type="number"
                    value={newReg.total_credits_required}
                    onChange={(e) => setNewReg({ ...newReg, total_credits_required: Number(e.target.value) })}
                    className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Min Attendance %</label>
                  <input
                    type="number"
                    value={newReg.min_attendance_threshold}
                    onChange={(e) => setNewReg({ ...newReg, min_attendance_threshold: Number(e.target.value) })}
                    className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Applicable Departments</label>
                <input
                  type="text"
                  value={newReg.applicable_departments}
                  onChange={(e) => setNewReg({ ...newReg, applicable_departments: e.target.value })}
                  placeholder="e.g. CS,AI,EC,EE"
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                />
                <span className="text-[10px] text-slate-500 mt-1 block">Comma-separated uppercase codes</span>
              </div>

              <div className="flex gap-3 pt-3">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={() => createMutation.mutate()}
                  disabled={createMutation.isPending || !newReg.regulation_name.trim()}
                  className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-sm font-semibold text-white disabled:opacity-50 transition-colors"
                >
                  {createMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Register'}
                </button>
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
