import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { Camera, User, Lock, Eye, EyeOff, Calendar, Fingerprint } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { track } from '@/utils/telemetry';

const staffSchema = z.object({
  username: z.string().min(3, "Username must be at least 3 characters"),
  password: z.string().min(6, "Password must be at least 6 characters"),
  remember: z.boolean().optional(),
});

const studentSchema = z.object({
  rollNumber: z.string().regex(/^\d{2}[1-9][A-Z]{2}\d{5}$/i, "Invalid roll number format (e.g., 241FA18002)"),
  dob: z.string().min(1, "Date of birth is required"),
});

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
    return 'staff';
  };

  const [activeTab, setActiveTab] = useState<'staff' | 'student'>(inferInitialTab);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const { login, studentLogin } = useAuthStore();

  useEffect(() => {
    // Keep login intent when redirected from protected student pages.
    setActiveTab(inferInitialTab());
    setAuthError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.key]);

  const switchTab = (tab: 'staff' | 'student') => {
    setActiveTab(tab);
    setAuthError(null);
  };
  
  const staffForm = useForm<z.infer<typeof staffSchema>>({
    resolver: zodResolver(staffSchema),
    defaultValues: { username: '', password: '', remember: false }
  });

  const studentForm = useForm<z.infer<typeof studentSchema>>({
    resolver: zodResolver(studentSchema),
    defaultValues: { rollNumber: '', dob: '' }
  });

  const onStaffSubmit = async (data: z.infer<typeof staffSchema>) => {
    setIsSubmitting(true);
    setAuthError(null);
    try {
      await login({ username: data.username, password: data.password });
      track('auth.login', {
        role: useAuthStore.getState().role ?? 'unknown',
        method: 'staff',
      });
      navigate('/overview', { replace: true });
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Login failed. Please check your credentials.';
      track('auth.login_failed', { reason: 'staff_auth_error' });
      setAuthError(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const onStudentSubmit = async (data: z.infer<typeof studentSchema>) => {
    setIsSubmitting(true);
    setAuthError(null);
    try {
      await studentLogin(data.rollNumber.trim().toUpperCase(), data.dob);
      track('auth.login', {
        role: useAuthStore.getState().role ?? 'student',
        method: 'student',
      });
      navigate('/student/portal', { replace: true });
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Student login failed. Please verify details.';
      track('auth.login_failed', { reason: 'student_auth_error' });
      setAuthError(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="relative min-h-screen w-full overflow-hidden bg-[#0a0f1e] text-slate-200 font-sans flex items-center justify-center">
      {/* Animated Gradient Mesh */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <motion.div 
          animate={{ x: [0, -100, 50, 0], y: [0, 50, -100, 0] }}
          transition={{ duration: 20, repeat: Infinity, ease: "linear" }}
          className="absolute -top-[20%] -left-[10%] w-[50%] h-[50%] rounded-full bg-[#00d4ff] opacity-20 blur-[120px]" 
        />
        <motion.div 
          animate={{ x: [0, 100, -50, 0], y: [0, -50, 100, 0] }}
          transition={{ duration: 25, repeat: Infinity, ease: "linear" }}
          className="absolute -bottom-[20%] -right-[10%] w-[50%] h-[50%] rounded-full bg-[#7c3aed] opacity-20 blur-[120px]" 
        />
        <motion.div 
          animate={{ scale: [1, 1.2, 0.9, 1], opacity: [0.1, 0.2, 0.1] }}
          transition={{ duration: 30, repeat: Infinity, ease: "linear" }}
          className="absolute top-[25%] left-[25%] w-[50%] h-[50%] rounded-full bg-[#003087] opacity-10 blur-[150px]" 
        />
      </div>

      <motion.div 
        initial={{ opacity: 0, scale: 0.95, filter: "blur(20px)" }}
        animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
        exit={{ opacity: 0, scale: 1.05, filter: "blur(20px)" }}
        transition={{ duration: 0.5, ease: "easeOut" }}
        className="relative z-10 w-full max-w-md p-8 rounded-2xl bg-white/5 border border-white/10 backdrop-blur-xl shadow-2xl"
      >
        <div className="flex flex-col items-center mb-8 text-center">
          <div className="p-3 bg-[#00d4ff]/10 rounded-xl mb-4">
            <Camera className="w-8 h-8 text-[#00d4ff]" />
          </div>
          <h1 className="text-2xl font-bold font-sora tracking-tight mb-2">VIGNAN SMARTCLASS</h1>
          <p className="text-[#00d4ff] font-medium text-sm mb-1">AI-Powered Face Recognition Attendance</p>
          <p className="text-slate-500 text-xs">VFSTR — Vadlamudi, Guntur, Andhra Pradesh</p>
        </div>

        <div className="h-px w-full bg-gradient-to-r from-transparent via-[#00d4ff]/30 to-transparent mb-8" />

        <div className="flex p-1 bg-white/5 rounded-lg mb-8">
          <button
            type="button"
            onClick={() => switchTab('staff')}
            data-testid="login-tab-staff"
            className={`flex-1 py-2 text-sm font-medium rounded-md transition-all ${activeTab === 'staff' ? 'bg-[#00d4ff]/20 text-[#00d4ff] shadow-sm' : 'text-slate-400 hover:text-slate-200'}`}
          >
            Staff Login
          </button>
          <button
            type="button"
            onClick={() => switchTab('student')}
            data-testid="login-tab-student"
            className={`flex-1 py-2 text-sm font-medium rounded-md transition-all ${activeTab === 'student' ? 'bg-[#00d4ff]/20 text-[#00d4ff] shadow-sm' : 'text-slate-400 hover:text-slate-200'}`}
          >
            Student Login
          </button>
        </div>

        <AnimatePresence mode="wait">
          {activeTab === 'staff' ? (
            <motion.form 
              key="staff"
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 20 }}
              transition={{ duration: 0.2 }}
              onSubmit={staffForm.handleSubmit(onStaffSubmit)} 
              data-testid="staff-login-form"
              className="space-y-5"
            >
              <div>
                <div className="relative">
                  <User className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input 
                    {...staffForm.register('username')}
                    id="staff-username"
                    name="username"
                    data-testid="staff-username-input"
                    type="text" 
                    autoComplete="username"
                    placeholder="Username" 
                    className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-lg py-3 pl-10 pr-4 text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#00d4ff] focus:ring-1 focus:ring-[#00d4ff] transition-all"
                  />
                </div>
                {staffForm.formState.errors.username && <p className="text-red-400 text-xs mt-1">{staffForm.formState.errors.username.message}</p>}
              </div>

              <div>
                <div className="relative">
                  <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input 
                    {...staffForm.register('password')}
                    id="staff-password"
                    name="password"
                    data-testid="staff-password-input"
                    type={showPassword ? "text" : "password"} 
                    autoComplete="current-password"
                    placeholder="Password" 
                    className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-lg py-3 pl-10 pr-10 text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#00d4ff] focus:ring-1 focus:ring-[#00d4ff] transition-all"
                  />
                  <button type="button" onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 transition-colors">
                    {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                {staffForm.formState.errors.password && <p className="text-red-400 text-xs mt-1">{staffForm.formState.errors.password.message}</p>}
              </div>

              <div className="flex items-center justify-between">
                <label className="flex items-center space-x-2 text-sm text-slate-400 cursor-pointer">
                  <input type="checkbox" {...staffForm.register('remember')} className="rounded border-white/10 bg-[#0a0f1e]/50 text-[#00d4ff] focus:ring-[#00d4ff] focus:ring-offset-0" />
                  <span>Remember me</span>
                </label>
                <a href="#" className="text-sm text-[#00d4ff] hover:underline">Forgot password?</a>
              </div>

              {authError && (
                <div data-testid="auth-inline-error" className="rounded-lg border border-red-400/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                  {authError}
                </div>
              )}

              <button 
                type="submit" 
                data-testid="staff-login-submit"
                disabled={isSubmitting}
                className="w-full bg-[#00d4ff] hover:bg-[#00d4ff]/90 text-[#0a0f1e] font-semibold py-3 rounded-lg transition-all flex items-center justify-center disabled:opacity-70"
              >
                {isSubmitting ? (
                  <div className="w-5 h-5 border-2 border-[#0a0f1e]/30 border-t-[#0a0f1e] rounded-full animate-spin" />
                ) : "Sign In"}
              </button>
            </motion.form>
          ) : (
            <motion.form 
              key="student"
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -20 }}
              transition={{ duration: 0.2 }}
              onSubmit={studentForm.handleSubmit(onStudentSubmit)} 
              data-testid="student-login-form"
              className="space-y-5"
            >
              <div>
                <div className="relative">
                  <Fingerprint className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input 
                    {...studentForm.register('rollNumber')}
                    id="student-roll-number"
                    name="rollNumber"
                    data-testid="student-roll-input"
                    type="text" 
                    autoComplete="username"
                    placeholder="241FA18002" 
                    className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-lg py-3 pl-10 pr-4 text-slate-200 uppercase placeholder:text-slate-500 focus:outline-none focus:border-[#7c3aed] focus:ring-1 focus:ring-[#7c3aed] transition-all"
                  />
                </div>
                {studentForm.formState.errors.rollNumber && <p className="text-red-400 text-xs mt-1">{studentForm.formState.errors.rollNumber.message}</p>}
              </div>

              <div>
                <div className="relative">
                  <Calendar className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input 
                    {...studentForm.register('dob')}
                    id="student-dob"
                    name="dob"
                    data-testid="student-dob-input"
                    type="date" 
                    autoComplete="bday"
                    className="w-full bg-[#0a0f1e]/50 border border-white/10 rounded-lg py-3 pl-10 pr-4 text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#7c3aed] focus:ring-1 focus:ring-[#7c3aed] transition-all"
                  />
                </div>
                {studentForm.formState.errors.dob && <p className="text-red-400 text-xs mt-1">{studentForm.formState.errors.dob.message}</p>}
              </div>

              <p className="text-xs text-center text-slate-500">Use your Roll Number + Date of Birth to access your attendance portal.</p>

              {authError && (
                <div data-testid="auth-inline-error" className="rounded-lg border border-red-400/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                  {authError}
                </div>
              )}

              <button 
                type="submit" 
                data-testid="student-login-submit"
                disabled={isSubmitting}
                className="w-full bg-[#7c3aed] hover:bg-[#7c3aed]/90 text-white font-semibold py-3 rounded-lg transition-all flex items-center justify-center disabled:opacity-70"
              >
                {isSubmitting ? (
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                ) : "Access Portal"}
              </button>
            </motion.form>
          )}
        </AnimatePresence>
      </motion.div>
    </div>
  );
}
