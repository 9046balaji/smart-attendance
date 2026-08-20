import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import { BookOpen, Clock, CheckCircle2, AlertOctagon, FileText, Calendar, MessageSquare, ExternalLink } from 'lucide-react';
import toast from 'react-hot-toast';

export interface AssignmentRecord {
  id: string;
  subject_code: string;
  subject_name: string;
  title: string;
  due_date: string;
  time_remaining: string;
  status: 'pending' | 'submitted' | 'graded' | 'overdue';
  marks_obtained?: number;
  max_marks?: number;
  teacher_feedback?: string;
}

export interface ExamRecord {
  id: string;
  subject_code: string;
  subject_name: string;
  exam_type: 'Mid-1 Exam' | 'Mid-2 Exam' | 'End Semester Practical';
  date: string;
  time: string;
  venue: string;
  syllabus: string;
}

const MOCK_ASSIGNMENTS: AssignmentRecord[] = [
  {
    id: 'asgn-1',
    subject_code: 'CS401',
    subject_name: 'Deep Learning & Neural Networks',
    title: 'Assignment 2: PyTorch CNN Architecture for SCRFD Face Detection',
    due_date: '2026-08-23',
    time_remaining: 'Due in 3 days',
    status: 'pending',
    max_marks: 20,
  },
  {
    id: 'asgn-2',
    subject_code: 'CS403',
    subject_name: 'Vector Databases & FAISS Indexing',
    title: 'Lab Report 3: Benchmark L2 vs Cosine Similarity in FAISS 512-D',
    due_date: '2026-08-19',
    time_remaining: 'Submitted on Aug 19',
    status: 'submitted',
    max_marks: 15,
  },
  {
    id: 'asgn-3',
    subject_code: 'CS402',
    subject_name: 'Computer Vision & SCRFD Detection',
    title: 'Assignment 1: Bounding Box Intersection over Union (IoU)',
    due_date: '2026-08-10',
    time_remaining: 'Graded',
    status: 'graded',
    marks_obtained: 19,
    max_marks: 20,
    teacher_feedback: 'Excellent IoU calculation logic. Well documented code!',
  },
  {
    id: 'asgn-4',
    subject_code: 'CS405',
    subject_name: 'Natural Language Processing & LLMs',
    title: 'Assignment 1: Fine-tuning Llama-3 LoRA Adapters',
    due_date: '2026-08-12',
    time_remaining: 'Overdue by 8 days',
    status: 'overdue',
    max_marks: 20,
  },
];

const MOCK_EXAMS: ExamRecord[] = [
  {
    id: 'ex-1',
    subject_code: 'CS401',
    subject_name: 'Deep Learning & Neural Networks',
    exam_type: 'Mid-2 Exam',
    date: '2026-09-02',
    time: '10:00 AM - 12:00 PM',
    venue: 'Hall 302, Main Academic Block',
    syllabus: 'Convolutional Networks, Backpropagation, Transfer Learning, MobileFaceNet',
  },
  {
    id: 'ex-2',
    subject_code: 'CS402',
    subject_name: 'Computer Vision & SCRFD Detection',
    exam_type: 'Mid-2 Exam',
    date: '2026-09-04',
    time: '02:00 PM - 04:00 PM',
    venue: 'Hall 204, Main Academic Block',
    syllabus: 'SCRFD Face Detection, Anchor Boxes, Feature Pyramid Networks (FPN)',
  },
];

export default function AssignmentsTracker() {
  const [activeTab, setActiveTab] = useState<'pending' | 'submitted' | 'graded' | 'overdue'>('pending');
  const filteredAssignments = MOCK_ASSIGNMENTS.filter((a) => a.status === activeTab);

  const addToCalendar = (exam: ExamRecord) => {
    toast.success(`Exported "${exam.subject_code} ${exam.exam_type}" to device calendar (.ics)`);
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      {/* Assignments Section */}
      <GlassCard className="p-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-200 dark:border-white/10">
          <div className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-indigo-500" />
            <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Assignments Tracker</h3>
          </div>

          {/* Filter Tabs */}
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-white/5 p-1 rounded-xl border border-slate-200 dark:border-white/10">
            {(['pending', 'submitted', 'graded', 'overdue'] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setActiveTab(tab)}
                className={`px-3 py-1.5 rounded-lg font-mono capitalize transition-all cursor-pointer ${
                  activeTab === tab
                    ? 'bg-[#6366f1] text-white font-bold shadow-xs'
                    : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {tab} ({MOCK_ASSIGNMENTS.filter((a) => a.status === tab).length})
              </button>
            ))}
          </div>
        </div>

        {/* Assignment Cards List */}
        <div className="space-y-3 mt-4">
          {filteredAssignments.length ? (
            filteredAssignments.map((item) => (
              <div
                key={item.id}
                className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-indigo-600 dark:text-indigo-400">{item.subject_code}</span>
                    <span className="text-slate-500">•</span>
                    <span className="font-sora font-bold text-slate-900 dark:text-white">{item.title}</span>
                  </div>

                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase flex items-center gap-1 ${
                      item.status === 'pending'
                        ? 'bg-amber-500/20 text-amber-500 border border-amber-500/30'
                        : item.status === 'submitted'
                        ? 'bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 border border-cyan-500/30'
                        : item.status === 'graded'
                        ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30'
                        : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'
                    }`}
                  >
                    {item.status === 'pending' && <Clock className="w-3 h-3" />}
                    {item.status === 'graded' && <CheckCircle2 className="w-3 h-3" />}
                    {item.status === 'overdue' && <AlertOctagon className="w-3 h-3" />}
                    {item.time_remaining}
                  </span>
                </div>

                {item.teacher_feedback && (
                  <div className="p-2.5 rounded-xl bg-slate-200 dark:bg-slate-900/80 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300 text-[11px] flex items-start gap-2">
                    <MessageSquare className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                    <div>
                      <strong className="text-emerald-600 dark:text-[#00E896]">Marks: {item.marks_obtained}/{item.max_marks}</strong> — Feedback: {item.teacher_feedback}
                    </div>
                  </div>
                )}
              </div>
            ))
          ) : (
            <div className="py-8 text-center text-slate-500">
              No assignments currently in {activeTab} status.
            </div>
          )}
        </div>
      </GlassCard>

      {/* Tests & Exam Schedule Section */}
      <GlassCard className="p-6">
        <div className="flex items-center justify-between mb-4 pb-3 border-b border-slate-200 dark:border-white/10">
          <div className="flex items-center gap-2">
            <Calendar className="w-5 h-5 text-[#0ea5e9]" />
            <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Upcoming Tests & Exam Schedule</h3>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {MOCK_EXAMS.map((exam) => (
            <div key={exam.id} className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-bold text-[#0ea5e9] text-sm">{exam.subject_code} — {exam.exam_type}</span>
                <button
                  type="button"
                  onClick={() => addToCalendar(exam)}
                  className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-white/10 bg-slate-200 dark:bg-white/5 hover:bg-slate-300 dark:hover:bg-white/10 text-[11px] text-slate-800 dark:text-slate-200 cursor-pointer flex items-center gap-1"
                >
                  <ExternalLink className="w-3 h-3 text-[#0ea5e9]" /> Add to Cal
                </button>
              </div>

              <div className="text-slate-800 dark:text-slate-200 font-bold">{exam.subject_name}</div>
              <div className="text-slate-500">Date: {exam.date} ({exam.time})</div>
              <div className="text-slate-500">Venue: {exam.venue}</div>
              <div className="text-[11px] text-slate-600 dark:text-slate-400 pt-1 border-t border-slate-200 dark:border-white/5">
                Syllabus: {exam.syllabus}
              </div>
            </div>
          ))}
        </div>
      </GlassCard>
    </div>
  );
}
