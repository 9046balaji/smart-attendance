import { useState, useMemo } from 'react';
import { Bell, Search, Calendar, ChevronRight } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import Badge from '@/components/ui/Badge';
import type { StudentCircular } from '@/api/adapters';

interface CircularsSectionProps {
  circulars: StudentCircular[] | undefined;
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
}

export function CircularsSection({ circulars, isLoading, cardToneClass, inputClass }: CircularsSectionProps) {
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [selectedCircular, setSelectedCircular] = useState<StudentCircular | null>(null);

  const defaultCirculars: StudentCircular[] = [
    {
      id: 1,
      title: 'End-Semester Examination Schedule & Regulations 2026',
      description:
        'The mid-semester and end-semester theory & practical examinations for IV Semester students are scheduled to begin from September 02, 2026. Hall tickets will be issued to all students satisfying 75% minimum attendance requirement.',
      publish_date: '2026-08-15',
      category: 'Exam',
    },
    {
      id: 2,
      title: 'Submission of Condonation Fee for Attendance Defaulters',
      description:
        'Students having attendance between 65% and 74.9% must submit formal medical/OD condonation applications approved by their HOD along with condonation fee payment receipt prior to August 30, 2026.',
      publish_date: '2026-08-18',
      category: 'Academic',
    },
    {
      id: 3,
      title: 'Campus Recruitment Drive — Tata Consultancy Services (TCS)',
      description:
        'Registration is open for TCS Ninja & Digital hiring drive for 2026 passing out batch. Interested CSE/IT/ECE students with min CGPA 6.0 and zero active backlogs can register on the Placement Portal.',
      publish_date: '2026-08-19',
      category: 'Placement',
    },
    {
      id: 4,
      title: 'National Level Technical Symposium — SmartTech 2026',
      description:
        'Annual inter-college technical festival featuring hackathons, paper presentations, and AI robotics challenges. Participants can claim 2 days of OD upon submission of participation certificate.',
      publish_date: '2026-08-12',
      category: 'General',
    },
  ];

  const list = circulars && circulars.length > 0 ? circulars : defaultCirculars;

  const filtered = useMemo(() => {
    return list.filter((item) => {
      const matchesSearch =
        item.title.toLowerCase().includes(search.toLowerCase()) ||
        item.description.toLowerCase().includes(search.toLowerCase());
      const matchesCategory =
        categoryFilter === 'all' || item.category.toLowerCase() === categoryFilter.toLowerCase();
      return matchesSearch && matchesCategory;
    });
  }, [list, search, categoryFilter]);

  if (isLoading) {
    return <div className="h-64 rounded-2xl bg-slate-200 dark:bg-white/5 animate-pulse" />;
  }

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      {/* Search & Filter Header */}
      <GlassCard className={`p-4 ${cardToneClass}`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search circulars, notices, or keywords..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className={`w-full pl-9 ${inputClass}`}
            />
          </div>

          <div className="flex items-center gap-2 overflow-x-auto scrollbar-hide pb-1 md:pb-0">
            {['all', 'Academic', 'Exam', 'Placement', 'General'].map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setCategoryFilter(cat)}
                className={`px-3 py-1.5 rounded-full font-sora font-semibold text-xs whitespace-nowrap transition-all cursor-pointer ${
                  categoryFilter === cat
                    ? 'bg-[#6366f1] text-white shadow-md'
                    : 'bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-400 border border-slate-200 dark:border-white/10 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {cat === 'all' ? 'All Notices' : cat}
              </button>
            ))}
          </div>
        </div>
      </GlassCard>

      {/* Circulars List */}
      <div className="space-y-4 font-mono">
        {filtered.length === 0 ? (
          <GlassCard className={`p-8 text-center text-slate-500 ${cardToneClass}`}>
            <Bell className="size-icon-state mx-auto mb-2 opacity-40 text-slate-400" />
            <p className="text-xs font-medium">No official circulars match your query</p>
          </GlassCard>
        ) : (
          filtered.map((item) => (
            <GlassCard
              key={item.id}
              className={`p-5 hover:border-[#0ea5e9]/40 transition-all cursor-pointer ${cardToneClass}`}
              onClick={() => setSelectedCircular(item)}
            >
              <div className="flex items-start justify-between gap-4">
                <div className="space-y-2 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Badge variant="info" label={item.category} />
                    <span className="text-xs text-slate-500 flex items-center gap-1 font-mono">
                      <Calendar className="w-3.5 h-3.5 text-[#0ea5e9]" />
                      {item.publish_date}
                    </span>
                  </div>
                  <h3 className="font-sora font-bold text-slate-900 dark:text-white text-base hover:text-[#0ea5e9] transition-colors">
                    {item.title}
                  </h3>
                  <p className="text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">{item.description}</p>
                </div>
                <ChevronRight className="w-5 h-5 text-slate-400 shrink-0 self-center" />
              </div>
            </GlassCard>
          ))
        )}
      </div>

      {/* Modal Detail View */}
      {selectedCircular && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 p-6 shadow-2xl space-y-4 text-slate-900 dark:text-white">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <Badge variant="info" label={selectedCircular.category} />
                <span className="text-xs text-slate-500 font-mono">{selectedCircular.publish_date}</span>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCircular(null)}
                className="text-slate-400 hover:text-slate-900 dark:hover:text-white cursor-pointer"
              >
                ✕
              </button>
            </div>
            <h3 className="font-sora font-bold text-lg text-slate-900 dark:text-white">{selectedCircular.title}</h3>
            <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed font-mono whitespace-pre-wrap">{selectedCircular.description}</p>
            <div className="flex justify-end pt-3 border-t border-slate-200 dark:border-white/10">
              <button
                type="button"
                onClick={() => setSelectedCircular(null)}
                className="px-4 py-2 rounded-lg bg-slate-100 dark:bg-white/10 text-xs font-semibold text-slate-800 dark:text-white hover:bg-slate-200 cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
