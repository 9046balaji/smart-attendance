import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { Lock, AlertTriangle } from 'lucide-react'
import { getRoleLabel } from '@/utils/roleGuard'

export default function Unauthorized() {
  const navigate = useNavigate()
  const { user } = useAuthStore()

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden bg-white dark:bg-[#070a14] text-slate-900 dark:text-white font-mono text-xs">
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        <motion.div
          className="absolute -top-40 -right-40 w-80 h-80 bg-[#0ea5e9]/10 rounded-full blur-3xl"
          animate={{
            scale: [1, 1.2, 1],
            opacity: [0.3, 0.5, 0.3],
          }}
          transition={{
            duration: 8,
            repeat: Infinity,
            ease: 'easeInOut',
          }}
        />
        <motion.div
          className="absolute -bottom-40 -left-40 w-80 h-80 bg-[#6366f1]/10 rounded-full blur-3xl"
          animate={{
            scale: [1.2, 1, 1.2],
            opacity: [0.3, 0.5, 0.3],
          }}
          transition={{
            duration: 8,
            repeat: Infinity,
            ease: 'easeInOut',
          }}
        />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="relative z-10 text-center px-6 max-w-md"
      >
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ delay: 0.2, duration: 0.4 }}
          className="w-20 h-20 mx-auto mb-6 rounded-2xl bg-rose-500/15 border border-rose-500/30 flex items-center justify-center"
        >
          <Lock className="size-icon-state text-rose-500" />
        </motion.div>

        <motion.h1
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.4 }}
          className="text-2xl font-sora font-bold text-slate-900 dark:text-white mb-2"
        >
          Access Restricted
        </motion.h1>

        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.4, duration: 0.4 }}
          className="text-slate-500 text-xs mb-6 font-mono"
        >
          You do not have administrative permission to access this resource.
        </motion.p>

        {user && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.5, duration: 0.4 }}
            className="mb-8 p-4 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl"
          >
            <div className="flex items-center justify-center gap-2 text-xs font-mono">
              <AlertTriangle className="w-4 h-4 text-amber-500" />
              <span className="text-slate-600 dark:text-slate-300">Your role:</span>
              <span className="px-2.5 py-0.5 rounded-full bg-[#0ea5e9]/20 text-[#0ea5e9] text-[10px] font-bold uppercase border border-[#0ea5e9]/30 font-sora">
                {getRoleLabel(user.role)}
              </span>
            </div>
          </motion.div>
        )}

        <motion.button
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6, duration: 0.3 }}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.98 }}
          onClick={() => navigate('/overview')}
          className="inline-flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white font-sora font-semibold text-xs rounded-xl shadow-md cursor-pointer transition-all"
        >
          Return to Dashboard
        </motion.button>
      </motion.div>
    </div>
  )
}
