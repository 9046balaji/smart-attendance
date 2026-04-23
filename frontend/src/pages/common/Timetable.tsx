import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Upload, Settings, Clock, RefreshCw, BookOpen, Dice5 } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useTimetable } from '@/hooks/useTimetable';
import { useHolidays } from '@/hooks/useHolidays';
import { TimetableUploadModal } from '@/components/timetable/TimetableUploadModal';
import { useQueryClient } from '@tanstack/react-query';
import { sampleACSETimetable } from '@/data/sampleTimetableData';

const DAY_CODES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const;
const HOURS = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00'] as const;

function getMonday(date: Date): Date {
  const day = date.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  const monday = new Date(date);
  monday.setDate(date.getDate() + diff);
  monday.setHours(0, 0, 0, 0);
  return monday;
}

export const Timetable = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [branch, setBranch] = useState('AI');
  const [year, setYear] = useState('1');
  const [section, setSection] = useState('A');
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [showSampleData, setShowSampleData] = useState(true);
  const [showRandomData, setShowRandomData] = useState(false);
  const [randomTimetable, setRandomTimetable] = useState<any[]>([]);
  
  const { data: scheduleData, isLoading, isFetching } = useTimetable(branch, year, section);
  const { holidays, isExamPeriod, getHolidaysOnDate } = useHolidays();
  
  // Generate random timetable
  const generateRandomTimetable = () => {
    const subjects = ['Mathematics', 'Computer Programming', 'Physics', 'Data Structures', 'English', 
                      'Database Systems', 'Statistics', 'Algorithms', 'Operating Systems', 'Web Development',
                      'Software Engineering', 'Chemistry', 'Electronics', 'Mechanics', 'Economics'];
    const subjectCodes = ['MAT101', 'CS101', 'PHY101', 'CS102', 'ENG101', 'CS103', 'MAT102', 'CS104', 
                          'CS105', 'CS106', 'CS107', 'CHEM101', 'EC101', 'ME101', 'ECO101'];
    const rooms = ['R101', 'R102', 'R103', 'R104', 'R105', 'R106', 'LAB1', 'LAB2', 'LAB3', 'LAB4'];
    const faculties = ['Dr. Smith', 'Mr. Johnson', 'Dr. Williams', 'Ms. Davis', 'Mrs. Brown', 
                       'Mr. Wilson', 'Dr. Taylor', 'Mr. Anderson', 'Dr. Martinez', 'Ms. Garcia', 'Mr. Lee'];
    
    const slots: any[] = [];
    const periodMap = new Map<string, number>();
    
    // Generate 10-15 random slots
    const numSlots = Math.floor(Math.random() * 6) + 10;
    
    for (let i = 0; i < numSlots; i++) {
      const day = Math.floor(Math.random() * 5) + 1; // Mon-Fri
      const period = Math.floor(Math.random() * 6) + 1;
      const periodKey = `${day}-${period}`;
      
      // Avoid duplicate periods
      if (periodMap.has(periodKey)) continue;
      periodMap.set(periodKey, period);
      
      const isLab = Math.random() > 0.6;
      const subjectIdx = Math.floor(Math.random() * subjects.length);
      const startHour = 9 + Math.floor(Math.random() * 7); // 9:00 to 15:00
      const startMinutes = [0, 30][Math.floor(Math.random() * 2)] as 0 | 30;
      const duration = isLab ? 90 : 50;
      const endMinutes = startMinutes + duration;
      const endHour = startHour + Math.floor(endMinutes / 60);
      const finalStartMinutes = startMinutes % 60;
      const finalEndMinutes = endMinutes % 60;
      
      slots.push({
        id: `random-${i}`,
        department: branch,
        year: parseInt(year),
        section: section,
        day_of_week: day,
        period: period,
        start_time: `${String(startHour).padStart(2, '0')}:${String(finalStartMinutes).padStart(2, '0')}:00`,
        end_time: `${String(endHour).padStart(2, '0')}:${String(finalEndMinutes).padStart(2, '0')}:00`,
        subject_code: subjectCodes[subjectIdx],
        subject_name: subjects[subjectIdx],
        room_id: rooms[Math.floor(Math.random() * rooms.length)],
        faculty_name: faculties[Math.floor(Math.random() * faculties.length)],
        is_lab: isLab
      });
    }
    
    setRandomTimetable(slots);
    setShowRandomData(true);
  };
  
  // Use random data if enabled, then sample data, otherwise use API data
  const timetableSlots = useMemo(() => {
    if (showRandomData) {
      return randomTimetable;
    }
    if (showSampleData) {
      return sampleACSETimetable.filter(slot => 
        slot.department === branch && 
        slot.year === parseInt(year) && 
        slot.section === section
      );
    }
    return scheduleData ?? [];
  }, [scheduleData, branch, year, section, showSampleData, showRandomData, randomTimetable]);

  const branches = ['CS', 'AI', 'CY', 'DS', 'CB', 'IT', 'BM', 'EE', 'EC', 'ME', 'CH', 'CE', 'RA', 'TT', 'BT', 'BI', 'FT', 'AG'];

  const weekStart = useMemo(() => getMonday(new Date()), []);
  const weekDates = useMemo(
    () => DAY_CODES.map((_, idx) => {
      const date = new Date(weekStart);
      date.setDate(weekStart.getDate() + idx);
      return date;
    }),
    [weekStart]
  );

  const today = new Date();
  const todayHolidays = getHolidaysOnDate(today);
  const todayIsExamFreeze = isExamPeriod(today);
  const todayIsBlocked = todayHolidays.length > 0 || todayIsExamFreeze;
  const todayBlockReason = todayIsExamFreeze
    ? 'Exam period'
    : todayHolidays.length > 0
      ? `Holiday: ${todayHolidays[0].name}`
      : '';

  const slotMap = useMemo(() => {
    const map = new Map<string, { name: string; type: 'L' | 'P' | 'T' }>();
    for (const slot of timetableSlots) {
      const dayIdx = slot.day_of_week - 1;
      if (dayIdx < 0 || dayIdx >= DAY_CODES.length) continue;
      const dayCode = DAY_CODES[dayIdx];
      const hour = slot.start_time.slice(0, 5);
      const type: 'L' | 'P' | 'T' = slot.is_lab ? 'P' : 'L';
      map.set(`${dayCode}-${hour}`, {
        name: slot.subject_name ?? slot.subject_code,
        type,
      });
    }
    return map;
  }, [timetableSlots]);

  const handleUploadSuccess = () => {
    // Invalidate and refetch timetable data
    queryClient.invalidateQueries({ queryKey: ['timetable'] });
  };

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Timetable Management" 
        subtitle="View and manage class schedules for all branches"
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              disabled={todayIsBlocked}
              title={todayIsBlocked ? `Session creation blocked: ${todayBlockReason}` : 'Create sessions'}
              onClick={() => navigate('/sessions')}
            >
              Create Session
            </Button>
            <Button 
              variant="secondary"
              onClick={() => setIsUploadModalOpen(true)}
            >
              <Upload className="mr-2 h-4 w-4"/> Import Timetable
            </Button>
          </div>
        }
      />

      {/* Upload Modal */}
      <TimetableUploadModal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        onSuccess={handleUploadSuccess}
      />

      <div className="glass p-5 flex flex-wrap gap-4 items-end">
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Branch</label>
          <select value={branch} onChange={e => setBranch(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm min-w-[120px]">
            {branches.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Year</label>
          <select value={year} onChange={e => setYear(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm">
            <option value="1">1st Year</option>
            <option value="2">2nd Year</option>
            <option value="3">3rd Year</option>
            <option value="4">4th Year</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Section</label>
          <select value={section} onChange={e => setSection(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm">
            <option value="A">Section A</option>
            <option value="B">Section B</option>
            <option value="C">Section C</option>
          </select>
        </div>
        <div className="flex-1" />
        {isFetching && <RefreshCw className="animate-spin text-cyan w-5 h-5 mr-4" />}
        <Button variant="secondary" onClick={() => setShowSampleData(!showSampleData)} title="Toggle sample ACSE timetable data">
          <BookOpen className={`mr-2 h-4 w-4 ${showSampleData ? 'text-cyan' : ''}`} />
          {showSampleData ? 'Show Live Data' : 'Show ACSE Sample'}
        </Button>
        <Button variant="secondary" onClick={generateRandomTimetable} title="Generate random timetable for selected branch/year/section">
          <Dice5 className="mr-2 h-4 w-4" /> Random Timetable
        </Button>
        <Button variant="secondary" onClick={() => setShowRandomData(false)} title="Clear random timetable" disabled={!showRandomData}>
          <RefreshCw className="mr-2 h-4 w-4" /> Clear Random
        </Button>
        <Button variant="secondary"><Settings className="mr-2 h-4 w-4" /> Config</Button>
      </div>

      <div className="glass overflow-x-auto relative min-h-[400px]">
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center bg-navy/50 backdrop-blur-sm z-10 rounded-2xl">
             <RefreshCw className="animate-spin text-cyan w-8 h-8" />
          </div>
        ) : null}
        
        <div className="min-w-[800px]">
          <div className="grid grid-cols-9 border-b border-white/10 text-muted uppercase tracking-wider text-xs font-medium bg-white/5">
            <div className="p-4 text-center border-r border-white/10">Day / Time</div>
            {HOURS.map((h) => <div key={h} className="p-4 text-center border-r border-white/10 last:border-0"><Clock className="inline-block w-3 h-3 mr-1"/>{h}</div>)}
          </div>
          {DAY_CODES.map((day, dayIdx) => {
            const dayDate = weekDates[dayIdx];
            const dayHolidays = getHolidaysOnDate(dayDate);
            const dayIsExamFreeze = isExamPeriod(dayDate);
            const dayIsBlocked = dayHolidays.length > 0 || dayIsExamFreeze;
            const dayLabel = dayDate.toLocaleDateString(undefined, { day: '2-digit', month: 'short' });
            const holidayLabel = dayIsExamFreeze
              ? 'Exam period'
              : dayHolidays.length > 0
                ? `Holiday: ${dayHolidays[0].name}`
                : null;

            return (
            <div key={day} className="grid grid-cols-9 border-b border-white/10 last:border-0">
              <div className="p-4 font-sora font-semibold flex items-center justify-center border-r border-white/10 bg-white/[0.02]">
                <div className="text-center">
                  <p>{day}</p>
                  <p className="text-[10px] text-slate-500 mt-0.5">{dayLabel}</p>
                </div>
              </div>
              {HOURS.map((h, hourIdx) => {
                const cell = slotMap.get(`${day}-${h}`);
                return (
                  <div
                    key={h}
                    className={`p-2 border-r border-white/10 last:border-0 min-h-[80px] ${dayIsBlocked ? 'bg-slate-900/60' : ''}`}
                    title={dayIsBlocked && holidayLabel ? `${holidayLabel} - session creation disabled` : undefined}
                  >
                     <AnimatePresence>
                     {dayIsBlocked ? (
                        <motion.div initial={{opacity:0, scale:0.95}} animate={{opacity:1, scale:1}} exit={{opacity:0, scale:0.95}} className="h-full rounded-lg p-2 border border-slate-600/60 bg-slate-800/50 text-slate-300">
                          {hourIdx === 0 && holidayLabel ? (
                            <>
                              <div className="text-xs font-semibold mb-1">{holidayLabel}</div>
                              <div className="text-[10px] text-slate-400">Regular timetable slots are suspended.</div>
                            </>
                          ) : (
                            <div className="text-[10px] text-slate-400">No sessions</div>
                          )}
                        </motion.div>
                     ) : cell ? (
                        <motion.div initial={{opacity:0, scale:0.95}} animate={{opacity:1, scale:1}} exit={{opacity:0, scale:0.95}} className={`h-full rounded-lg p-2 
                           ${cell.type === 'L' ? 'bg-cyan/10 border border-cyan/20' : 
                             cell.type === 'P' ? 'bg-violet/10 border border-violet/20' : 
                             'bg-success/10 border border-success/20'}
                        `}>
                           <div className="text-xs font-semibold text-black mb-1">{cell.name}</div>
                           <div className={`inline-flex items-center justify-center px-1.5 py-0.5 rounded text-[10px] font-bold
                               ${cell.type === 'L' ? 'bg-cyan/20 text-cyan' : 
                                 cell.type === 'P' ? 'bg-violet/20 text-violet' : 
                                 'bg-success/20 text-success'}
                           `}>
                             {cell.type === 'L' ? 'Lecture' : cell.type === 'P' ? 'Practical' : 'Tutorial'}
                           </div>
                        </motion.div>
                     ) : null}
                     </AnimatePresence>
                  </div>
                )
              })}
            </div>
          )})}
        </div>
      </div>

      <div className="rounded-xl border border-white/10 bg-white/5 p-3 text-xs text-slate-300">
        <p className="font-semibold mb-2">Holiday Legend</p>
        <div className="flex flex-wrap gap-3">
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-slate-700 border border-slate-500" />Holiday / Exam freeze cell</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-cyan/30 border border-cyan/40" />Lecture slot</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-violet/30 border border-violet/40" />Practical slot</span>
          <span className="inline-flex items-center"><span className="w-3 h-3 rounded mr-2 bg-success/30 border border-success/40" />Tutorial slot</span>
        </div>
        <p className="text-[11px] text-slate-500 mt-2">
          {showRandomData 
            ? `Showing randomly generated timetable (${timetableSlots.length} slots). Click "Clear Random" to return to other data sources.` 
            : showSampleData 
              ? `Showing ACSE Sample Timetable (${timetableSlots.length} slots loaded). Toggle to show live data from API.` 
              : `Loaded ${holidays.length} holiday records from API.`}
        </p>
      </div>
    </div>
  )
}
