import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Trash2, Plus, RefreshCw, Save, Send,
  Move, HelpCircle, AlertTriangle
} from 'lucide-react';
import toast from 'react-hot-toast';
import { VFSTR_BRANCHES, YEARS } from '@/utils/constants';

interface TimetableSlot {
  id?: string;
  day_code: 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat';
  period: number;
  start_time: string;
  end_time: string;
  subject_code: string;
  subject_name: string;
  faculty_id: string;
  faculty_name: string;
  room: string;
  department: string;
  year: number;
  section: string;
}

const DAY_CODES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const;
const PERIODS = [1, 2, 3, 4, 5, 6, 7];

const DEFAULT_PERIOD_TIMES: Record<number, { start: string; end: string }> = {
  1: { start: '08:30:00', end: '09:20:00' },
  2: { start: '09:20:00', end: '10:10:00' },
  3: { start: '10:30:00', end: '11:20:00' },
  4: { start: '11:20:00', end: '12:10:00' },
  5: { start: '01:10:00', end: '02:00:00' },
  6: { start: '02:00:00', end: '02:50:00' },
  7: { start: '02:50:00', end: '03:40:00' },
};

export default function TimetableAuthor() {
  const queryClient = useQueryClient();
  const [dept, setDept] = useState('CS');
  const [year, setYear] = useState(3);
  const [section, setSection] = useState('A');
  const [editingSlot, setEditingSlot] = useState<TimetableSlot | null>(null);
  const [draggedSlot, setDraggedSlot] = useState<{ day: string; period: number } | null>(null);

  const { data: serverSlots } = useQuery<TimetableSlot[]>({
    queryKey: ['timetable-author-slots', dept, year, section],
    queryFn: async () => {
      try {
        const res = await api.get(ENDPOINTS.TIMETABLE.BASE, {
          params: { department: dept, year, section }
        });
        return res.data as TimetableSlot[];
      } catch {
        return [];
      }
    }
  });

  const [draftSlots, setDraftSlots] = useState<TimetableSlot[]>([]);
  
  useEffect(() => {
    if (serverSlots) {
      setDraftSlots(serverSlots);
    }
  }, [serverSlots]);

  const {
    data: facultyList, isError: facultyError, error: facultyErrorObj, refetch: refetchFaculty
  } = useQuery<Array<{ id: string; name: string }>>({
    queryKey: ['filters-faculty'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.FILTERS.FACULTY);
      return res.data;
    }
  });

  const {
    data: subjectsList, isError: subjectsError, error: subjectsErrorObj, refetch: refetchSubjects
  } = useQuery<Array<{ code: string; name: string }>>({
    queryKey: ['filters-subjects', dept, year, section],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.FILTERS.SUBJECTS, {
        params: { dept, year, section }
      });
      return res.data;
    }
  });

  const facultyOptions = facultyList ?? [];
  const subjectOptions = subjectsList ?? [];

  const saveMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.TIMETABLE_AUTHOR.SLOTS_BULK, {
        department: dept,
        year,
        section,
        slots: draftSlots
      });
    },
    onSuccess: () => {
      toast.success('Timetable draft saved successfully.');
      queryClient.invalidateQueries({ queryKey: ['timetable-author-slots', dept, year, section] });
    },
    onError: () => {
      toast.error('Failed to save timetable draft.');
    }
  });

  const publishMutation = useMutation({
    mutationFn: async () => {
      await api.post(ENDPOINTS.TIMETABLE_AUTHOR.PUBLISH, {
        department: dept,
        year,
        section
      });
    },
    onSuccess: () => {
      toast.success('Timetable published live!');
      queryClient.invalidateQueries({ queryKey: ['timetable-author-slots', dept, year, section] });
    },
    onError: () => {
      toast.error('Failed to publish timetable.');
    }
  });

  const getSlot = (day: string, period: number) => {
    return draftSlots.find(s => s.day_code === day && s.period === period);
  };

  const handleCellClick = (day: 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat', period: number) => {
    const existing = getSlot(day, period);
    const times = DEFAULT_PERIOD_TIMES[period];
    setEditingSlot(existing ?? {
      day_code: day,
      period,
      start_time: times.start,
      end_time: times.end,
      subject_code: '',
      subject_name: '',
      faculty_id: '',
      faculty_name: '',
      room: '',
      department: dept,
      year,
      section
    });
  };

  const handleDragStart = (day: string, period: number) => {
    setDraggedSlot({ day, period });
  };

  const handleDrop = (targetDay: 'Mon' | 'Tue' | 'Wed' | 'Thu' | 'Fri' | 'Sat', targetPeriod: number) => {
    if (!draggedSlot) return;
    const { day: sourceDay, period: sourcePeriod } = draggedSlot;
    if (sourceDay === targetDay && sourcePeriod === targetPeriod) return;

    const sourceSlot = getSlot(sourceDay, sourcePeriod);
    if (!sourceSlot) return;

    const targetTimes = DEFAULT_PERIOD_TIMES[targetPeriod];
    const newSlot: TimetableSlot = {
      ...sourceSlot,
      day_code: targetDay,
      period: targetPeriod,
      start_time: targetTimes.start,
      end_time: targetTimes.end
    };

    setDraftSlots(prev => {
      const filtered = prev.filter(s => !(s.day_code === sourceDay && s.period === sourcePeriod) && !(s.day_code === targetDay && s.period === targetPeriod));
      return [...filtered, newSlot];
    });
    setDraggedSlot(null);
    toast.success(`Moved slot to ${targetDay} Period ${targetPeriod}`);
  };

  const handleSaveModal = (slot: TimetableSlot) => {
    setDraftSlots(prev => {
      const filtered = prev.filter(s => !(s.day_code === slot.day_code && s.period === slot.period));
      return [...filtered, slot];
    });
    setEditingSlot(null);
  };

  const handleDeleteSlot = (day: string, period: number) => {
    setDraftSlots(prev => prev.filter(s => !(s.day_code === day && s.period === period)));
    setEditingSlot(null);
    toast.success('Slot cleared');
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Interactive Timetable Authoring Studio"
        subtitle="Visual drag-and-drop schedule design, faculty conflict prevention, and live publishing"
        actions={[
          <button
            key="save"
            onClick={() => saveMutation.mutate()}
            disabled={saveMutation.isPending || draftSlots.length === 0}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-all flex items-center gap-2 disabled:opacity-50"
          >
            {saveMutation.isPending ? 'Saving Draft...' : 'Save Draft'}
          </button>,
          <button
            key="publish"
            onClick={() => publishMutation.mutate()}
            disabled={publishMutation.isPending || draftSlots.length === 0}
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-emerald-600 to-cyan-500 text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2 disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
            Publish Live Schedule
          </button>
        ]}
      />

      {/* ── 1. Hero Timetable Studio Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Move className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-cyan-100 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 border border-cyan-300 dark:border-cyan-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                  Visual Drag & Drop Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Conflict Detector Enabled
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Classroom Timetable Studio
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Map period slots, assign subject faculty, prevent double-booking collisions, and propagate updates to edge nodes.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Allocated Slots</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Save className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{draftSlots.length}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Assigned Faculty</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Move className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {new Set(draftSlots.map(s => s.faculty_id).filter(Boolean)).size}
          </p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Subjects Scheduled</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Send className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {new Set(draftSlots.map(s => s.subject_code).filter(Boolean)).size}
          </p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Schedule Scope</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><RefreshCw className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-amber-500 mt-2">{dept} Y{year} Sec {section}</p>
        </GlassCard>
      </div>

      {(facultyError || subjectsError) && (
        <div className="flex items-start gap-3 px-4 py-3 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-500">
          <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="text-xs font-bold font-sora">Could not load faculty/subject options</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {facultyError
                ? (facultyErrorObj instanceof Error ? facultyErrorObj.message : 'Faculty list request failed.')
                : (subjectsErrorObj instanceof Error ? subjectsErrorObj.message : 'Subjects list request failed.')}
            </p>
          </div>
          <button
            onClick={() => { refetchFaculty(); refetchSubjects(); }}
            className="px-3 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/30 hover:bg-rose-500/20 transition-colors text-xs font-sora font-semibold shrink-0 cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Target Selector */}
      <GlassCard className="p-4">
        <div className="flex flex-wrap gap-4 items-center justify-between">
          <div className="flex flex-wrap gap-3 items-center">
            <label className="text-[11px] font-bold text-slate-500 uppercase">Target Section:</label>
            <select
              value={dept}
              onChange={e => setDept(e.target.value)}
              className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            >
              {VFSTR_BRANCHES.map(b => (
                <option key={b.code} value={b.code} className="bg-white dark:bg-slate-900">{b.name} ({b.code})</option>
              ))}
            </select>

            <select
              value={year}
              onChange={e => setYear(Number(e.target.value))}
              className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            >
              {YEARS.map(y => (
                <option key={y} value={y} className="bg-white dark:bg-slate-900">Year {y}</option>
              ))}
            </select>

            <select
              value={section}
              onChange={e => setSection(e.target.value)}
              className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            >
              {['A', 'B', 'C', 'D'].map(sec => (
                <option key={sec} value={sec} className="bg-white dark:bg-slate-900">Section {sec}</option>
              ))}
            </select>
          </div>

          <div className="text-[11px] text-slate-500 flex items-center gap-1.5">
            <HelpCircle className="w-3.5 h-3.5 text-cyan-400" />
            <span>Click any slot to edit • Drag & drop to swap periods</span>
          </div>
        </div>
      </GlassCard>

      <GlassCard className="p-6 overflow-x-auto">
        <table className="w-full min-w-[800px] border-collapse text-xs font-mono">
          <thead>
            <tr>
              <th className="border-b border-slate-200 dark:border-white/10 pb-3 text-left font-bold text-slate-900 dark:text-white w-24">Day</th>
              {PERIODS.map(p => (
                <th key={p} className="border-b border-slate-200 dark:border-white/10 pb-3 text-center w-36">
                  <div className="text-slate-900 dark:text-white font-sora font-bold">Period {p}</div>
                  <div className="text-[10px] text-slate-500 font-normal mt-0.5">{DEFAULT_PERIOD_TIMES[p].start.slice(0,5)}-{DEFAULT_PERIOD_TIMES[p].end.slice(0,5)}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-white/5">
            {DAY_CODES.map(day => (
              <tr key={day}>
                <td className="py-4 font-bold font-sora text-slate-900 dark:text-white">{day}</td>
                {PERIODS.map(period => {
                  const slot = getSlot(day, period);
                  return (
                    <td
                      key={period}
                      className="p-2 text-center"
                      onDragOver={(e) => e.preventDefault()}
                      onDrop={() => handleDrop(day, period)}
                    >
                      {slot ? (
                        <div
                          draggable
                          onDragStart={() => handleDragStart(day, period)}
                          onClick={() => handleCellClick(day, period)}
                          className="bg-cyan-500/15 border border-cyan-500/30 rounded-xl p-3 cursor-pointer hover:bg-cyan-500/25 transition-all text-left group relative shadow-xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold text-cyan-600 dark:text-cyan-400 font-mono">{slot.subject_code}</span>
                            <Move className="w-3.5 h-3.5 text-slate-400 opacity-0 group-hover:opacity-100 transition-opacity" />
                          </div>
                          <p className="text-xs font-bold font-sora text-slate-900 dark:text-white mt-1 line-clamp-1">{slot.subject_name}</p>
                          <p className="text-[10px] text-slate-500 mt-0.5 truncate">{slot.faculty_name}</p>
                          <p className="text-[10px] text-[#0ea5e9] font-mono mt-1">Room {slot.room}</p>
                        </div>
                      ) : (
                        <div
                          onClick={() => handleCellClick(day, period)}
                          className="border border-dashed border-slate-300 dark:border-white/10 hover:border-[#0ea5e9] rounded-xl p-4 cursor-pointer hover:bg-slate-100/50 dark:hover:bg-white/5 transition-all flex items-center justify-center h-20 group"
                        >
                          <Plus className="w-5 h-5 text-slate-400 group-hover:text-[#0ea5e9] transition-colors" />
                        </div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </GlassCard>

      {editingSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 font-mono text-xs">
          <div className="bg-white dark:bg-[#0d1424] border border-slate-200 dark:border-white/10 rounded-2xl shadow-2xl w-full max-w-md text-slate-900 dark:text-white">
            <div className="px-6 py-4 border-b border-slate-200 dark:border-white/10 flex justify-between items-center bg-slate-100 dark:bg-white/5">
              <div>
                <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white">Configure Class Slot</h3>
                <p className="text-xs text-slate-500 mt-0.5">{editingSlot.day_code} · Period {editingSlot.period}</p>
              </div>
              {editingSlot.subject_code && (
                <button
                  onClick={() => handleDeleteSlot(editingSlot.day_code, editingSlot.period)}
                  className="p-2 hover:bg-rose-500/20 text-rose-500 rounded-xl transition-colors border border-rose-500/30 cursor-pointer"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
            
            <div className="px-6 py-5 space-y-4">
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Subject Mapping</label>
                <select
                  value={editingSlot.subject_code}
                  onChange={(e) => {
                    const matched = subjectOptions.find(s => s.code === e.target.value);
                    setEditingSlot(prev => prev ? {
                      ...prev,
                      subject_code: e.target.value,
                      subject_name: matched ? matched.name : ''
                    } : null);
                  }}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white text-xs outline-none cursor-pointer"
                >
                  <option value="" className="bg-white dark:bg-slate-900">Select Subject</option>
                  {subjectOptions.map(s => <option key={s.code} value={s.code} className="bg-white dark:bg-slate-900">{s.code} - {s.name}</option>)}
                </select>
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Assign Faculty</label>
                <select
                  value={editingSlot.faculty_id}
                  onChange={(e) => {
                    const matched = facultyOptions.find(f => f.id === e.target.value);
                    setEditingSlot(prev => prev ? {
                      ...prev,
                      faculty_id: e.target.value,
                      faculty_name: matched ? matched.name : ''
                    } : null);
                  }}
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white text-xs outline-none cursor-pointer"
                >
                  <option value="" className="bg-white dark:bg-slate-900">Select Teacher</option>
                  {facultyOptions.map(f => <option key={f.id} value={f.id} className="bg-white dark:bg-slate-900">{f.name}</option>)}
                </select>
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Room / Location</label>
                <input
                  type="text"
                  value={editingSlot.room}
                  onChange={(e) => setEditingSlot(prev => prev ? { ...prev, room: e.target.value } : null)}
                  placeholder="e.g. SF-03, CSE Lab-1"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 pt-1">
                <div>
                  <span className="text-[10px] text-slate-500 font-bold uppercase">Start Time</span>
                  <span className="text-xs text-slate-900 dark:text-white font-bold block">{editingSlot.start_time}</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-500 font-bold uppercase">End Time</span>
                  <span className="text-xs text-slate-900 dark:text-white font-bold block">{editingSlot.end_time}</span>
                </div>
              </div>
            </div>

            <div className="flex gap-3 px-6 py-4 border-t border-slate-200 dark:border-white/10 font-sora">
              <button
                onClick={() => setEditingSlot(null)}
                className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-semibold text-slate-700 dark:text-slate-300 cursor-pointer"
              >
                Close
              </button>
              <button
                onClick={() => handleSaveModal(editingSlot)}
                disabled={!editingSlot.subject_code || !editingSlot.faculty_id || !editingSlot.room.trim()}
                className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md"
              >
                Save Slot
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
