import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ParticleField } from '@/components/auth/ParticleField';
import { useForm } from 'react-hook-form';
import { Camera, User, Lock, Eye, EyeOff, Calendar, Fingerprint, ShieldCheck, Sparkles, ChevronDown } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import FaceScanButton from '@/components/features/FaceScanButton';
import { track } from '@/utils/telemetry';

type StaffFormValues = { username: string; password: string; remember?: boolean };
type StudentFormValues = { rollNumber: string; dob: string };

const MONTHS_LIST = [
  { code: '01', name: 'Jan (01)' },
  { code: '02', name: 'Feb (02)' },
  { code: '03', name: 'Mar (03)' },
  { code: '04', name: 'Apr (04)' },
  { code: '05', name: 'May (05)' },
  { code: '06', name: 'Jun (06)' },
  { code: '07', name: 'Jul (07)' },
  { code: '08', name: 'Aug (08)' },
  { code: '09', name: 'Sep (09)' },
  { code: '10', name: 'Oct (10)' },
  { code: '11', name: 'Nov (11)' },
  { code: '12', name: 'Dec (12)' },
];

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();

  const inferInitialTab = (): 'staff' | 'student' => {
    const state = location.state as { from?: { pathname?: string } } | null;
    const fromPath = state?.from?.pathname ?? '';
    const search = new URLSearchParams(location.search);
    const tabParam = search.get('tab');

    if (tabParam === 'student' || fromPath.startsWith('/student')) {
      return 'student';
    }
    if (tabParam === 'staff') {
      return 'staff';
    }
    return 'staff';
  };

  const [activeTab, setActiveTab] = useState<'staff' | 'student'>(inferInitialTab);
  const [showPassword, setShowPassword] = useState(false);
  const [staffSubmitting, setStaffSubmitting] = useState(false);
  const [studentSubmitting, setStudentSubmitting] = useState(false);
  const [staffError, setStaffError] = useState<string | null>(null);
  const [studentError, setStudentError] = useState<string | null>(null);
  const [studentNotice, setStudentNotice] = useState<string | null>(null);

  // DOB Selection state for effortless student login
  const [dobInputMode, setDobInputMode] = useState<'dropdowns' | 'text'>('dropdowns');
  const [dobDay, setDobDay] = useState('15');
  const [dobMonth, setDobMonth] = useState('05');
  const [dobYear, setDobYear] = useState('2004');
  const [manualDobText, setManualDobText] = useState('15/05/2004');

  const { login, studentLogin } = useAuthStore();

  useEffect(() => {
    setActiveTab(inferInitialTab());
    setStaffError(null);
    setStudentError(null);
    setStudentNotice(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.key]);

  const switchTab = (tab: 'staff' | 'student') => {
    setActiveTab(tab);
    setStaffError(null);
    setStudentError(null);
    setStudentNotice(null);
  };

  const staffForm = useForm<StaffFormValues>({
    defaultValues: { username: '', password: '', remember: false },
    mode: 'onSubmit',
  });

  const studentForm = useForm<StudentFormValues>({
    defaultValues: { rollNumber: '22CS1A0541', dob: '2004-05-15' },
    mode: 'onSubmit',
  });

  // Normalise "15/05/2004", "15-5-2004" or "2004-05-15" to "YYYY-MM-DD".
  // Returns null when the text is not yet a complete, valid date.
  const normalizeDobText = (text: string): string | null => {
    const raw = text.trim();
    if (!raw) return null;

    const parts = raw.split(/[/-]/).map((p) => p.trim());
    if (parts.length !== 3 || parts.some((p) => p === '' || !/^\d+$/.test(p))) {
      return null;
    }

    // Year-first when the leading component is a 4-digit year, else day-first.
    const [y, m, d] = parts[0].length === 4 ? parts : [parts[2], parts[1], parts[0]];
    if (y.length !== 4) return null;

    const year = Number(y);
    const month = Number(m);
    const day = Number(d);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;

    const iso = `${y}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    // Reject impossible calendar dates such as 31/02/2004.
    const parsed = new Date(`${iso}T00:00:00`);
    if (
      parsed.getFullYear() !== year ||
      parsed.getMonth() + 1 !== month ||
      parsed.getDate() !== day
    ) {
      return null;
    }
    return iso;
  };

  // `dob` on the form is the single source of truth for what gets submitted.
  // Both input modes write to it, so neither can leave a stale value behind.
  const handleDobDropdownChange = (d: string, m: string, y: string) => {
    setDobDay(d);
    setDobMonth(m);
    setDobYear(y);
    const formatted = `${y}-${m}-${d}`;
    setManualDobText(`${d}/${m}/${y}`);
    studentForm.setValue('dob', formatted);
  };

  const handleManualDobTextChange = (text: string) => {
    setManualDobText(text);
    const iso = normalizeDobText(text);
    studentForm.setValue('dob', iso ?? '');
    if (iso) {
      const [y, m, d] = iso.split('-');
      setDobYear(y);
      setDobMonth(m);
      setDobDay(d);
      setStudentError(null);
    }
  };

  const onStaffSubmit = async (data: StaffFormValues) => {
    setStaffSubmitting(true);
    setStaffError(null);
    try {
      await login({ username: data.username, password: data.password });
      track('auth.login', { role: useAuthStore.getState().role ?? 'unknown', method: 'staff' });
      navigate('/overview', { replace: true });
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Login failed. Please check credentials.';
      setStaffError(message);
    } finally {
      setStaffSubmitting(false);
    }
  };

  const onStudentSubmit = async (data: StudentFormValues) => {
    // Resolve the DOB from whichever input the student is actually using, and
    // refuse to submit an incomplete one — sending a blank or half-typed date
    // just produces an opaque "invalid credentials" error from the server.
    const finalDob =
      dobInputMode === 'text'
        ? normalizeDobText(manualDobText)
        : normalizeDobText(`${dobYear}-${dobMonth}-${dobDay}`) || data.dob;

    if (!finalDob) {
      setStudentError('Enter your full date of birth as DD/MM/YYYY.');
      return;
    }

    setStudentSubmitting(true);
    setStudentError(null);

    try {
      await studentLogin(data.rollNumber.trim().toUpperCase(), finalDob);
      track('auth.login', { role: 'student', method: 'student' });
      navigate('/student/portal', { replace: true });
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Student login failed. Please verify roll number and Date of Birth.';
      setStudentError(message);
    } finally {
      setStudentSubmitting(false);
    }
  };

  // The face scan identifies the roll number only; the student still has to
  // supply their date of birth. It must never submit a hard-coded one.
  const handleFaceScanSuccess = (studentId: string) => {
    studentForm.setValue('rollNumber', studentId);
    setStudentError(null);
    setStudentNotice(`Recognised ${studentId}. Confirm your date of birth to continue.`);
  };

  return (
    <div className="relative min-h-screen w-full bg-[#0A0E1A] text-slate-100 flex items-center justify-center overflow-hidden font-sans">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <motion.div
          animate={{ x: [0, 80, -40, 0], y: [0, -60, 40, 0], scale: [1, 1.2, 0.9, 1] }}
          transition={{ duration: 22, repeat: Infinity, ease: 'linear' }}
          className="absolute -top-[20%] -left-[10%] w-[55%] h-[55%] rounded-full bg-[#6C63FF] opacity-25 blur-[140px]"
        />
        <motion.div
          animate={{ x: [0, -70, 50, 0], y: [0, 70, -50, 0], scale: [1, 0.9, 1.15, 1] }}
          transition={{ duration: 28, repeat: Infinity, ease: 'linear' }}
          className="absolute -bottom-[20%] -right-[10%] w-[55%] h-[55%] rounded-full bg-[#00D4FF] opacity-25 blur-[140px]"
        />

        {/* T6.6 — ambient particle field. Canvas 2D rather than WebGL on
            purpose: this is the first route an unauthenticated user loads, and
            pulling the ~206KB `three` chunk before anyone can sign in would be
            the worst place in the app to spend it. Respects reduced motion and
            stops when the tab is hidden. */}
        <ParticleField />
      </div>

      <div className="relative z-10 w-full max-w-6xl m-4 lg:m-8 grid grid-cols-1 lg:grid-cols-12 bg-white/[0.03] backdrop-blur-2xl border border-white/10 rounded-3xl shadow-2xl overflow-hidden min-h-[640px]">
        {/* Left Branding Side */}
        <div className="hidden lg:flex lg:col-span-6 flex-col justify-between p-12 relative overflow-hidden bg-gradient-to-br from-[#6C63FF]/20 via-[#0A0E1A] to-[#00D4FF]/20 border-r border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-tr from-[#6C63FF] to-[#00D4FF] p-0.5 shadow-lg shadow-[#6C63FF]/30">
              <div className="w-full h-full bg-[#0A0E1A] rounded-[14px] flex items-center justify-center">
                <Camera className="size-icon-section text-[#00D4FF]" />
              </div>
            </div>
            <div>
              <h2 className="text-xl font-bold font-sora tracking-tight text-white">VFSTR SMARTCLASS</h2>
              <p className="text-xs text-[#00D4FF] font-mono tracking-widest uppercase">AI Edge Attendance Platform</p>
            </div>
          </div>

          <div className="my-auto flex flex-col items-center justify-center text-center relative py-8">
            <div className="relative w-64 h-64 flex items-center justify-center">
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 20, repeat: Infinity, ease: 'linear' }}
                className="absolute inset-0 rounded-full border-2 border-dashed border-[#00D4FF]/40 shadow-[0_0_30px_rgba(0,212,255,0.2)]"
              />

              <motion.div
                animate={{ scale: [0.95, 1.05, 0.95] }}
                transition={{ duration: 4, repeat: Infinity, ease: 'easeInOut' }}
                className="absolute inset-4 rounded-full border border-[#6C63FF]/50 bg-[#6C63FF]/10 backdrop-blur-md"
              />

              <div className="relative z-10 p-6 bg-[#0A0E1A]/80 border border-[#00D4FF]/50 rounded-2xl shadow-2xl flex flex-col items-center">
                <ShieldCheck className="size-icon-state text-[#00D4FF] mb-2 drop-shadow-[0_0_15px_#00D4FF]" />
                <span className="font-mono text-xs font-bold text-white tracking-widest">ADAFACE ENCODING</span>
                <span className="font-mono text-[10px] text-[#00E896] mt-1 flex items-center gap-1">
                  <Sparkles className="w-3 h-3" /> 99.8% Precision
                </span>
              </div>
            </div>

            <h3 className="text-2xl font-bold font-sora text-white mt-6">Automated Frictionless Attendance</h3>
            <p className="text-xs text-slate-400 max-w-sm mt-2 leading-relaxed">
              Powered by SCRFD face detection, ByteTrack multi-object tracking, and FAISS vector matching at VFSTR.
            </p>
          </div>

          <div className="flex items-center justify-between text-xs font-mono text-slate-400 border-t border-white/10 pt-4">
            <span>VFSTR University • Guntur</span>
            <span className="text-[#00E896] flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-[#00E896] animate-pulse" /> Edge Node Active
            </span>
          </div>
        </div>

        {/* Right Form Side */}
        <div className="lg:col-span-6 p-8 sm:p-12 flex flex-col justify-center relative">
          <div className="max-w-md w-full mx-auto">
            <div className="flex lg:hidden items-center gap-3 mb-6">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#6C63FF] to-[#00D4FF] p-0.5">
                <div className="w-full h-full bg-[#0A0E1A] rounded-[10px] flex items-center justify-center">
                  <Camera className="w-5 h-5 text-[#00D4FF]" />
                </div>
              </div>
              <div>
                <h2 className="text-lg font-bold font-sora text-white">VFSTR SMARTCLASS</h2>
                <p className="text-[10px] text-[#00D4FF] font-mono">Student Attendance Portal</p>
              </div>
            </div>

            <div className="mb-6">
              <h1 className="text-xl sm:text-2xl font-bold font-sora text-white tracking-tight">Welcome Back</h1>
              <p className="text-xs text-slate-400 mt-1">Sign in with your Roll Number or Face Recognition</p>
            </div>

            {/* Tab Switcher */}
            <div className="flex p-1 bg-white/5 border border-white/10 rounded-xl mb-6">
              <button
                type="button"
                onClick={() => switchTab('student')}
                className={`flex-1 py-2.5 text-xs font-sora font-semibold rounded-lg transition-all cursor-pointer ${
                  activeTab === 'student'
                    ? 'bg-gradient-to-r from-[#6C63FF] to-[#00D4FF] text-white shadow-lg shadow-[#6C63FF]/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Student Login
              </button>
              <button
                type="button"
                onClick={() => switchTab('staff')}
                className={`flex-1 py-2.5 text-xs font-sora font-semibold rounded-lg transition-all cursor-pointer ${
                  activeTab === 'staff'
                    ? 'bg-gradient-to-r from-[#6C63FF] to-[#00D4FF] text-white shadow-lg shadow-[#6C63FF]/30'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                Faculty / Staff Login
              </button>
            </div>

            {activeTab === 'student' && (
              <div className="mb-6">
                <FaceScanButton onSuccess={handleFaceScanSuccess} className="w-full" />
                <div className="relative my-5 flex items-center justify-center">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-white/10" />
                  </div>
                  <span className="relative bg-[#0A0E1A] px-3 text-[11px] font-mono text-slate-400 uppercase tracking-widest">
                    Or Enter Credentials
                  </span>
                </div>
              </div>
            )}

            <AnimatePresence mode="wait">
              {activeTab === 'student' ? (
                <motion.form
                  key="student"
                  initial={{ opacity: 0, x: 20 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -20 }}
                  onSubmit={studentForm.handleSubmit(onStudentSubmit)}
                  className="space-y-4"
                >
                  {/* Roll Number Input */}
                  <div>
                    <label className="block text-xs font-semibold text-slate-300 mb-1.5 font-mono">
                      ROLL NUMBER
                    </label>
                    <div className="relative">
                      <Fingerprint className="absolute left-3.5 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                      <input
                        {...studentForm.register('rollNumber', { required: 'Roll Number is required' })}
                        type="text"
                        placeholder="22CS1A0541"
                        className="w-full bg-white/[0.05] border border-white/15 rounded-xl py-3 pl-11 pr-4 text-white uppercase font-mono placeholder:text-slate-500 focus:outline-none focus:border-[#00D4FF] focus:ring-2 focus:ring-[#00D4FF]/30 transition-all"
                      />
                    </div>
                  </div>

                  {/* Super Easy & Friendly Date of Birth Selector */}
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="block text-xs font-semibold text-slate-300 font-mono">
                        DATE OF BIRTH
                      </label>
                      <button
                        type="button"
                        onClick={() => setDobInputMode(dobInputMode === 'dropdowns' ? 'text' : 'dropdowns')}
                        className="text-[11px] text-[#00D4FF] hover:underline font-mono cursor-pointer"
                      >
                        {dobInputMode === 'dropdowns' ? 'Type DD/MM/YYYY →' : '← Easy Dropdown Select'}
                      </button>
                    </div>

                    {dobInputMode === 'dropdowns' ? (
                      <div className="grid grid-cols-3 gap-2">
                        {/* Day Selector */}
                        <div className="relative">
                          <select
                            value={dobDay}
                            onChange={(e) => handleDobDropdownChange(e.target.value, dobMonth, dobYear)}
                            className="w-full bg-[#0A0E1A] border border-white/15 rounded-xl py-3 px-3 text-white text-xs font-mono focus:outline-none focus:border-[#00D4FF] cursor-pointer appearance-none"
                          >
                            {Array.from({ length: 31 }, (_, i) => {
                              const d = String(i + 1).padStart(2, '0');
                              return <option key={d} value={d} className="bg-[#0A0E1A] text-white">Day {d}</option>;
                            })}
                          </select>
                          <ChevronDown className="w-4 h-4 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                        </div>

                        {/* Month Selector */}
                        <div className="relative">
                          <select
                            value={dobMonth}
                            onChange={(e) => handleDobDropdownChange(dobDay, e.target.value, dobYear)}
                            className="w-full bg-[#0A0E1A] border border-white/15 rounded-xl py-3 px-3 text-white text-xs font-mono focus:outline-none focus:border-[#00D4FF] cursor-pointer appearance-none"
                          >
                            {MONTHS_LIST.map((m) => (
                              <option key={m.code} value={m.code} className="bg-[#0A0E1A] text-white">{m.name}</option>
                            ))}
                          </select>
                          <ChevronDown className="w-4 h-4 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                        </div>

                        {/* Year Selector */}
                        <div className="relative">
                          <select
                            value={dobYear}
                            onChange={(e) => handleDobDropdownChange(dobDay, dobMonth, e.target.value)}
                            className="w-full bg-[#0A0E1A] border border-white/15 rounded-xl py-3 px-3 text-white text-xs font-mono focus:outline-none focus:border-[#00D4FF] cursor-pointer appearance-none"
                          >
                            {Array.from({ length: 25 }, (_, i) => {
                              const y = String(2010 - i);
                              return <option key={y} value={y} className="bg-[#0A0E1A] text-white">{y}</option>;
                            })}
                          </select>
                          <ChevronDown className="w-4 h-4 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                        </div>
                      </div>
                    ) : (
                      /* Manual Text Input */
                      <div className="relative">
                        <Calendar className="absolute left-3.5 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                        <input
                          type="text"
                          placeholder="DD/MM/YYYY (e.g. 15/05/2004)"
                          value={manualDobText}
                          onChange={(e) => handleManualDobTextChange(e.target.value)}
                          className="w-full bg-white/[0.05] border border-white/15 rounded-xl py-3 pl-11 pr-4 text-white font-mono placeholder:text-slate-500 focus:outline-none focus:border-[#00D4FF] focus:ring-2 focus:ring-[#00D4FF]/30 transition-all"
                        />
                      </div>
                    )}

                    <div className="flex items-center justify-between text-[11px] text-slate-400 font-mono pt-1">
                      <span>Selected DOB: <strong className={studentForm.watch('dob') ? 'text-[#00E896]' : 'text-amber-400'}>{studentForm.watch('dob') || 'incomplete'}</strong></span>
                      <span className="text-slate-500">Format: YYYY-MM-DD</span>
                    </div>
                  </div>

                  {studentNotice && !studentError && (
                    <div className="rounded-xl border border-[#00D4FF]/30 bg-[#00D4FF]/10 p-3 text-xs text-[#00D4FF] font-mono">
                      {studentNotice}
                    </div>
                  )}

                  {studentError && (
                    <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300 font-mono">
                      {studentError}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={studentSubmitting}
                    className="w-full py-3.5 rounded-xl font-sora font-semibold text-sm text-white bg-gradient-to-r from-[#6C63FF] to-[#00D4FF] shadow-lg shadow-[#6C63FF]/30 hover:shadow-[0_0_25px_rgba(108,99,255,0.6)] cursor-pointer transition-all duration-300 btn-shimmer disabled:opacity-50"
                  >
                    {studentSubmitting ? (
                      <span className="flex items-center justify-center gap-2">
                        <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                        Authenticating...
                      </span>
                    ) : (
                      'Access Student Portal →'
                    )}
                  </button>

                  <div className="text-center pt-2">
                    <a href="mailto:support@vignan.ac.in" className="text-xs text-[#00D4FF] hover:underline font-mono">
                      Forgot Password or Need Help? Contact Advisor
                    </a>
                  </div>
                </motion.form>
              ) : (
                <motion.form
                  key="staff"
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 20 }}
                  onSubmit={staffForm.handleSubmit(onStaffSubmit)}
                  className="space-y-4"
                >
                  <div>
                    <label className="block text-xs font-semibold text-slate-300 mb-1.5 font-mono">
                      USERNAME / FACULTY ID
                    </label>
                    <div className="relative">
                      <User className="absolute left-3.5 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                      <input
                        {...staffForm.register('username', { required: 'Username is required' })}
                        type="text"
                        placeholder="faculty.cse"
                        className="w-full bg-white/[0.05] border border-white/15 rounded-xl py-3 pl-11 pr-4 text-white font-mono placeholder:text-slate-500 focus:outline-none focus:border-[#6C63FF] focus:ring-2 focus:ring-[#6C63FF]/30 transition-all"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-300 mb-1.5 font-mono">
                      PASSWORD
                    </label>
                    <div className="relative">
                      <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                      <input
                        {...staffForm.register('password', { required: 'Password is required' })}
                        type={showPassword ? 'text' : 'password'}
                        placeholder="••••••••"
                        className="w-full bg-white/[0.05] border border-white/15 rounded-xl py-3 pl-11 pr-11 text-white font-mono placeholder:text-slate-500 focus:outline-none focus:border-[#6C63FF] focus:ring-2 focus:ring-[#6C63FF]/30 transition-all"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword(!showPassword)}
                        className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                      >
                        {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                      </button>
                    </div>
                  </div>

                  {staffError && (
                    <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300 font-mono">
                      {staffError}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={staffSubmitting}
                    className="w-full py-3.5 rounded-xl font-sora font-semibold text-sm text-white bg-gradient-to-r from-[#6C63FF] to-[#00D4FF] shadow-lg shadow-[#6C63FF]/30 hover:shadow-[0_0_25px_rgba(108,99,255,0.6)] cursor-pointer transition-all duration-300 btn-shimmer disabled:opacity-50"
                  >
                    {staffSubmitting ? (
                      <span className="flex items-center justify-center gap-2">
                        <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                        Verifying Staff Session...
                      </span>
                    ) : (
                      'Sign In as Faculty →'
                    )}
                  </button>
                </motion.form>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  );
}
