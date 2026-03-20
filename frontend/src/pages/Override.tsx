import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { Search, CheckCircle, XCircle, Clock, AlertCircle, User, ChevronDown, Check } from 'lucide-react';
import { format } from 'date-fns';

// Zod Validation Schema
const overrideSchema = z.object({
  studentId: z.string().min(1, "Please select a student"),
  sessionId: z.string().min(1, "Please select a session"),
  newStatus: z.enum(['Present', 'Absent', 'Late']),
  reason: z.string().min(10, "Reason must be at least 10 characters long").max(200, "Reason is too long"),
});

type OverrideFormValues = z.infer<typeof overrideSchema>;

// Mock Data
const MOCK_STUDENTS = [
  { id: "241FA18002", name: "Rahul Kumar", dept: "CSE", section: "18", year: "1st", enrolled: true },
  { id: "241FA18025", name: "Sneha Reddy", dept: "CSE", section: "18", year: "1st", enrolled: true },
  { id: "231FA04112", name: "Amit Sharma", dept: "ECE", section: "4", year: "2nd", enrolled: false },
];

const MOCK_SESSIONS = [
  { id: "s-101", subject: "Data Structures (CS201)", room: "LH-201", date: new Date(), type: "L" },
  { id: "s-102", subject: "Operating Systems (CS202)", room: "LAB-4", date: new Date(Date.now() - 86400000), type: "P" },
];

const MOCK_HISTORY = [
  { id: 1, date: new Date(), student: "241FA18002", session: "Data Structures", oldStatus: "Absent", newStatus: "Present", reason: "Medical Leave (Approved)", by: "Dr. K. Rao" },
  { id: 2, date: new Date(Date.now() - 3600000), student: "241FA18025", session: "Operating Systems", oldStatus: "Late", newStatus: "Present", reason: "Technical error in facial recognition", by: "Prof. S. Gupta" },
];

const CHIP_REASONS = ["Medical", "Technical Error", "OD", "Data Correction", "Other"];

export default function Override() {
  const [searchQuery, setSearchQuery] = useState("");
  const [showDropdown, setShowDropdown] = useState(false);
  const [selectedStudent, setSelectedStudent] = useState<typeof MOCK_STUDENTS[0] | null>(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { control, handleSubmit, setValue, watch, formState: { errors }, reset } = useForm<OverrideFormValues>({
    resolver: zodResolver(overrideSchema),
    defaultValues: {
      studentId: '',
      sessionId: '',
      newStatus: undefined,
      reason: ''
    }
  });

  const watchSessionId = watch("sessionId");
  const watchNewStatus = watch("newStatus");
  const watchReason = watch("reason");

  const filteredStudents = MOCK_STUDENTS.filter(s => 
    s.name.toLowerCase().includes(searchQuery.toLowerCase()) || 
    s.id.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const selectedSession = MOCK_SESSIONS.find(s => s.id === watchSessionId);

  const handleStudentSelect = (student: typeof MOCK_STUDENTS[0]) => {
    setSelectedStudent(student);
    setValue('studentId', student.id, { shouldValidate: true });
    setSearchQuery(student.name);
    setShowDropdown(false);
  };

  const onSubmit = (_data: OverrideFormValues) => {
    setIsModalOpen(true);
  };

  const confirmOverride = () => {
    setIsSubmitting(true);
    setTimeout(() => {
      setIsSubmitting(false);
      setIsModalOpen(false);
      reset();
      setSelectedStudent(null);
      setSearchQuery("");
      // Add toast success here
      alert("Override successful!");
    }, 1000);
  };

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-5xl mx-auto space-y-8">
        
        {/* Header */}
        <div>
          <h1 className="text-3xl font-bold font-sora text-white mb-2">Manual Attendance Override</h1>
          <p className="text-[#f59e0b] bg-[#f59e0b]/10 inline-flex px-3 py-1 rounded-full text-sm border border-[#f59e0b]/20">
             <AlertCircle className="w-4 h-4 mr-2" /> HOD/Admin authorized overrides only
          </p>
        </div>

        {/* Form Card */}
        <div className="bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-8 max-w-2xl mx-auto shadow-2xl relative z-10">
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-8">
            
            {/* Step 1 */}
            <div className="space-y-4">
              <h3 className="text-lg font-bold font-sora flex items-center text-[#00d4ff]">
                <span className="w-6 h-6 rounded-full bg-[#00d4ff]/20 flex items-center justify-center text-xs mr-3">1</span>
                Find Student
              </h3>
              
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                <input 
                  type="text" 
                  autoComplete="off"
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    if(e.target.value) setShowDropdown(true);
                    else setShowDropdown(false);
                  }}
                  onFocus={() => searchQuery && setShowDropdown(true)}
                  placeholder="Search by Name or Registration Number..." 
                  className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-xl py-3 pl-10 pr-4 text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#00d4ff] focus:ring-1 focus:ring-[#00d4ff] transition-all"
                />
                
                <AnimatePresence>
                  {showDropdown && filteredStudents.length > 0 && (
                    <motion.div 
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: 10 }}
                      className="absolute w-full mt-2 bg-[#111827] border border-white/10 rounded-xl shadow-2xl overflow-hidden z-50"
                    >
                      {filteredStudents.map(student => (
                        <div 
                          key={student.id}
                          onClick={() => handleStudentSelect(student)}
                          className="flex items-center space-x-4 p-3 hover:bg-white/5 cursor-pointer transition-colors"
                        >
                          <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#00d4ff] to-[#7c3aed] flex items-center justify-center text-white font-bold text-sm">
                            {student.name.split(' ').map((n: string) => n[0]).join('')}
                          </div>
                          <div>
                            <p className="font-semibold text-slate-200">{student.name}</p>
                            <p className="text-xs text-slate-500">{student.id} · Section {student.section}</p>
                          </div>
                        </div>
                      ))}
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>

              {selectedStudent && (
                <motion.div 
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  className="p-4 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between"
                >
                  <div className="flex items-center space-x-4">
                    <User className="w-8 h-8 text-[#00d4ff]" />
                    <div>
                      <p className="font-bold text-white">{selectedStudent.name} <span className="text-slate-400 font-normal ml-2">{selectedStudent.id}</span></p>
                      <p className="text-xs text-slate-400">{selectedStudent.dept} · {selectedStudent.year} Year · Section {selectedStudent.section}</p>
                    </div>
                  </div>
                  <div className={`px-3 py-1 rounded-full text-xs font-medium border ${selectedStudent.enrolled ? 'bg-[#10b981]/10 text-[#10b981] border-[#10b981]/20' : 'bg-[#f59e0b]/10 text-[#f59e0b] border-[#f59e0b]/20'}`}>
                    {selectedStudent.enrolled ? 'Face Enrolled' : 'Not Enrolled'}
                  </div>
                </motion.div>
              )}
              {errors.studentId && <p className="text-red-400 text-xs">{errors.studentId.message}</p>}
            </div>

            {/* Step 2 */}
            <div className={`space-y-4 transition-opacity duration-300 ${selectedStudent ? 'opacity-100' : 'opacity-40 pointer-events-none'}`}>
              <h3 className="text-lg font-bold font-sora flex items-center text-[#00d4ff]">
                <span className="w-6 h-6 rounded-full bg-[#00d4ff]/20 flex items-center justify-center text-xs mr-3">2</span>
                Select Session
              </h3>
              
              <Controller
                name="sessionId"
                control={control}
                render={({ field }) => (
                  <div className="relative">
                    <select 
                      {...field}
                      className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-xl py-3 pl-4 pr-10 text-slate-200 focus:outline-none focus:border-[#00d4ff] focus:ring-1 focus:ring-[#00d4ff] appearance-none"
                    >
                      <option value="" disabled>Choose a recent session...</option>
                      {MOCK_SESSIONS.map(s => (
                         <option key={s.id} value={s.id}>
                           {s.subject} ({s.type}) — {format(s.date, 'dd MMM yyyy')}
                         </option>
                      ))}
                    </select>
                    <ChevronDown className="absolute right-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400 pointer-events-none" />
                  </div>
                )}
              />
              {errors.sessionId && <p className="text-red-400 text-xs">{errors.sessionId.message}</p>}

              {watchSessionId && (
                 <motion.div 
                   initial={{ opacity: 0, height: 0 }}
                   animate={{ opacity: 1, height: 'auto' }}
                   className="p-4 rounded-xl bg-black/20 border border-white/5 flex items-center justify-between"
                 >
                   <p className="text-sm text-slate-400">Current Status:</p>
                   <div className="flex items-center space-x-3">
                     <span className="px-3 py-1 rounded bg-[#ef4444]/10 text-[#ef4444] border border-[#ef4444]/20 text-xs font-bold">Absent</span>
                     <span className="text-xs text-slate-500">No record found</span>
                   </div>
                 </motion.div>
              )}
            </div>

            {/* Step 3 */}
            <div className={`space-y-4 transition-opacity duration-300 ${watchSessionId ? 'opacity-100' : 'opacity-40 pointer-events-none'}`}>
              <h3 className="text-lg font-bold font-sora flex items-center text-[#00d4ff]">
                <span className="w-6 h-6 rounded-full bg-[#00d4ff]/20 flex items-center justify-center text-xs mr-3">3</span>
                Override Details
              </h3>
              
              <div className="flex space-x-3">
                {(['Present', 'Absent', 'Late'] as const).map(status => (
                  <button
                    key={status}
                    type="button"
                    onClick={() => setValue('newStatus', status, { shouldValidate: true })}
                    className={`flex-1 py-3 rounded-xl border flex items-center justify-center space-x-2 transition-all duration-200 ${
                      watchNewStatus === status 
                        ? status === 'Present' ? 'bg-[#10b981]/20 border-[#10b981] text-[#10b981] shadow-[0_0_15px_rgba(16,185,129,0.2)]'
                        : status === 'Absent' ? 'bg-[#ef4444]/20 border-[#ef4444] text-[#ef4444] shadow-[0_0_15px_rgba(239,68,68,0.2)]'
                        : 'bg-[#f59e0b]/20 border-[#f59e0b] text-[#f59e0b] shadow-[0_0_15px_rgba(245,158,11,0.2)]'
                        : 'bg-white/5 border-white/10 text-slate-400 hover:bg-white/10'
                    }`}
                  >
                    {status === 'Present' && <CheckCircle className="w-4 h-4" />}
                    {status === 'Absent' && <XCircle className="w-4 h-4" />}
                    {status === 'Late' && <Clock className="w-4 h-4" />}
                    <span className="font-semibold">{status}</span>
                  </button>
                ))}
              </div>
              {errors.newStatus && <p className="text-red-400 text-xs">{errors.newStatus.message}</p>}

              <div className="space-y-2 mt-4">
                <div className="flex flex-wrap gap-2">
                  {CHIP_REASONS.map(reason => (
                    <button
                      key={reason}
                      type="button"
                      onClick={() => setValue('reason', reason, { shouldValidate: true })}
                      className="px-3 py-1 rounded-full bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-300 transition-colors"
                    >
                      {reason}
                    </button>
                  ))}
                </div>
                <textarea 
                  {...control.register('reason')}
                  placeholder="Enter reason for manual override... (Required, Min 10 chars)"
                  className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-xl p-4 text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#7c3aed] focus:ring-1 focus:ring-[#7c3aed] min-h-[100px] resize-y"
                />
                {errors.reason ? (
                   <p className="text-red-400 text-xs">{errors.reason.message}</p>
                ) : (
                  <p className="text-xs text-slate-500 flex items-center mt-1">
                    <AlertCircle className="w-3 h-3 mr-1" /> This action will be logged. Reason is mandatory.
                  </p>
                )}
              </div>
            </div>

            <button 
              type="submit"
              disabled={!selectedStudent || !watchSessionId || !watchNewStatus || watchReason.length < 10}
              className="w-full bg-gradient-to-r from-[#00d4ff] to-[#7c3aed] hover:opacity-90 text-white font-bold py-4 rounded-xl transition-all shadow-lg disabled:opacity-50 disabled:cursor-not-allowed mt-8"
            >
              Review & Submit Override
            </button>
          </form>
        </div>

        {/* History Table */}
        <div className="bg-white/5 border border-white/10 backdrop-blur-xl rounded-2xl p-6 shadow-xl overflow-hidden mt-12">
           <h3 className="text-lg font-bold font-sora mb-6">Recent Overrides</h3>
           <div className="overflow-x-auto">
             <table className="w-full text-left text-sm">
               <thead>
                 <tr className="border-b border-white/10 text-slate-400">
                   <th className="pb-3 font-medium">Date & Time</th>
                   <th className="pb-3 font-medium">Student</th>
                   <th className="pb-3 font-medium">Session</th>
                   <th className="pb-3 font-medium">Change</th>
                   <th className="pb-3 font-medium">Reason</th>
                   <th className="pb-3 font-medium">Authorized By</th>
                 </tr>
               </thead>
               <tbody className="text-slate-300">
                 {MOCK_HISTORY.map(record => (
                   <tr key={record.id} className="border-b border-white/5 hover:bg-white/5 transition-colors">
                     <td className="py-4 whitespace-nowrap">{format(record.date, 'dd MMM, HH:mm')}</td>
                     <td className="py-4 font-mono">{record.student}</td>
                     <td className="py-4">{record.session}</td>
                     <td className="py-4">
                       <div className="flex items-center space-x-2">
                         <span className="px-2 py-0.5 rounded bg-white/10 text-slate-400 text-xs">{record.oldStatus}</span>
                         <span className="text-slate-500">→</span>
                         <span className={`px-2 py-0.5 rounded text-xs font-bold ${
                           record.newStatus === 'Present' ? 'bg-[#10b981]/10 text-[#10b981]' 
                           : 'bg-[#ef4444]/10 text-[#ef4444]'
                         }`}>{record.newStatus}</span>
                       </div>
                     </td>
                     <td className="py-4 max-w-[200px] truncate" title={record.reason}>{record.reason}</td>
                     <td className="py-4">{record.by}</td>
                   </tr>
                 ))}
               </tbody>
             </table>
           </div>
        </div>

        {/* Confirmation Modal */}
        <AnimatePresence>
          {isModalOpen && (
            <>
              <motion.div 
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50"
                onClick={() => setIsModalOpen(false)}
              />
              <motion.div 
                initial={{ opacity: 0, scale: 0.95, y: 20 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95, y: 20 }}
                className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-full max-w-md bg-[#111827] border border-white/10 rounded-2xl shadow-2xl z-50 p-6"
              >
                <div className="flex items-center justify-center w-12 h-12 rounded-full bg-[#f59e0b]/20 mb-4 mx-auto">
                  <AlertCircle className="w-6 h-6 text-[#f59e0b]" />
                </div>
                <h2 className="text-xl font-bold font-sora text-center text-white mb-2">Confirm Override</h2>
                <p className="text-center text-slate-400 text-sm mb-6">
                  Are you sure you want to change the attendance status for <strong className="text-white">{selectedStudent?.name}</strong> in <strong className="text-white">{selectedSession?.subject}</strong>?
                </p>

                <div className="bg-[#0a0f1e] rounded-xl p-4 mb-6 space-y-3 border border-white/5">
                  <div className="flex justify-between items-center text-sm">
                    <span className="text-slate-400">Status Change:</span>
                    <div className="flex items-center space-x-2">
                       <span className="px-2 py-1 rounded bg-white/10 text-slate-400 text-xs">Absent</span>
                       <span className="text-slate-500">→</span>
                       <span className="px-2 py-1 rounded bg-[#10b981]/20 text-[#10b981] border border-[#10b981]/30 text-xs font-bold flex items-center">
                         <Check className="w-3 h-3 mr-1" /> {watchNewStatus}
                       </span>
                    </div>
                  </div>
                  <div className="flex justify-between text-sm">
                    <span className="text-slate-400 shrink-0 mr-4">Reason:</span>
                    <span className="text-slate-200 text-right italic">"{watchReason}"</span>
                  </div>
                </div>

                <div className="flex space-x-3">
                  <button 
                    onClick={() => setIsModalOpen(false)}
                    className="flex-1 py-3 text-slate-300 bg-white/5 hover:bg-white/10 rounded-xl transition-colors font-medium"
                  >
                    Cancel
                  </button>
                  <button 
                    onClick={confirmOverride}
                    disabled={isSubmitting}
                    className="flex-[2] py-3 bg-[#00d4ff] hover:bg-[#00d4ff]/90 text-[#0a0f1e] rounded-xl transition-colors font-bold flex items-center justify-center"
                  >
                    {isSubmitting ? (
                      <div className="w-5 h-5 border-2 border-[#0a0f1e]/30 border-t-[#0a0f1e] rounded-full animate-spin" />
                    ) : 'Confirm Override'}
                  </button>
                </div>
              </motion.div>
            </>
          )}
        </AnimatePresence>

      </div>
    </div>
  );
}
