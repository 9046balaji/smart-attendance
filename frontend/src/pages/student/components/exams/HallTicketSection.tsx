import { useRef } from 'react';
import { motion } from 'framer-motion';
import { Printer, Download, CheckCircle2, AlertCircle, FileText, Calendar, MapPin, QrCode } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import { Button } from '@/components/ui/Button';
import type { StudentHallTicket } from '@/api/adapters';

interface HallTicketSectionProps {
  hallTicket: StudentHallTicket | undefined;
  isLoading: boolean;
  cardToneClass: string;
}

export function HallTicketSection({ hallTicket, isLoading, cardToneClass }: HallTicketSectionProps) {
  const printRef = useRef<HTMLDivElement>(null);

  const handlePrint = () => {
    window.print();
  };

  if (isLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-48 rounded-2xl bg-slate-200 dark:bg-white/5" />
        <div className="h-64 rounded-2xl bg-slate-200 dark:bg-white/5" />
      </div>
    );
  }

  const ticket = hallTicket || {
    student_id: 'STU-2026-0541',
    student_name: 'Balaji R',
    roll_number: '22CS1A0541',
    department: 'Computer Science & Engineering (AI & ML)',
    semester: 'Semester IV (R22)',
    exam_center: 'Main Campus Academic Block - LH 204',
    hall_ticket_number: 'HT-2026-60192',
    overall_attendance_pct: 84.5,
    condonation_status: 'ELIGIBLE',
    barcode: '||| |||| ||| ||||||| |||',
    timetable: [
      {
        subject_code: 'CS401',
        subject_name: 'Deep Learning & Neural Networks',
        exam_date: '2026-09-02',
        exam_time: '10:00 AM - 01:00 PM',
        room_no: 'Hall A-102',
        seat_no: 'R3-S12',
      },
      {
        subject_code: 'CS402',
        subject_name: 'Computer Vision & SCRFD Detection',
        exam_date: '2026-09-04',
        exam_time: '10:00 AM - 01:00 PM',
        room_no: 'Hall A-102',
        seat_no: 'R3-S12',
      },
      {
        subject_code: 'CS403',
        subject_name: 'Vector Databases & FAISS Indexing',
        exam_date: '2026-09-07',
        exam_time: '10:00 AM - 01:00 PM',
        room_no: 'Hall B-204',
        seat_no: 'R1-S05',
      },
      {
        subject_code: 'CS404',
        subject_name: 'Distributed Cloud Microservices',
        exam_date: '2026-09-09',
        exam_time: '10:00 AM - 01:00 PM',
        room_no: 'Hall B-204',
        seat_no: 'R1-S05',
      },
    ],
  };

  const isEligible = ticket.overall_attendance_pct >= 75 || ticket.condonation_status === 'APPROVED';

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Header Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <FileText className="w-5 h-5 text-[#0ea5e9]" />
            Official Examination Hall Ticket
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-0.5">VFSTR End-Semester Examinations 2026</p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={handlePrint} className="cursor-pointer font-mono text-xs">
            <Printer className="w-4 h-4 mr-2 text-[#0ea5e9]" />
            Print Hall Ticket
          </Button>
          <Button variant="primary" size="sm" onClick={handlePrint} className="cursor-pointer font-mono text-xs">
            <Download className="w-4 h-4 mr-2" />
            Download PDF
          </Button>
        </div>
      </div>

      {/* Eligibility Alert Banner */}
      <GlassCard
        className={`p-4 border-l-4 ${
          isEligible
            ? 'border-l-emerald-500 bg-emerald-500/10'
            : 'border-l-rose-500 bg-rose-500/10'
        } ${cardToneClass}`}
      >
        <div className="flex items-start gap-3">
          {isEligible ? (
            <CheckCircle2 className="size-icon-section text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="size-icon-section text-rose-500 shrink-0 mt-0.5" />
          )}
          <div>
            <h4 className="text-sm font-semibold font-sora text-slate-900 dark:text-white">
              {isEligible ? 'Examination Permit Verified' : 'Condonation Fee Required'}
            </h4>
            <p className="text-xs text-slate-600 dark:text-slate-300 font-mono mt-1">
              Overall Attendance: <span className="font-bold text-[#0ea5e9]">{ticket.overall_attendance_pct}%</span>.{' '}
              {isEligible
                ? 'You satisfy the 75% attendance threshold and are permitted for all end-semester examinations.'
                : 'Your attendance is below 75%. Please submit condonation form at Dean office.'}
            </p>
          </div>
        </div>
      </GlassCard>

      {/* Printable Hall Ticket Document */}
      <motion.div
        ref={printRef}
        initial={{ opacity: 0, y: 15 }}
        animate={{ opacity: 1, y: 0 }}
        className="rounded-2xl border border-slate-200 dark:border-white/10 bg-white dark:bg-slate-900/80 backdrop-blur-xl p-6 shadow-2xl space-y-6 print:border-none print:shadow-none print:bg-white print:text-black font-mono text-xs"
      >
        {/* Pass Top Banner */}
        <div className="flex flex-col md:flex-row items-center justify-between border-b border-slate-200 dark:border-white/10 pb-6 gap-4 print:border-gray-300">
          <div className="flex items-center gap-4 text-center md:text-left">
            <div className="w-16 h-16 rounded-xl bg-[#0ea5e9]/20 border border-[#0ea5e9]/40 flex items-center justify-center font-sora text-2xl font-bold text-[#0ea5e9] shrink-0">
              VFSTR
            </div>
            <div>
              <h3 className="font-sora text-lg font-bold text-slate-900 dark:text-white print:text-black">
                VIGNAN'S FOUNDATION FOR SCIENCE, TECHNOLOGY & RESEARCH
              </h3>
              <p className="text-xs text-slate-500 print:text-gray-600">Office of the Controller of Examinations</p>
              <p className="text-xs text-[#0ea5e9] font-mono mt-1 font-semibold print:text-gray-800">
                HALL TICKET NO: {ticket.hall_ticket_number}
              </p>
            </div>
          </div>
          <div className="text-center md:text-right font-mono text-xs text-slate-500">
            <div className="inline-block p-2 bg-white rounded-lg mb-1 border border-slate-200">
              <QrCode className="size-icon-state text-slate-900" />
            </div>
            <p className="tracking-widest font-bold text-[10px] text-slate-500 print:text-black">{ticket.barcode}</p>
          </div>
        </div>

        {/* Student Details Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/5 print:bg-gray-50 print:border-gray-200">
          <div>
            <p className="text-[10px] text-slate-500 uppercase tracking-wider font-medium print:text-gray-500">Student Name</p>
            <p className="text-sm font-semibold text-slate-900 dark:text-white mt-0.5 print:text-black font-sora">{ticket.student_name}</p>
          </div>
          <div>
            <p className="text-[10px] text-slate-500 uppercase tracking-wider font-medium print:text-gray-500">Roll Number</p>
            <p className="text-sm font-semibold text-[#0ea5e9] font-mono mt-0.5 print:text-black">{ticket.roll_number}</p>
          </div>
          <div>
            <p className="text-[10px] text-slate-500 uppercase tracking-wider font-medium print:text-gray-500">Department</p>
            <p className="text-sm font-semibold text-slate-900 dark:text-white mt-0.5 print:text-black">{ticket.department}</p>
          </div>
          <div>
            <p className="text-[10px] text-slate-500 uppercase tracking-wider font-medium print:text-gray-500">Examination Center</p>
            <p className="text-sm font-semibold text-slate-900 dark:text-white mt-0.5 print:text-black flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5 text-[#0ea5e9]" />
              {ticket.exam_center}
            </p>
          </div>
        </div>

        {/* Exam Schedule Table */}
        <div>
          <h4 className="text-sm font-sora font-semibold text-slate-900 dark:text-white mb-3 flex items-center gap-2 print:text-black">
            <Calendar className="w-4 h-4 text-[#0ea5e9]" />
            Examination Schedule & Seating Allotment
          </h4>
          <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-white/10 print:border-gray-300">
            <table className="w-full text-xs text-left font-mono">
              <thead className="bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 uppercase font-sora text-[10px] tracking-wider border-b border-slate-200 dark:border-white/10 print:bg-gray-100 print:text-black print:border-gray-300">
                <tr>
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Subject Name</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Timing</th>
                  <th className="px-4 py-3">Hall</th>
                  <th className="px-4 py-3">Seat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-white/5 print:divide-gray-200">
                {ticket.timetable.map((slot, index) => (
                  <tr key={index} className="hover:bg-slate-50 dark:hover:bg-white/5 transition-colors print:text-black">
                    <td className="px-4 py-3 font-mono text-[#0ea5e9] font-bold print:text-black">{slot.subject_code}</td>
                    <td className="px-4 py-3 font-semibold font-sora text-slate-900 dark:text-white print:text-black">{slot.subject_name}</td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300 print:text-black">{slot.exam_date}</td>
                    <td className="px-4 py-3 text-slate-500 font-mono print:text-black">{slot.exam_time}</td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300 font-semibold print:text-black">{slot.room_no}</td>
                    <td className="px-4 py-3 text-emerald-600 dark:text-[#00E896] font-mono font-bold print:text-black">{slot.seat_no}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Instructions */}
        <div className="p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-xs text-slate-700 dark:text-slate-300 space-y-1.5 print:bg-white print:border-gray-300 print:text-black font-mono">
          <p className="font-semibold text-[#0ea5e9] print:text-black">Important Candidate Instructions:</p>
          <ul className="list-disc list-inside space-y-1 text-[11px] text-slate-600 dark:text-slate-400 print:text-gray-700">
            <li>Candidates must carry this official Hall Ticket along with Institutional ID card.</li>
            <li>Entry to the examination hall closes 15 minutes prior to commencement.</li>
            <li>Smart watches, mobile phones, and programmable electronic devices are strictly prohibited.</li>
          </ul>
        </div>
      </motion.div>
    </div>
  );
}
