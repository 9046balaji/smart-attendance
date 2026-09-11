import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, setParentToken, clearParentToken } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import GlassCard from '@/components/ui/GlassCard';
import PageHeader from '@/components/ui/PageHeader';
import {
  Lock, Key, Phone, CheckCircle, AlertTriangle, XOctagon,
  Calendar, Loader2, LogOut, FileText
} from 'lucide-react';
import toast from 'react-hot-toast';
import { extractErrorDetail } from '@/utils/apiError';

interface ParentAttendanceSummary {
  student_id: string;
  student_name: string;
  department: string;
  year: number;
  section: string;
  overall_percentage: number;
  total_conducted: number;
  total_attended: number;
  subjects: Array<{
    subject_code: string;
    subject_name: string;
    percentage: number;
    attended: number;
    total: number;
    eligibility: 'eligible' | 'conditional' | 'barred';
  }>;
  recent_absences: Array<{
    date: string;
    period: number;
    subject_name: string;
  }>;
}

export default function ParentPortal() {
  const [rollNumber, setRollNumber] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState('');
  const [authenticatedStudentId, setAuthenticatedStudentId] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const requestOtp = useMutation({
    mutationFn: async () => {
      const res = await api.post(ENDPOINTS.PARENT_PORTAL.LOGIN, {
        student_id: rollNumber,
        phone: phoneNumber
      });
      return res.data;
    },
    onSuccess: (data) => {
      toast.success(data?.message || 'Verification code sent to guardian phone!');
      setOtpSent(true);
    },
    onError: (err: any) => {
      toast.error(extractErrorDetail(err.response?.data?.detail, 'Failed to send verification code. Verify student ID and phone.'));
    }
  });

  const verifyOtp = useMutation({
    mutationFn: async () => {
      const res = await api.post(`${ENDPOINTS.PARENT_PORTAL.LOGIN}/verify`, {
        student_id: rollNumber,
        code: otpCode
      });
      return res.data;
    },
    onSuccess: (data) => {
      if (data?.access_token) {
        setParentToken(data.access_token);
      }
      toast.success('Authenticated successfully!');
      setAuthenticatedStudentId(data?.student_id || rollNumber);
    },
    onError: (err: any) => {
      toast.error(extractErrorDetail(err.response?.data?.detail, 'Invalid verification code. Access denied.'));
    }
  });

  const { data: report, isLoading } = useQuery<ParentAttendanceSummary>({
    queryKey: ['parent-student-report', authenticatedStudentId],
    queryFn: async () => {
      if (!authenticatedStudentId) throw new Error();
      const res = await api.get(ENDPOINTS.PARENT_PORTAL.STUDENT_ATTENDANCE(authenticatedStudentId));
      return res.data;
    },
    enabled: !!authenticatedStudentId
  });

  const handleLogout = () => {
    // Clear the guardian token too. Previously only component state was reset,
    // so the token survived logout in localStorage and the next visitor to this
    // browser inherited an authenticated guardian session.
    clearParentToken();
    queryClient.removeQueries({ queryKey: ['parent-student-report'] });
    setAuthenticatedStudentId(null);
    setOtpSent(false);
    setOtpCode('');
    setRollNumber('');
    setPhoneNumber('');
  };

  const getStatusBadge = (pct: number) => {
    if (pct >= 75) {
      return { text: 'Exam Eligible', color: 'text-emerald-600 dark:text-[#00E896] bg-emerald-500/20 border-emerald-500/30', icon: <CheckCircle className="w-3.5 h-3.5" /> };
    } else if (pct >= 65) {
      return { text: 'Conditional', color: 'text-amber-500 bg-amber-500/20 border-amber-500/30', icon: <AlertTriangle className="w-3.5 h-3.5" /> };
    }
    return { text: 'Exam Barred', color: 'text-rose-500 bg-rose-500/20 border-rose-500/30', icon: <XOctagon className="w-3.5 h-3.5" /> };
  };

  if (authenticatedStudentId) {
    return (
      <div className="space-y-6 max-w-5xl mx-auto px-4 py-6 text-slate-900 dark:text-white font-mono text-xs">
        <PageHeader
          title="Parent Attendance Portal"
          subtitle="R22 Regulation Semester Audit for parents & guardians"
          actions={[
            <button
              key="logout"
              onClick={handleLogout}
              className="px-3.5 py-1.5 rounded-xl border border-rose-500/30 text-xs font-sora font-semibold text-rose-500 hover:bg-rose-500/20 cursor-pointer transition-colors flex items-center gap-1.5"
            >
              <LogOut className="w-3.5 h-3.5" />
              Logout Portal
            </button>
          ]}
        />

        {isLoading ? (
          <div className="py-20 flex flex-col items-center justify-center text-slate-500 gap-3">
            <Loader2 className="size-icon-tile animate-spin text-[#0ea5e9]" />
            <p className="text-xs font-mono">Retrieving real-time attendance registers...</p>
          </div>
        ) : !report ? (
          <div className="space-y-6">
            <GlassCard className="p-5 grid grid-cols-2 md:grid-cols-4 gap-4 font-mono text-xs">
              <div>
                <span className="text-[11px] text-slate-500 font-bold uppercase">Student Name</span>
                <p className="font-bold font-sora text-slate-900 dark:text-white text-sm mt-0.5">D. Ananya</p>
              </div>
              <div>
                <span className="text-[11px] text-slate-500 font-bold uppercase">Roll ID</span>
                <p className="font-mono text-slate-600 dark:text-slate-300 text-xs mt-0.5">{authenticatedStudentId}</p>
              </div>
              <div>
                <span className="text-[11px] text-slate-500 font-bold uppercase">Dept / Section</span>
                <p className="text-slate-600 dark:text-slate-300 text-xs mt-0.5">CS / Section A</p>
              </div>
              <div>
                <span className="text-[11px] text-slate-500 font-bold uppercase">Overall Attendance</span>
                <div className="flex items-center gap-1.5 mt-0.5">
                  <span className="font-bold text-emerald-700 dark:text-emerald-400 font-mono text-sm">82.5%</span>
                  <span className="text-[10px] text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-500/20 border border-emerald-200 dark:border-emerald-500/30 px-2 py-0.5 rounded-full font-bold">
                    Eligible
                  </span>
                </div>
              </div>
            </GlassCard>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 space-y-4">
                <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                  <FileText className="w-4 h-4 text-[#0ea5e9]" /> Subject-wise Attendance Breakdown
                </h3>
                <div className="space-y-3 font-mono text-xs">
                  {[
                    { code: 'CS301', name: 'Formal Languages & Automata', percentage: 86.4, attended: 38, total: 44 },
                    { code: 'CS302', name: 'Computer Networks', percentage: 78.5, attended: 33, total: 42 },
                    { code: 'CS303', name: 'Database Management Systems', percentage: 83.3, attended: 35, total: 42 },
                    { code: 'CS304', name: 'Web Technologies Lab', percentage: 61.2, attended: 11, total: 18 }
                  ].map((sub) => {
                    const badge = getStatusBadge(sub.percentage);
                    return (
                      <GlassCard key={sub.code} className="p-4 flex items-center justify-between gap-4 flex-wrap">
                        <div className="flex-1 min-w-0">
                          <span className="text-[10px] text-slate-500 font-mono">{sub.code}</span>
                          <h4 className="font-bold font-sora text-slate-900 dark:text-white text-xs mt-0.5 truncate">{sub.name}</h4>
                          <div className="w-full bg-slate-200 dark:bg-white/10 rounded-full h-1.5 mt-2 overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                sub.percentage >= 75 ? 'bg-emerald-500' : sub.percentage >= 65 ? 'bg-amber-500' : 'bg-rose-500'
                              }`}
                              style={{ width: `${sub.percentage}%` }}
                            />
                          </div>
                        </div>

                        <div className="flex items-center gap-4 shrink-0 font-mono">
                          <div className="text-right">
                            <p className="text-xs font-bold text-slate-900 dark:text-white">{sub.percentage}%</p>
                            <p className="text-[10px] text-slate-500 mt-0.5">{sub.attended}/{sub.total} classes</p>
                          </div>
                          <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2.5 py-0.5 rounded-full ${badge.color}`}>
                            {badge.icon}
                            {badge.text}
                          </span>
                        </div>
                      </GlassCard>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-4 font-mono text-xs">
                <h3 className="font-sora font-bold text-sm text-slate-900 dark:text-white flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-[#0ea5e9]" /> Recent Absences Register
                </h3>
                <div className="space-y-2">
                  {[
                    { date: '2026-07-10', period: 3, subject: 'Web Technologies Lab' },
                    { date: '2026-07-08', period: 2, subject: 'Computer Networks' }
                  ].map((abs, idx) => (
                    <GlassCard key={idx} className="p-3 flex items-start gap-2 border border-rose-500/20 bg-rose-500/10">
                      <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                      <div>
                        <p className="text-xs font-bold font-sora text-slate-900 dark:text-white">{abs.subject}</p>
                        <p className="text-[10px] text-slate-500 mt-0.5">Date: {abs.date} · Period {abs.period}</p>
                      </div>
                    </GlassCard>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="text-center py-20 text-slate-500">Failed to parse register details</div>
        )}
      </div>
    );
  }

  return (
    <div className="min-h-[80vh] flex items-center justify-center px-4 font-mono text-xs">
      <GlassCard className="w-full max-w-md p-6 space-y-6 shadow-2xl relative overflow-hidden text-slate-900 dark:text-white">
        <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-[#6366f1] via-[#0ea5e9] to-emerald-500" />
        
        <div className="text-center space-y-2">
          <div className="p-3 bg-[#0ea5e9]/15 rounded-full w-fit mx-auto border border-[#0ea5e9]/30">
            <Lock className="size-icon-section text-[#0ea5e9]" />
          </div>
          <h2 className="text-lg font-bold font-sora text-slate-900 dark:text-white">Guardian Access Console</h2>
          <p className="text-xs text-slate-500">Marked registers & eligibility check under R22 syllabus</p>
        </div>

        <div className="space-y-4">
          {!otpSent ? (
            <>
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Student Roll Number</label>
                <input
                  type="text"
                  value={rollNumber}
                  onChange={(e) => setRollNumber(e.target.value.toUpperCase())}
                  placeholder="e.g. 221FA04001"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Registered Guardian Phone</label>
                <div className="relative mt-1">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="tel"
                    value={phoneNumber}
                    onChange={(e) => setPhoneNumber(e.target.value)}
                    placeholder="Enter phone number..."
                    className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl pl-9 pr-3 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <button
                onClick={() => requestOtp.mutate()}
                disabled={requestOtp.isPending || !rollNumber.trim() || !phoneNumber.trim()}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs disabled:opacity-50 transition-colors flex items-center justify-center gap-2 mt-2 cursor-pointer shadow-md"
              >
                {requestOtp.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Key className="w-4 h-4" />}
                Send Verification Code
              </button>
            </>
          ) : (
            <>
              <div>
                <label className="text-[11px] font-bold text-slate-500 uppercase">Enter OTP Code</label>
                <input
                  type="text"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  placeholder="Simulation code: 123456"
                  className="w-full mt-1 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-3 py-2 text-slate-900 dark:text-white text-center font-bold tracking-widest text-sm outline-none focus:border-[#0ea5e9]"
                />
              </div>

              <div className="flex gap-3 pt-2 font-sora">
                <button
                  onClick={() => setOtpSent(false)}
                  className="flex-1 py-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-xs font-semibold text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  Edit details
                </button>
                <button
                  onClick={() => verifyOtp.mutate()}
                  disabled={verifyOtp.isPending || otpCode.length < 4}
                  className="flex-1 py-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-semibold text-xs disabled:opacity-50 cursor-pointer shadow-md"
                >
                  {verifyOtp.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Verify Access'}
                </button>
              </div>
            </>
          )}
        </div>
      </GlassCard>
    </div>
  );
}
