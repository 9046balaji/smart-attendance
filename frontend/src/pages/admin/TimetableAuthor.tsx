import { useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import {
  Trash2, Plus, RefreshCw, Save, Send,
  Move, HelpCircle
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
  
  // Drag state
  const [draggedSlot, setDraggedSlot] = useState<{ day: string; period: number } | null>(null);

  // Fetch actual slots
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

  // Local draft slots
  const [draftSlots, setDraftSlots] = useState<TimetableSlot[]>([]);
  
  useEffect(() => {
    if (serverSlots) {
      setDraftSlots(serverSlots);
    }
  }, [serverSlots]);

  // Fetch filter dropdown options
  const { data: facultyList } = useQuery<Array<{ id: string; name: string }>>({
    queryKey: ['filters-faculty'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.FILTERS.FACULTY);
      return res.data;
    }
  });

  const { data: subjectsList } = useQuery<Array<{ code: string; name: string }>>({
    queryKey: ['filters-subjects'],
    queryFn: async () => {
      const res = await api.get(ENDPOINTS.FILTERS.SUBJECTS);
      return res.data;
    }
  });

  const facultyOptions = facultyList ?? [
    { id: 'FAC01', name: 'Dr. A. Srinivas' },
    { id: 'FAC02', name: 'Mrs. K. Radha' },
    { id: 'FAC03', name: 'Dr. M. Prasad' }
  ];

  const subjectOptions = subjectsList ?? [
    { code: 'CS301', name: 'Formal Languages & Automata Theory' },
    { code: 'CS302', name: 'Computer Networks' },
    { code: 'CS303', name: 'Database Management Systems' },
    { code: 'CS304', name: 'Web Technologies Lab' }
  ];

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

  // Helper to find slot in cell
  const getSlot = (day: string, period: number) => {
    return draftSlots.find(s => s.day_code === day && s.period === period);
  };

  // Cell editing triggers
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

  // Drag-and-drop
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
      // Remove source slot, remove any existing target slot, and insert new target slot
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
    <div className="space-y-6">
      <PageHeader
        title="Visual Timetable Authoring Console"
        subtitle="Manage slots, map teachers, and coordinate class schedules with drag-and-drop capability"
        actions={
          <div className="flex gap-2">
            <button
              onClick={() => saveMutation.mutate()}
              disabled={saveMutation.isPending}
              className="px-4 py-2 text-sm rounded-lg bg-slate-800 text-slate-100 hover:bg-slate-700 flex items-center gap-2 border border-slate-700"
            >
              {saveMutation.isPending ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              Save Draft
            </button>
            <button
              onClick={() => publishMutation.mutate()}
              disabled={publishMutation.isPending}
              className="px-4 py-2 text-sm rounded-lg bg-cyan-600 text-white hover:bg-cyan-500 flex items-center gap-2"
            >
              {publishMutation.isPending ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              Publish Live
            </button>
          </div>
        }
      />

      {/* Target filters */}
      <GlassCard className="p-4 flex gap-4 flex-wrap items-center">
        <div className="flex flex-col">
          <span className="text-xs text-slate-400 font-semibold mb-1">DEPARTMENT</span>
          <select value={dept} onChange={(e) => setDept(e.target.value)} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none">
            {VFSTR_BRANCHES.map(b => <option key={b.code} value={b.code}>{b.name}</option>)}
          </select>
        </div>
        <div className="flex flex-col">
          <span className="text-xs text-slate-400 font-semibold mb-1">YEAR</span>
          <select value={year} onChange={(e) => setYear(Number(e.target.value))} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none">
            {YEARS.map(y => <option key={y} value={y}>Year {y}</option>)}
          </select>
        </div>
        <div className="flex flex-col">
          <span className="text-xs text-slate-400 font-semibold mb-1">SECTION</span>
          <select value={section} onChange={(e) => setSection(e.target.value)} className="bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none">
            <option value="A">Section A</option>
            <option value="B">Section B</option>
            <option value="C">Section C</option>
          </select>
        </div>
      </GlassCard>

      {/* Guide Banner */}
      <div className="flex items-center gap-3 px-4 py-3 rounded-xl border border-blue-500/20 bg-blue-500/5">
        <HelpCircle className="w-5 h-5 text-blue-400 shrink-0" />
        <p className="text-sm text-slate-300">
          <strong>Tip:</strong> You can drag any assigned subject block to another slot to move it. Click on empty slots to assign a subject, faculty, and room.
        </p>
      </div>

      {/* Grid container */}
      <GlassCard className="p-6 overflow-x-auto">
        <table className="w-full min-w-[800px] border-collapse text-sm">
          <thead>
            <tr>
              <th className="border-b border-white/15 pb-3 text-left font-bold text-slate-200 w-24">Day</th>
              {PERIODS.map(p => (
                <th key={p} className="border-b border-white/15 pb-3 text-center w-36">
                  <div className="text-slate-200 font-bold">Period {p}</div>
                  <div className="text-xs text-slate-400 font-normal mt-0.5">{DEFAULT_PERIOD_TIMES[p].start.slice(0,5)}-{DEFAULT_PERIOD_TIMES[p].end.slice(0,5)}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {DAY_CODES.map(day => (
              <tr key={day} className="border-b border-white/5 last:border-0">
                <td className="py-4 font-bold text-slate-300">{day}</td>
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
                          className="bg-cyan-500/10 border border-cyan-500/30 rounded-xl p-3 cursor-pointer hover:bg-cyan-500/25 transition-all text-left group relative shadow-md"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-cyan-400 font-mono tracking-wider">{slot.subject_code}</span>
                            <Move className="w-3.5 h-3.5 text-slate-500 opacity-0 group-hover:opacity-100 transition-opacity" />
                          </div>
                          <p className="text-xs font-semibold text-slate-200 mt-1 line-clamp-1">{slot.subject_name}</p>
                          <p className="text-[11px] text-slate-400 mt-0.5 truncate">{slot.faculty_name}</p>
                          <p className="text-[10px] text-slate-500 font-mono mt-1">Room {slot.room}</p>
                        </div>
                      ) : (
                        <div
                          onClick={() => handleCellClick(day, period)}
                          className="border border-dashed border-white/10 hover:border-white/30 rounded-xl p-4 cursor-pointer hover:bg-white/5 transition-all flex items-center justify-center h-20 group"
                        >
                          <Plus className="w-5 h-5 text-slate-600 group-hover:text-slate-400 transition-colors" />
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

      {/* Edit Slot Modal */}
      {editingSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
          <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" onClick={() => setEditingSlot(null)} />
          <div className="relative bg-[#0d1424] border border-white/10 rounded-2xl shadow-2xl w-full max-w-md mx-4">
            <div className="px-6 py-4 border-b border-white/10 flex justify-between items-center">
              <div>
                <h3 className="font-semibold text-slate-100">Configure Class Slot</h3>
                <p className="text-xs text-slate-400 mt-0.5">{editingSlot.day_code} · Period {editingSlot.period}</p>
              </div>
              {editingSlot.subject_code && (
                <button
                  onClick={() => handleDeleteSlot(editingSlot.day_code, editingSlot.period)}
                  className="p-2 hover:bg-rose-500/10 text-rose-400 rounded-lg transition-colors border border-rose-500/20"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
            
            <div className="px-6 py-5 space-y-4">
              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Subject Mapping</label>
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
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                >
                  <option value="">Select Subject</option>
                  {subjectOptions.map(s => <option key={s.code} value={s.code}>{s.code} - {s.name}</option>)}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Assign Faculty</label>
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
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                >
                  <option value="">Select Teacher</option>
                  {facultyOptions.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Room/Location</label>
                <input
                  type="text"
                  value={editingSlot.room}
                  onChange={(e) => setEditingSlot(prev => prev ? { ...prev, room: e.target.value } : null)}
                  placeholder="e.g. SF-03, CSE Lab-1"
                  className="w-full mt-1.5 bg-[#0a0f1e]/60 border border-white/10 rounded-lg px-3 py-2 text-slate-200 text-sm focus:ring-1 focus:ring-cyan-500 focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 pt-2">
                <div>
                  <span className="text-[10px] text-slate-400 block font-semibold uppercase">Start Time</span>
                  <span className="text-xs text-slate-300 mt-0.5 block font-mono">{editingSlot.start_time}</span>
                </div>
                <div>
                  <span className="text-[10px] text-slate-400 block font-semibold uppercase">End Time</span>
                  <span className="text-xs text-slate-300 mt-0.5 block font-mono">{editingSlot.end_time}</span>
                </div>
              </div>
            </div>

            <div className="flex gap-3 px-6 py-4 border-t border-white/10">
              <button
                onClick={() => setEditingSlot(null)}
                className="flex-1 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-slate-300 hover:bg-white/10 transition-colors"
              >
                Close
              </button>
              <button
                onClick={() => handleSaveModal(editingSlot)}
                disabled={!editingSlot.subject_code || !editingSlot.faculty_id || !editingSlot.room.trim()}
                className="flex-1 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-sm font-semibold text-white disabled:opacity-50 transition-colors"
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
