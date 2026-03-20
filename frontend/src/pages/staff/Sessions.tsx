import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Play, Square, Users, Clock, Calendar, Plus, MoreVertical, CheckCircle, Video } from 'lucide-react';
import { format } from 'date-fns';

const MOCK_SESSIONS = [
  { id: "S-101", subject: "Data Structures (CS201)", type: "Lecture", faculty: "Dr. K. Rao", room: "LH-201", startTime: new Date(new Date().setHours(8, 0, 0, 0)), endTime: new Date(new Date().setHours(9, 40, 0, 0)), status: "active", present: 45, total: 60 },
  { id: "S-102", subject: "Operating Systems (CS202)", type: "Lab", faculty: "Prof. S. Gupta", room: "LAB-4", startTime: new Date(new Date().setHours(10, 0, 0, 0)), endTime: new Date(new Date().setHours(12, 0, 0, 0)), status: "scheduled", present: 0, total: 30 },
  { id: "S-100", subject: "Computer Networks (CS301)", type: "Lecture", faculty: "Dr. A. Sharma", room: "LH-305", startTime: new Date(new Date().setHours(9, 0, 0, 0)), endTime: new Date(new Date().setHours(10, 40, 0, 0)), status: "completed", present: 58, total: 60 },
];

export default function Sessions() {
  const [sessions, setSessions] = useState(MOCK_SESSIONS);
  const [filter, setFilter] = useState('all');

  const activeSessions = sessions.filter(s => s.status === 'active').length;

  const toggleSessionStatus = (id: string, currentStatus: string) => {
    setSessions(sessions.map(s => {
      if (s.id === id) {
        if (currentStatus === 'scheduled') return { ...s, status: 'active' };
        if (currentStatus === 'active') return { ...s, status: 'completed' };
      }
      return s;
    }));
  };

  const filteredSessions = sessions.filter(s => filter === 'all' || s.status === filter);

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header */}
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white">Session Management</h1>
            <p className="text-slate-400 mt-1">Control active classes, labs, and monitor streams</p>
          </div>
          <button className="flex items-center px-5 py-2.5 bg-[#00d4ff] hover:bg-[#00d4ff]/90 text-[#0a0f1e] font-bold rounded-xl transition-all shadow-lg shadow-[#00d4ff]/20 text-sm">
             <Plus className="w-5 h-5 mr-2" /> New Session
          </button>
        </div>

        {/* Global Toolbar */}
        <div className="flex flex-col md:flex-row justify-between items-center gap-4 bg-white/5 border border-white/10 rounded-2xl p-4 backdrop-blur-xl">
           <div className="flex space-x-2">
             {['all', 'active', 'scheduled', 'completed'].map(f => (
               <button 
                 key={f} 
                 onClick={() => setFilter(f)}
                 className={`px-4 py-2 rounded-lg text-sm font-medium capitalize transition-colors ${
                   filter === f ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-slate-200 hover:bg-white/5'
                 }`}
               >
                 {f} {f === 'active' && <span className="ml-1 px-1.5 py-0.5 rounded-md bg-[#10b981]/20 text-[#10b981] text-[10px]">{activeSessions}</span>}
               </button>
             ))}
           </div>
           
           <div className="text-sm text-slate-400 font-mono">
              System Time: <span className="text-white ml-2">{format(new Date(), 'HH:mm:ss')}</span>
           </div>
        </div>

        {/* Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
          <AnimatePresence>
            {filteredSessions.map((session) => (
              <motion.div
                layout
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.9 }}
                transition={{ duration: 0.2 }}
                key={session.id}
                className={`relative rounded-2xl border backdrop-blur-xl overflow-hidden flex flex-col ${
                  session.status === 'active' ? 'bg-white/10 border-[#00d4ff]/50 shadow-[0_0_20px_rgba(0,212,255,0.1)]' :
                  session.status === 'completed' ? 'bg-white/5 border-white/10 opacity-70' :
                  'bg-white/5 border-white/10 hover:border-white/20'
                }`}
              >
                {/* Status Strip */}
                <div className={`h-1.5 w-full ${
                  session.status === 'active' ? 'bg-[#00d4ff]' :
                  session.status === 'completed' ? 'bg-[#10b981]' :
                  'bg-[#f59e0b]'
                }`} />

                <div className="p-6 flex-1 flex flex-col">
                  <div className="flex justify-between items-start mb-4">
                     <div className="flex items-center space-x-2">
                       <span className="px-2.5 py-1 rounded bg-white/10 text-xs font-bold text-slate-300">{session.type}</span>
                       <span className="text-xs text-slate-500 font-mono">{session.id}</span>
                     </div>
                     <button className="text-slate-400 hover:text-white p-1"><MoreVertical className="w-5 h-5"/></button>
                  </div>

                  <h3 className="text-xl font-bold font-sora text-white mb-1 line-clamp-2">{session.subject}</h3>
                  <p className="text-sm text-[#00d4ff] mb-6">{session.faculty}</p>

                  <div className="space-y-3 mb-6 flex-1 text-sm">
                    <div className="flex items-center justify-between text-slate-300">
                      <span className="flex items-center"><Clock className="w-4 h-4 mr-2 text-slate-400" /> Time</span>
                      <span className="font-medium">{format(session.startTime, 'HH:mm')} - {format(session.endTime, 'HH:mm')}</span>
                    </div>
                    <div className="flex items-center justify-between text-slate-300">
                      <span className="flex items-center"><Calendar className="w-4 h-4 mr-2 text-slate-400" /> Room</span>
                      <span className="font-medium">{session.room}</span>
                    </div>
                    {session.status !== 'scheduled' && (
                      <div className="pt-3 mt-3 border-t border-white/10">
                        <div className="flex items-center justify-between text-slate-300 mb-2">
                          <span className="flex items-center"><Users className="w-4 h-4 mr-2 text-slate-400" /> Attendance</span>
                          <span className="font-bold text-white">{session.present} / {session.total}</span>
                        </div>
                        <div className="w-full h-2 bg-white/10 rounded-full overflow-hidden">
                          <div 
                            className={`h-full rounded-full transition-all duration-1000 ${
                              (session.present / session.total) > 0.8 ? 'bg-[#10b981]' : 
                              (session.present / session.total) > 0.5 ? 'bg-[#f59e0b]' : 'bg-[#ef4444]'
                            }`}
                            style={{ width: `${(session.present / session.total) * 100}%` }}
                          />
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Actions */}
                  <div className="pt-4 border-t border-white/10 flex justify-end">
                    {session.status === 'scheduled' && (
                      <button 
                        onClick={() => toggleSessionStatus(session.id, 'scheduled')}
                        className="w-full py-2.5 rounded-xl bg-[#00d4ff]/10 text-[#00d4ff] hover:bg-[#00d4ff]/20 font-bold transition-colors flex items-center justify-center"
                      >
                        <Play className="w-4 h-4 mr-2 fill-current" /> Start Session
                      </button>
                    )}
                    {session.status === 'active' && (
                      <div className="flex space-x-2 w-full">
                        <button className="flex-1 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-medium transition-colors flex items-center justify-center">
                          <Video className="w-4 h-4 mr-2" /> Live Feed
                        </button>
                        <button 
                          onClick={() => toggleSessionStatus(session.id, 'active')}
                          className="flex-[1.5] py-2.5 rounded-xl bg-[#ef4444]/10 text-[#ef4444] hover:bg-[#ef4444]/20 border border-[#ef4444]/20 font-bold transition-colors flex items-center justify-center"
                        >
                          <Square className="w-4 h-4 mr-2 fill-current" /> End Session
                        </button>
                      </div>
                    )}
                    {session.status === 'completed' && (
                      <button className="w-full py-2.5 rounded-xl bg-white/5 text-slate-400 cursor-not-allowed flex items-center justify-center font-medium">
                        <CheckCircle className="w-4 h-4 mr-2" /> Session Completed
                      </button>
                    )}
                  </div>

                </div>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>

        {filteredSessions.length === 0 && (
          <div className="text-center py-20 bg-white/5 border border-white/5 rounded-2xl">
             <Calendar className="w-12 h-12 text-slate-500 mx-auto mb-4" />
             <p className="text-lg font-medium text-slate-300">No sessions found</p>
             <p className="text-sm text-slate-500 mt-1">Try changing your filters or create a new session.</p>
          </div>
        )}

      </div>
    </div>
  );
}
