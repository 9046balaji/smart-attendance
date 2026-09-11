import { useState } from 'react';
import { PoseDomeView } from '@/components/three/PoseDomeView';
import Modal from '@/components/ui/Modal';
import { Camera, CheckCircle2, ShieldCheck, Sparkles, User, Bell, ArrowRight, ArrowLeft } from 'lucide-react';
import toast from 'react-hot-toast';

interface FaceRegistrationWizardProps {
  isOpen: boolean;
  onClose: () => void;
  onComplete?: () => void;
}

export default function FaceRegistrationWizard({
  isOpen,
  onClose,
  onComplete,
}: FaceRegistrationWizardProps) {
  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [capturedAngles, setCapturedAngles] = useState<{
    front: boolean;
    left: boolean;
    right: boolean;
    up: boolean;
    down: boolean;
  }>({
    front: false,
    left: false,
    right: false,
    up: false,
    down: false,
  });

  const [currentAngle, setCurrentAngle] = useState<'front' | 'left' | 'right' | 'up' | 'down'>('front');

  const anglesList: Array<{ id: 'front' | 'left' | 'right' | 'up' | 'down'; label: string; desc: string }> = [
    { id: 'front', label: 'Front Facing', desc: 'Look straight into the camera lens' },
    { id: 'left', label: 'Left Turn (30°)', desc: 'Slightly turn head to your left' },
    { id: 'right', label: 'Right Turn (30°)', desc: 'Slightly turn head to your right' },
    { id: 'up', label: 'Tilted Up', desc: 'Tilt head slightly upward' },
    { id: 'down', label: 'Tilted Down', desc: 'Tilt head slightly downward' },
  ];

  const handleCaptureAngle = () => {
    setCapturedAngles((prev) => ({ ...prev, [currentAngle]: true }));
    toast.success(`Captured ${currentAngle.toUpperCase()} angle vector!`);

    const uncaptured = anglesList.find((a) => a.id !== currentAngle && !capturedAngles[a.id]);
    if (uncaptured) {
      setCurrentAngle(uncaptured.id);
    }
  };

  const completedCount = Object.values(capturedAngles).filter(Boolean).length;
  const isAllCaptured = completedCount === 5;

  const handleFinish = () => {
    toast.success('Onboarding complete! 5 Face Vectors encrypted & registered.');
    if (onComplete) onComplete();
    onClose();
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="First-Time Student Onboarding & Face Registration">
      <div className="space-y-6">
        {/* Wizard Stepper Progress Bar */}
        <div className="flex items-center justify-between relative">
          <div className="absolute top-1/2 left-0 w-full h-0.5 bg-slate-200 dark:bg-white/10 -z-10 -translate-y-1/2" />
          {[1, 2, 3, 4].map((s) => (
            <div
              key={s}
              className={`w-9 h-9 rounded-full font-mono text-xs font-bold flex items-center justify-center transition-all ${
                step === s
                  ? 'bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-lg scale-110'
                  : step > s
                  ? 'bg-emerald-500 text-white'
                  : 'bg-slate-200 dark:bg-slate-800 text-slate-500 dark:text-slate-400'
              }`}
            >
              {step > s ? <CheckCircle2 className="w-5 h-5" /> : s}
            </div>
          ))}
        </div>

        {/* Step 1: Profile Setup */}
        {step === 1 && (
          <div className="space-y-4 text-slate-900 dark:text-white">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-2xl bg-[#6366f1]/15 text-[#0ea5e9]">
                <User className="size-icon-section" />
              </div>
              <div>
                <h3 className="text-base font-sora font-bold">Step 1: Confirm Profile Details</h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">Verify your enrollment data before vector extraction.</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs font-mono p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10">
              <div><span className="text-slate-500">Name:</span> <strong className="text-slate-900 dark:text-white">Balaji R</strong></div>
              <div><span className="text-slate-500">Roll No:</span> <strong className="text-[#0ea5e9]">22CS1A0541</strong></div>
              <div><span className="text-slate-500">Dept:</span> <strong className="text-indigo-600 dark:text-indigo-400">CSE (AI & ML)</strong></div>
              <div><span className="text-slate-500">Semester:</span> <strong className="text-slate-900 dark:text-white">Semester 4</strong></div>
            </div>

            <button
              type="button"
              onClick={() => setStep(2)}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs flex items-center justify-center gap-2 cursor-pointer shadow-md"
            >
              Confirm & Proceed to Face Registration <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Step 2: 5-Angle Face Registration */}
        {step === 2 && (
          <div className="space-y-4 text-slate-900 dark:text-white">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Camera className="w-5 h-5 text-[#0ea5e9]" />
                <h3 className="text-base font-sora font-bold">Step 2: 5-Angle Vector Capture</h3>
              </div>
              <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30">
                {completedCount}/5 Angles
              </span>
            </div>

            {/* Simulated Live Camera View */}
            <div className="relative w-full h-56 rounded-2xl bg-slate-950 border-2 border-dashed border-[#0ea5e9]/50 flex flex-col items-center justify-center overflow-hidden">
              <div className="absolute inset-0 bg-gradient-to-t from-slate-950/80 via-transparent to-slate-950/40" />
              <div className="w-32 h-40 rounded-full border-2 border-cyan-400/80 animate-pulse relative flex items-center justify-center">
                <Camera className="size-icon-tile text-cyan-400" />
              </div>

              <div className="absolute bottom-3 text-center z-10">
                <p className="text-xs font-sora font-semibold text-white">
                  Current Angle: <span className="text-[#0ea5e9] uppercase">{currentAngle}</span>
                </p>
                <p className="text-[11px] text-slate-300 font-mono">
                  {anglesList.find((a) => a.id === currentAngle)?.desc}
                </p>
              </div>
            </div>

            {/* T6.4 — pose coverage. The chips below say which angles are done;
                the dome also says *where to turn next*, because a marker's
                position is the instruction. Falls back to a list without
                WebGL. */}
            <PoseDomeView
              markers={anglesList.map((a) => ({ id: a.id, captured: Boolean(capturedAngles[a.id]) }))}
              active={currentAngle}
            />

            {/* Angle Selection Chips */}
            <div className="grid grid-cols-5 gap-1.5">
              {anglesList.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => setCurrentAngle(a.id)}
                  className={`p-2 rounded-xl text-[11px] font-mono text-center border transition-all cursor-pointer ${
                    capturedAngles[a.id]
                      ? 'bg-emerald-500/20 border-emerald-500 text-emerald-600 dark:text-[#00E896]'
                      : currentAngle === a.id
                      ? 'bg-[#6366f1]/20 border-[#0ea5e9] text-[#0ea5e9]'
                      : 'bg-slate-100 dark:bg-white/5 border-slate-200 dark:border-white/10 text-slate-500'
                  }`}
                >
                  {a.label.split(' ')[0]} {capturedAngles[a.id] ? '✓' : ''}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={handleCaptureAngle}
                className="flex-1 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-white font-sora font-semibold text-xs border border-cyan-500/40 hover:bg-slate-200 dark:hover:bg-slate-700 cursor-pointer transition-colors"
              >
                📸 Capture {currentAngle.toUpperCase()} Angle
              </button>

              <button
                type="button"
                disabled={!isAllCaptured}
                onClick={() => setStep(3)}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs disabled:opacity-40 cursor-pointer shadow-md flex items-center justify-center gap-1.5"
              >
                Next <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        {/* Step 3: Notification Preferences */}
        {step === 3 && (
          <div className="space-y-4 text-slate-900 dark:text-white">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-2xl bg-[#6366f1]/15 text-[#0ea5e9]">
                <Bell className="size-icon-section" />
              </div>
              <div>
                <h3 className="text-base font-sora font-bold">Step 3: Notification Preferences</h3>
                <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">Select what alerts you want to receive.</p>
              </div>
            </div>

            <div className="space-y-2">
              {[
                { title: 'Low Attendance Warnings (<75%)', desc: 'Get alerted 3 weeks before shortage threshold' },
                { title: 'Class Timetable & Reschedule Shifts', desc: 'Real-time room or timing changes' },
                { title: 'Assessment Marks & Assignment Deadlines', desc: 'Instant notifications when grades drop' },
                { title: 'Co-Curricular Approval Status', desc: 'Alerts when HOD approves activity certificates' },
              ].map((item, i) => (
                <label key={i} className="flex items-start gap-3 p-3 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 cursor-pointer">
                  <input type="checkbox" defaultChecked className="mt-1 rounded text-[#6366f1] focus:ring-[#0ea5e9]" />
                  <div>
                    <div className="text-xs font-semibold">{item.title}</div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">{item.desc}</div>
                  </div>
                </label>
              ))}
            </div>

            <div className="flex items-center gap-3 pt-2">
              <button
                type="button"
                onClick={() => setStep(2)}
                className="py-2.5 px-4 rounded-xl border border-slate-300 dark:border-white/10 text-xs font-sora font-medium text-slate-700 dark:text-slate-300"
              >
                <ArrowLeft className="w-4 h-4 inline" /> Back
              </button>
              <button
                type="button"
                onClick={() => setStep(4)}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs flex items-center justify-center gap-1.5 cursor-pointer shadow-md"
              >
                Proceed to Final Summary <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        {/* Step 4: Done & Summary */}
        {step === 4 && (
          <div className="space-y-4 text-center text-slate-900 dark:text-white">
            <div className="w-16 h-16 mx-auto rounded-full bg-emerald-500/20 text-emerald-500 flex items-center justify-center border border-emerald-500/40">
              <ShieldCheck className="size-icon-tile animate-bounce" />
            </div>

            <div>
              <h3 className="text-xl font-sora font-bold">Onboarding Complete!</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">
                Your 5 biometric face vectors have been encrypted with AES-256 and synced to VFSTR edge nodes.
              </p>
            </div>

            <div className="p-4 rounded-2xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 text-left text-xs font-mono space-y-1.5">
              <div className="flex justify-between">
                <span className="text-slate-500">Registered Student:</span>
                <span className="font-bold">Balaji R (22CS1A0541)</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Biometric Status:</span>
                <span className="text-emerald-600 dark:text-[#00E896] font-bold">5/5 Angles Extracted ✓</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Compliance:</span>
                <span className="text-[#0ea5e9] font-bold">DPDP Act 2023 Compliant</span>
              </div>
            </div>

            <button
              type="button"
              onClick={handleFinish}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-bold text-xs flex items-center justify-center gap-2 cursor-pointer shadow-lg"
            >
              <Sparkles className="w-4 h-4" /> Go to SmartClass Dashboard
            </button>
          </div>
        )}
      </div>
    </Modal>
  );
}
