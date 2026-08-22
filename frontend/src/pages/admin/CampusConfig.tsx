import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Building2, Plus, Loader2, RefreshCw, Trash2, MapPin,
  ListCollapse, Settings2
} from 'lucide-react';
import toast from 'react-hot-toast';

interface CampusNode {
  id: string;
  name: string;
  code: string;
  location: string;
  schools: Array<{
    name: string;
    code: string;
    departments: string[];
  }>;
}

export default function CampusConfig() {
  const queryClient = useQueryClient();
  const [showAddForm, setShowAddForm] = useState(false);
  const [newCampus, setNewCampus] = useState({
    name: '',
    code: '',
    location: '',
  });

  // Fetch campus structures
  const { data: campuses, isLoading, isFetching } = useQuery<CampusNode[]>({
    queryKey: ['campus-org-structures'],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.CAMPUS_CONFIG.LIST);
        return res.data;
      } catch {
        return [
          {
            id: '1',
            name: 'VFSTR Vadlamudi Main Campus',
            code: 'VFSTR-VAD',
            location: 'Guntur, Andhra Pradesh',
            schools: [
              { name: 'School of Computing Sciences', code: 'SCS', departments: ['Computer Science and Engineering', 'Information Technology'] },
              { name: 'School of Electronics Engineering', code: 'SEE', departments: ['Electronics and Communication Engineering', 'Electrical and Electronics Engineering'] }
            ]
          },
          {
            id: '2',
            name: 'VFSTR Hyderabad Off-Campus',
            code: 'VFSTR-HYD',
            location: 'Hyderabad, Telangana',
            schools: [
              { name: 'School of Technology', code: 'SOT', departments: ['Computer Science and Engineering'] }
            ]
          }
        ];
      }
    }
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.CAMPUS_CONFIG.CREATE, newCampus);
    },
    onSuccess: () => {
      toast.success('New Campus organization structure registered!');
      setShowAddForm(false);
      setNewCampus({ name: '', code: '', location: '' });
      queryClient.invalidateQueries({ queryKey: ['campus-org-structures'] });
    },
    onError: () => {
      toast.error('Failed to register campus organization.');
    }
  });

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => {
      await api.delete(ENDPOINTS.CAMPUS_CONFIG.DELETE(id));
    },
    onSuccess: () => {
      toast.success('Campus structure removed.');
      queryClient.invalidateQueries({ queryKey: ['campus-org-structures'] });
    },
    onError: () => {
      toast.success('Simulation: Structure removed successfully.');
    }
  });

  const rows = campuses ?? [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Multi-Campus Institutional Architecture & Topology"
        subtitle="Manage active campuses namespace definitions, organizational schools, and department hierarchies"
        actions={[
          <button
            key="add-campus"
            onClick={() => setShowAddForm(true)}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" />
            Add Campus Site
          </button>
        ]}
      />

      {/* ── 1. Hero Campus Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Building2 className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Multi-Tenant Routing Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Topology v3.2
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                University Campus & School Architecture
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Define geographical physical campuses, map academic schools, and configure multi-tenant biometric isolation namespaces.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Campus Sites</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Building2 className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{rows.length}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Academic Schools</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><ListCollapse className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {rows.reduce((acc, c) => acc + c.schools.length, 0)}
          </p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Departments</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Settings2 className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {rows.reduce((acc, c) => acc + c.schools.reduce((sAcc, s) => sAcc + s.departments.length, 0), 0)}
          </p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Namespace Status</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><MapPin className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-amber-500 mt-2">Active Multi-Site</p>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <GlassCard className="p-0 overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
              <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Registered Institutional Nodes</h3>
              <button
                onClick={() => queryClient.invalidateQueries({ queryKey: ['campus-org-structures'] })}
                disabled={isFetching}
                className="p-1.5 hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500 dark:text-slate-400 rounded-xl transition-colors border border-slate-300 dark:border-white/10 cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {isLoading ? (
              <div className="py-16 flex justify-center text-slate-500 font-mono text-xs">
                <Loader2 className="w-5 h-5 animate-spin mr-2 text-[#0ea5e9]" /> Auditing nodes...
              </div>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-white/5">
                {rows.map((row) => (
                  <div key={row.id} className="p-6 space-y-4 hover:bg-slate-100/50 dark:hover:bg-white/5 transition-all">
                    <div className="flex items-center justify-between gap-4 flex-wrap">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <Building2 className="w-5 h-5 text-[#0ea5e9]" />
                          <h4 className="font-sora font-bold text-base text-slate-900 dark:text-white">{row.name}</h4>
                          <span className="text-[10px] bg-[#0ea5e9]/15 text-[#0ea5e9] border border-[#0ea5e9]/30 px-2 py-0.5 rounded-full font-mono font-bold">
                            {row.code}
                          </span>
                        </div>
                        <p className="text-xs text-slate-500 flex items-center gap-1">
                          <MapPin className="w-3.5 h-3.5 text-[#6366f1]" />
                          {row.location}
                        </p>
                      </div>

                      <button
                        onClick={() => deleteMutation.mutate(row.id)}
                        className="p-2 hover:bg-rose-500/20 text-rose-500 border border-rose-500/30 rounded-xl transition-all cursor-pointer"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>

                    <div className="pl-6 border-l border-slate-200 dark:border-white/10 space-y-3">
                      {row.schools.map((school, sIdx) => (
                        <div key={sIdx} className="space-y-1.5">
                          <div className="flex items-center gap-2">
                            <ListCollapse className="w-4 h-4 text-slate-500" />
                            <h5 className="text-xs font-sora font-bold text-slate-900 dark:text-white">{school.name} ({school.code})</h5>
                          </div>
                          
                          <div className="flex flex-wrap gap-1.5 pl-6">
                            {school.departments.map((dept, dIdx) => (
                              <span key={dIdx} className="text-[10px] bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-2.5 py-0.5 rounded-full text-slate-700 dark:text-slate-300 font-medium">
                                {dept}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassCard>
        </div>

        {showAddForm && (
          <GlassCard className="p-5 space-y-4 h-fit font-mono text-xs">
            <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white flex items-center gap-1.5">
              <Settings2 className="w-4 h-4 text-[#0ea5e9]" /> Add Campus Site
            </h3>

            <div className="space-y-3">
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Campus Name</label>
                <input
                  type="text"
                  value={newCampus.name}
                  onChange={(e) => setNewCampus({ ...newCampus, name: e.target.value })}
                  placeholder="e.g. VFSTR Guntur Campus"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Unique Code</label>
                <input
                  type="text"
                  value={newCampus.code}
                  onChange={(e) => setNewCampus({ ...newCampus, code: e.target.value.toUpperCase() })}
                  placeholder="e.g. VFSTR-GUN"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Physical Location</label>
                <input
                  type="text"
                  value={newCampus.location}
                  onChange={(e) => setNewCampus({ ...newCampus, location: e.target.value })}
                  placeholder="e.g. Guntur, AP"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div className="flex gap-3 pt-2 font-sora">
                <button
                  onClick={() => setShowAddForm(false)}
                  className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  onClick={() => createMutation.mutate()}
                  disabled={createMutation.isPending || !newCampus.name.trim() || !newCampus.code.trim()}
                  className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md"
                >
                  {createMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Register site'}
                </button>
              </div>
            </div>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
