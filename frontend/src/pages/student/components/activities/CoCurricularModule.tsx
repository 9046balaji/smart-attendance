import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import Modal from '@/components/ui/Modal';
import { Award, Trophy, Plus, Download, Upload, Sparkles, Users } from 'lucide-react';
import toast from 'react-hot-toast';

export interface ActivityItem {
  id: string;
  title: string;
  category: 'Technical' | 'Cultural' | 'Sports' | 'Social Service' | 'Others';
  event_name: string;
  date: string;
  level: 'College' | 'District' | 'State' | 'National' | 'International';
  points: number;
  status: 'approved' | 'pending' | 'rejected';
  approved_by?: string;
  rejection_reason?: string;
}

const MOCK_ACTIVITIES: ActivityItem[] = [
  {
    id: 'act-1',
    title: '1st Place Winner - AI Vision Hackathon',
    category: 'Technical',
    event_name: 'Smart India Hackathon 2026',
    date: '2026-08-12',
    level: 'National',
    points: 50,
    status: 'approved',
    approved_by: 'Dr. K. Srinivas (HOD CSE)',
  },
  {
    id: 'act-2',
    title: 'Paper Presentation on FAISS Vector Indexing',
    category: 'Technical',
    event_name: 'IEEE National Conference',
    date: '2026-08-05',
    level: 'State',
    points: 30,
    status: 'approved',
    approved_by: 'Prof. M. Venu',
  },
  {
    id: 'act-3',
    title: 'NSS Blood Donation Drive Volunteer',
    category: 'Social Service',
    event_name: 'VFSTR Youth NSS Cell',
    date: '2026-08-18',
    level: 'College',
    points: 20,
    status: 'pending',
  },
  {
    id: 'act-4',
    title: 'Inter-College Basketball Championship',
    category: 'Sports',
    event_name: 'Vignan Sports Fest 2026',
    date: '2026-07-28',
    level: 'District',
    points: 15,
    status: 'rejected',
    rejection_reason: 'Certificate scan missing official referee stamp.',
  },
];

const MOCK_LEADERBOARD = [
  { rank: 1, name: 'Sravani P', points: 145, section: 'CSE-AI/ML' },
  { rank: 2, name: 'Karthik V', points: 130, section: 'CSE-AI/ML' },
  { rank: 3, name: 'Balaji R (You)', points: 100, section: 'CSE-AI/ML', isUser: true },
  { rank: 4, name: 'Ananya Sharma', points: 90, section: 'CSE-AI/ML' },
  { rank: 5, name: 'Rohit Verma', points: 85, section: 'CSE-AI/ML' },
];

export default function CoCurricularModule() {
  const [activities, setActivities] = useState<ActivityItem[]>(MOCK_ACTIVITIES);
  const [activeTab, setActiveTab] = useState<'approved' | 'pending' | 'rejected'>('approved');
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);

  // Form State
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState<'Technical' | 'Cultural' | 'Sports' | 'Social Service' | 'Others'>('Technical');
  const [eventName, setEventName] = useState('');
  const [eventDate, setEventDate] = useState('2026-08-20');
  const [eventLevel, setEventLevel] = useState<'College' | 'District' | 'State' | 'National' | 'International'>('National');
  const [proofFile, setProofFile] = useState<string | null>(null);

  const totalPoints = activities.filter((a) => a.status === 'approved').reduce((sum, a) => sum + a.points, 0);
  const requiredPoints = 120;
  const filteredActivities = activities.filter((a) => a.status === activeTab);

  const handleAddActivity = (e: React.FormEvent) => {
    e.preventDefault();
    const newAct: ActivityItem = {
      id: `act-${Date.now()}`,
      title,
      category,
      event_name: eventName,
      date: eventDate,
      level: eventLevel,
      points: eventLevel === 'National' ? 40 : 20,
      status: 'pending',
    };

    setActivities([newAct, ...activities]);
    toast.success('Activity submitted! Sent to Faculty Advisor for review.');
    setIsAddModalOpen(false);
    setActiveTab('pending');
  };

  const exportPortfolioPDF = () => {
    toast.success('Exported "Balaji_Activity_Portfolio_2026.pdf"');
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Top Banner & Quick Stats */}
      <GlassCard className="p-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Trophy className="size-icon-section text-amber-500" />
              <h2 className="text-xl font-sora font-bold">Co-Curricular & Activity Points</h2>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">
              Track hackathons, paper presentations, sports, and NSS credits for degree award.
            </p>
          </div>

          {/* Points Progress Ring Counter */}
          <div className="flex items-center gap-4 bg-slate-100 dark:bg-white/5 p-4 rounded-2xl border border-slate-200 dark:border-white/10 shrink-0">
            <div className="relative w-16 h-16 flex items-center justify-center">
              <svg className="w-full h-full transform -rotate-90" viewBox="0 0 36 36">
                <path className="text-slate-300 dark:text-slate-800" strokeWidth="3.5" stroke="currentColor" fill="none" d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" />
                <path
                  className="text-amber-500"
                  strokeDasharray={`${Math.min((totalPoints / requiredPoints) * 100, 100)}, 100`}
                  strokeWidth="3.5"
                  strokeLinecap="round"
                  stroke="currentColor"
                  fill="none"
                  d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                />
              </svg>
              <span className="absolute text-xs font-extrabold font-mono">{totalPoints}</span>
            </div>

            <div>
              <div className="text-xs font-mono text-slate-500 dark:text-slate-400">Total Points Earned</div>
              <div className="text-sm font-bold font-sora">{totalPoints} / {requiredPoints} Pts</div>
              <div className="text-[11px] font-mono text-emerald-600 dark:text-[#00E896]">#3 Rank in Section</div>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 mt-6 pt-4 border-t border-slate-200 dark:border-white/10">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setIsAddModalOpen(true)}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs cursor-pointer shadow-md hover:scale-[1.02] transition-all"
            >
              <Plus className="w-4 h-4" /> Add New Activity
            </button>

            <button
              type="button"
              onClick={exportPortfolioPDF}
              className="flex items-center gap-2 px-4 py-2 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 hover:bg-slate-200 dark:hover:bg-white/10 text-xs font-sora font-semibold text-slate-800 dark:text-slate-200 cursor-pointer"
            >
              <Download className="w-4 h-4 text-amber-500" /> Export Portfolio PDF
            </button>
          </div>
        </div>
      </GlassCard>

      {/* Main Grid: Activity List + Section Leaderboard */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left 8 Cols: Activities List */}
        <div className="lg:col-span-8 space-y-4">
          <GlassCard className="p-4">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <Award className="w-5 h-5 text-indigo-500" />
                <h3 className="text-base font-sora font-bold">My Submissions</h3>
              </div>

              {/* Status Tabs */}
              <div className="flex items-center gap-1 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10">
                {(['approved', 'pending', 'rejected'] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setActiveTab(tab)}
                    className={`px-3 py-1 rounded-lg text-xs font-mono capitalize transition-all cursor-pointer ${
                      activeTab === tab
                        ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 font-bold shadow-xs'
                        : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {tab} ({activities.filter((a) => a.status === tab).length})
                  </button>
                ))}
              </div>
            </div>

            {/* List View */}
            <div className="space-y-3 mt-4">
              {filteredActivities.length ? (
                filteredActivities.map((act) => (
                  <div
                    key={act.id}
                    className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs font-mono"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 dark:text-white text-sm font-sora">{act.title}</span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] bg-indigo-500/15 text-indigo-600 dark:text-indigo-400 border border-indigo-500/30">
                          {act.category}
                        </span>
                      </div>
                      <div className="text-slate-500 dark:text-slate-400">
                        {act.event_name} • {act.level} Level • {act.date}
                      </div>
                      {act.approved_by && (
                        <div className="text-[11px] text-emerald-600 dark:text-[#00E896]">
                          ✓ Approved by: {act.approved_by}
                        </div>
                      )}
                      {act.rejection_reason && (
                        <div className="text-[11px] text-rose-500">
                          ⚠️ Rejection Reason: {act.rejection_reason}
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <span className="px-3 py-1 rounded-xl bg-amber-500/15 text-amber-600 dark:text-amber-400 font-bold text-xs border border-amber-500/30">
                        +{act.points} Pts
                      </span>
                    </div>
                  </div>
                ))
              ) : (
                <div className="py-10 text-center text-slate-500 font-mono text-xs">
                  No {activeTab} activities recorded yet.
                </div>
              )}
            </div>
          </GlassCard>
        </div>

        {/* Right 4 Cols: Section Leaderboard */}
        <div className="lg:col-span-4 space-y-4">
          <GlassCard className="p-6">
            <div className="flex items-center gap-2 mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
              <Users className="w-5 h-5 text-[#0ea5e9]" />
              <h3 className="text-base font-sora font-bold">Section Leaderboard</h3>
            </div>

            <div className="space-y-3 font-mono text-xs">
              {MOCK_LEADERBOARD.map((item) => (
                <div
                  key={item.rank}
                  className={`p-3 rounded-xl flex items-center justify-between border ${
                    item.isUser
                      ? 'bg-gradient-to-r from-[#6366f1]/20 to-[#0ea5e9]/20 border-[#0ea5e9] font-bold text-slate-900 dark:text-white'
                      : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <span className={`w-6 h-6 rounded-full flex items-center justify-center font-extrabold text-[11px] ${
                      item.rank === 1 ? 'bg-amber-400 text-slate-950' : item.rank === 2 ? 'bg-slate-300 text-slate-950' : 'bg-slate-700 text-white'
                    }`}>
                      #{item.rank}
                    </span>
                    <span>{item.name}</span>
                  </div>

                  <span className="text-amber-500 font-bold">{item.points} Pts</span>
                </div>
              ))}
            </div>
          </GlassCard>
        </div>
      </div>

      {/* Modal: Add New Activity */}
      <Modal isOpen={isAddModalOpen} onClose={() => setIsAddModalOpen(false)} title="Log New Co-Curricular Activity">
        <form onSubmit={handleAddActivity} className="space-y-4 text-xs font-mono">
          <div>
            <label className="block text-slate-600 dark:text-slate-400 mb-1">ACTIVITY TITLE</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. 1st Place Winner in Smart India Hackathon"
              className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-600 dark:text-slate-400 mb-1">CATEGORY</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value as 'Technical' | 'Cultural' | 'Sports' | 'Social Service' | 'Others')}
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              >
                <option value="Technical" className="bg-white dark:bg-slate-900">Technical</option>
                <option value="Cultural" className="bg-white dark:bg-slate-900">Cultural</option>
                <option value="Sports" className="bg-white dark:bg-slate-900">Sports</option>
                <option value="Social Service" className="bg-white dark:bg-slate-900">Social Service</option>
                <option value="Others" className="bg-white dark:bg-slate-900">Others</option>
              </select>
            </div>

            <div>
              <label className="block text-slate-600 dark:text-slate-400 mb-1">EVENT LEVEL</label>
              <select
                value={eventLevel}
                onChange={(e) => setEventLevel(e.target.value as 'College' | 'District' | 'State' | 'National' | 'International')}
                className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              >
                <option value="College" className="bg-white dark:bg-slate-900">College</option>
                <option value="District" className="bg-white dark:bg-slate-900">District</option>
                <option value="State" className="bg-white dark:bg-slate-900">State</option>
                <option value="National" className="bg-white dark:bg-slate-900">National</option>
                <option value="International" className="bg-white dark:bg-slate-900">International</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-slate-600 dark:text-slate-400 mb-1">EVENT / ORGANIZER NAME</label>
            <input
              type="text"
              value={eventName}
              onChange={(e) => setEventName(e.target.value)}
              placeholder="e.g. IEEE Chapter / Vignan Sports Fest"
              className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              required
            />
          </div>

          <div>
            <label className="block text-slate-600 dark:text-slate-400 mb-1">EVENT DATE</label>
            <input
              type="date"
              value={eventDate}
              onChange={(e) => setEventDate(e.target.value)}
              className="w-full p-2.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-900 dark:text-white"
              required
            />
          </div>

          <div>
            <label className="block text-slate-600 dark:text-slate-400 mb-1">PROOF CERTIFICATE (JPG/PNG/PDF)</label>
            <label className="flex items-center justify-center gap-2 p-3 rounded-xl border-2 border-dashed border-slate-300 dark:border-white/15 bg-slate-100 dark:bg-white/[0.02] cursor-pointer">
              <Upload className="w-4 h-4 text-[#0ea5e9]" />
              <span>{proofFile ? `Attached: ${proofFile}` : 'Upload official certificate scan'}</span>
              <input type="file" onChange={(e) => e.target.files?.[0] && setProofFile(e.target.files[0].name)} className="hidden" />
            </label>
          </div>

          <button
            type="submit"
            className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs flex items-center justify-center gap-2 cursor-pointer shadow-md"
          >
            <Sparkles className="w-4 h-4" /> Submit Activity for Approval
          </button>
        </form>
      </Modal>
    </div>
  );
}
