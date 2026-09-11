import { motion } from 'framer-motion';
import { Link } from 'react-router-dom';
import { AlertCircle, ArrowLeft } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';

export const NotFound = () => {
  return (
    <div className="min-h-screen w-full flex flex-col items-center justify-center relative overflow-hidden bg-white dark:bg-[#070a14] text-slate-900 dark:text-white p-6 font-mono text-xs">
      {/* Background glowing spheres */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <motion.div
          className="absolute -top-40 -right-40 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl"
          animate={{ scale: [1, 1.2, 1], opacity: [0.3, 0.5, 0.3] }}
          transition={{ duration: 8, repeat: Infinity, ease: 'easeInOut' }}
        />
        <motion.div
          className="absolute -bottom-40 -left-40 w-96 h-96 bg-indigo-500/10 rounded-full blur-3xl"
          animate={{ scale: [1.2, 1, 1.2], opacity: [0.3, 0.5, 0.3] }}
          transition={{ duration: 8, repeat: Infinity, ease: 'easeInOut' }}
        />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="relative z-10 w-full max-w-md text-center"
      >
        <GlassCard glow="cyan" className="p-8 space-y-6">
          <div className="w-16 h-16 mx-auto rounded-2xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-xl shadow-cyan-500/20">
            <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[14px] flex items-center justify-center">
              <AlertCircle className="size-icon-tile text-cyan-400" />
            </div>
          </div>

          <div>
            <h1 className="text-5xl font-extrabold font-sora text-slate-900 dark:text-white tracking-tight">404</h1>
            <p className="text-sm font-bold font-sora text-cyan-400 mt-2">Route Not Discovered</p>
            <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-mono">
              The requested institutional resource does not exist or has been relocated in the matrix.
            </p>
          </div>

          <div className="pt-2">
            <Link
              to="/"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs shadow-md hover:scale-[1.02] active:scale-[0.98] transition-all cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              Return to Dashboard
            </Link>
          </div>
        </GlassCard>
      </motion.div>
    </div>
  );
};