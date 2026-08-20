import { useState } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import Modal from '@/components/ui/Modal';
import { Camera, CheckCircle2, ShieldAlert, Key, Smartphone, Mail, PhoneCall, Trash2, UserCheck, Lock } from 'lucide-react';
import toast from 'react-hot-toast';

export default function ProfilePage() {
  const [email, setEmail] = useState('balaji.22cs1a0541@vfstr.ac.in');
  const [phone, setPhone] = useState('+91 98765 43210');
  const [emergency, setEmergency] = useState('+91 98765 00000');
  const [registeredPhotos] = useState(3);

  const [isWebcamModalOpen, setIsWebcamModalOpen] = useState(false);
  const [isDeregisterModalOpen, setIsDeregisterModalOpen] = useState(false);

  const handleSaveContact = (e: React.FormEvent) => {
    e.preventDefault();
    toast.success('Contact information updated successfully!');
  };

  const handleRegisterFace = () => {
    setIsWebcamModalOpen(false);
    toast.success('New face embedding photo registered successfully!');
  };

  const handleDeregisterFace = () => {
    setIsDeregisterModalOpen(false);
    toast.error('Face embedding vectors purged from edge database.');
  };

  return (
    <div className="space-y-6">
      {/* Student Hero Profile Card */}
      <GlassCard className="p-8">
        <div className="flex flex-col md:flex-row items-center md:items-start gap-6">
          {/* Avatar Container with Webcam Trigger */}
          <div className="relative shrink-0 group">
            <div className="w-28 h-28 rounded-3xl bg-gradient-to-tr from-[#6366f1] to-[#0ea5e9] p-1 shadow-xl shadow-indigo-500/20">
              <div className="w-full h-full bg-slate-900 rounded-[22px] overflow-hidden relative flex items-center justify-center">
                <img
                  src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=300&q=80"
                  alt="Balaji R"
                  className="w-full h-full object-cover"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={() => setIsWebcamModalOpen(true)}
              className="absolute -bottom-2 -right-2 p-2.5 rounded-2xl bg-[#6366f1] text-white shadow-xl hover:bg-[#0ea5e9] cursor-pointer transition-all border border-white/20"
              title="Re-register webcam photo"
            >
              <Camera className="w-4 h-4" />
            </button>
          </div>

          {/* Student Profile Info */}
          <div className="flex-1 text-center md:text-left space-y-2">
            <div className="flex flex-wrap items-center justify-center md:justify-start gap-2">
              <h2 className="text-2xl sm:text-3xl font-extrabold font-sora text-slate-900 dark:text-white">Balaji R</h2>
              <span className="px-3 py-1 rounded-full text-xs font-mono font-semibold bg-emerald-500/15 text-emerald-700 dark:text-[#00E896] border border-emerald-500/30 flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5" /> Enrolled Student
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-center md:justify-start gap-4 text-xs font-mono text-slate-600 dark:text-slate-300">
              <span>Roll No: <strong className="text-slate-900 dark:text-white">22CS1A0541</strong></span>
              <span>•</span>
              <span>Dept: <strong className="text-[#0ea5e9]">CSE (AI & ML)</strong></span>
              <span>•</span>
              <span>Semester: <strong className="text-[#6366f1]">Semester 4</strong></span>
            </div>

            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
              VFSTR University • Vignan's Foundation for Science, Technology & Research
            </p>

            {/* Face Embeddings Badge Status */}
            <div className="pt-2 flex flex-wrap items-center justify-center md:justify-start gap-3">
              <div className="px-3 py-1.5 rounded-xl bg-[#0ea5e9]/10 border border-[#0ea5e9]/30 text-[#0ea5e9] text-xs font-mono font-semibold flex items-center gap-2">
                <UserCheck className="w-4 h-4" />
                <span>{registeredPhotos} Face Embeddings Registered ✓</span>
              </div>

              <button
                type="button"
                onClick={() => setIsWebcamModalOpen(true)}
                className="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 hover:bg-slate-200 dark:hover:bg-white/10 text-xs font-sora font-medium text-slate-800 dark:text-slate-200 cursor-pointer transition-all"
              >
                + Register New Photo
              </button>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* Grid: Editable Fields + Account Security */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Editable Fields (Left 7 Cols) */}
        <div className="lg:col-span-7 space-y-6">
          <GlassCard className="p-6">
            <h3 className="text-lg font-sora font-semibold text-slate-900 dark:text-white mb-4 pb-3 border-b border-slate-200 dark:border-white/10 flex items-center gap-2">
              <Mail className="w-5 h-5 text-[#0ea5e9]" /> Contact & Emergency Details
            </h3>

            <form onSubmit={handleSaveContact} className="space-y-4">
              <div>
                <label className="block text-xs font-mono text-slate-600 dark:text-slate-300 mb-1.5">OFFICIAL EMAIL ADDRESS</label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 dark:text-slate-500" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/15 rounded-xl py-2.5 pl-10 pr-4 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-600 dark:text-slate-300 mb-1.5">PHONE NUMBER</label>
                <div className="relative">
                  <PhoneCall className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 dark:text-slate-500" />
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="w-full bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/15 rounded-xl py-2.5 pl-10 pr-4 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-600 dark:text-slate-300 mb-1.5">EMERGENCY PARENT CONTACT</label>
                <div className="relative">
                  <Smartphone className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400 dark:text-slate-500" />
                  <input
                    type="text"
                    value={emergency}
                    onChange={(e) => setEmergency(e.target.value)}
                    className="w-full bg-slate-100 dark:bg-white/[0.05] border border-slate-300 dark:border-white/15 rounded-xl py-2.5 pl-10 pr-4 text-xs font-mono text-slate-900 dark:text-white focus:outline-none focus:border-[#0ea5e9]"
                  />
                </div>
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  className="px-5 py-2.5 rounded-xl font-sora font-semibold text-xs text-white bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] shadow-md hover:shadow-[0_0_20px_rgba(99,102,241,0.4)] cursor-pointer transition-all"
                >
                  Save Profile Changes
                </button>
              </div>
            </form>
          </GlassCard>

          {/* Account Security */}
          <GlassCard className="p-6">
            <h3 className="text-lg font-sora font-semibold text-slate-900 dark:text-white mb-4 pb-3 border-b border-slate-200 dark:border-white/10 flex items-center gap-2">
              <Lock className="w-5 h-5 text-[#6366f1]" /> Account Security & Sessions
            </h3>

            <div className="space-y-4">
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-100 dark:bg-white/[0.03] border border-slate-200 dark:border-white/5">
                <div>
                  <div className="text-xs font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                    <Key className="w-4 h-4 text-amber-500" /> Change Password
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">Last changed 45 days ago</div>
                </div>

                <button
                  type="button"
                  onClick={() => toast.success('Password reset link sent to official email.')}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-white/10 bg-slate-200 dark:bg-white/5 hover:bg-slate-300 dark:hover:bg-white/10 text-xs font-mono text-slate-800 dark:text-slate-200 cursor-pointer"
                >
                  Update
                </button>
              </div>

              <div className="p-3 rounded-xl bg-slate-100 dark:bg-white/[0.03] border border-slate-200 dark:border-white/5 space-y-2">
                <div className="text-xs font-semibold text-slate-900 dark:text-white">Active Sessions</div>
                <div className="flex items-center justify-between text-xs font-mono text-slate-500 dark:text-slate-400">
                  <span>Chrome (Windows 11) • VFSTR Campus Wi-Fi</span>
                  <span className="text-emerald-600 dark:text-[#00E896]">Current Session</span>
                </div>
              </div>
            </div>
          </GlassCard>
        </div>

        {/* Right 5 Cols: Danger Zone */}
        <div className="lg:col-span-5 space-y-6">
          <GlassCard className="p-6 border-rose-500/40">
            <div className="flex items-center gap-2 mb-3 text-rose-500">
              <ShieldAlert className="w-5 h-5" />
              <h3 className="text-lg font-sora font-bold">Biometric Danger Zone</h3>
            </div>

            <p className="text-xs text-slate-600 dark:text-slate-300 font-mono leading-relaxed mb-4">
              Per DPDP Act 2023 compliance, students may request complete deregulation of their facial feature vectors from edge vision nodes.
            </p>

            <button
              type="button"
              onClick={() => setIsDeregisterModalOpen(true)}
              className="w-full py-3 rounded-xl border border-rose-500/50 text-rose-600 dark:text-rose-400 hover:bg-rose-500/10 font-sora font-semibold text-xs cursor-pointer transition-all flex items-center justify-center gap-2"
            >
              <Trash2 className="w-4 h-4" /> Deregister Face Data Vector
            </button>
          </GlassCard>
        </div>
      </div>

      {/* Re-register Photo Modal */}
      <Modal isOpen={isWebcamModalOpen} onClose={() => setIsWebcamModalOpen(false)} title="Webcam Face Embedding Capture">
        <div className="text-center space-y-4">
          <div className="w-48 h-48 mx-auto rounded-2xl bg-slate-900 border-2 border-dashed border-[#0ea5e9]/40 flex items-center justify-center relative overflow-hidden">
            <Camera className="w-12 h-12 text-[#0ea5e9] animate-pulse" />
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">
            Ensure clear lighting and face forward without glasses for optimal MobileFaceNet extraction.
          </p>
          <button
            type="button"
            onClick={handleRegisterFace}
            className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] font-sora font-semibold text-xs text-white cursor-pointer"
          >
            Capture & Save Face Vector
          </button>
        </div>
      </Modal>

      {/* Deregister Confirmation Modal */}
      <Modal isOpen={isDeregisterModalOpen} onClose={() => setIsDeregisterModalOpen(false)} title="Confirm Face Vector Purge">
        <div className="space-y-4 text-center">
          <ShieldAlert className="w-12 h-12 text-rose-500 mx-auto animate-pulse" />
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono leading-relaxed">
            Are you sure you want to deregister your face data? You will need manual advisor override for future classroom attendance.
          </p>
          <div className="flex items-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => setIsDeregisterModalOpen(false)}
              className="flex-1 py-2.5 rounded-xl border border-slate-300 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-xs text-slate-700 dark:text-slate-300 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleDeregisterFace}
              className="flex-1 py-2.5 rounded-xl bg-rose-500 text-white font-sora font-semibold text-xs cursor-pointer shadow-lg shadow-rose-500/30"
            >
              Yes, Purge Vectors
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
