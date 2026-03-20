import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Upload, Settings, Clock, RefreshCw } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useTimetable } from '@/hooks/useTimetable';

export const Timetable = () => {
  const [branch, setBranch] = useState('AI');
  const [year, setYear] = useState('1');
  const [section, setSection] = useState('A');
  
  const { data: scheduleData, isLoading, isFetching } = useTimetable(branch, year, section);

  const branches = ['CS', 'AI', 'CY', 'DS', 'CB', 'IT', 'BM', 'EE', 'EC', 'ME', 'CH', 'CE', 'RA', 'TT', 'BT', 'BI', 'FT', 'AG'];
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const hours = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00'];

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Timetable Management" 
        subtitle="View and manage class schedules for all branches"
        actions={<Button variant="secondary"><Upload className="mr-2 h-4 w-4"/> Import Timetable</Button>}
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
            {hours.map(h => <div key={h} className="p-4 text-center border-r border-white/10 last:border-0"><Clock className="inline-block w-3 h-3 mr-1"/>{h}</div>)}
          </div>
          {days.map(day => (
            <div key={day} className="grid grid-cols-9 border-b border-white/10 last:border-0">
              <div className="p-4 font-sora font-semibold flex items-center justify-center border-r border-white/10 bg-white/[0.02]">
                {day}
              </div>
              {hours.map(h => {
                const cell = scheduleData?.[day]?.find((c: any) => c.hour === h);
                return (
                  <div key={h} className="p-2 border-r border-white/10 last:border-0 min-h-[80px]">
                     <AnimatePresence>
                     {cell && (
                        <motion.div initial={{opacity:0, scale:0.95}} animate={{opacity:1, scale:1}} exit={{opacity:0, scale:0.95}} className={`h-full rounded-lg p-2 
                           ${cell.type === 'L' ? 'bg-cyan/10 border border-cyan/20' : 
                             cell.type === 'P' ? 'bg-violet/10 border border-violet/20' : 
                             'bg-success/10 border border-success/20'}
                        `}>
                           <div className="text-xs font-semibold text-white mb-1">{cell.name}</div>
                           <div className={`inline-flex items-center justify-center px-1.5 py-0.5 rounded text-[10px] font-bold
                               ${cell.type === 'L' ? 'bg-cyan/20 text-cyan' : 
                                 cell.type === 'P' ? 'bg-violet/20 text-violet' : 
                                 'bg-success/20 text-success'}
                           `}>
                             {cell.type === 'L' ? 'Lecture' : cell.type === 'P' ? 'Practical' : 'Tutorial'}
                           </div>
                        </motion.div>
                     )}
                     </AnimatePresence>
                  </div>
                )
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
