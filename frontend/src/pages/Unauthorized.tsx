import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { Lock, AlertTriangle } from 'lucide-react'
import { getRoleLabel } from '@/utils/roleGuard'

export default function Unauthorized() {
  const navigate = useNavigate()
  const { user } = useAuthStore()

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden" style={{ background: '#0a0f1e' }}>
      {/* Animated background orbs */}
      <div className="absolute inset-0 overflow-hidden">
        <motion.div
          className="absolute -top-40 -right-40 w-80 h-80 bg-cyan/10 rounded-full blur-3xl"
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
          className="absolute -bottom-40 -left-40 w-80 h-80 bg-violet/10 rounded-full blur-3xl"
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
        {/* Lock Icon */}
        <motion.div
          initial={{ scale: 0.8, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ delay: 0.2, duration: 0.4 }}
          className="w-24 h-24 mx-auto mb-6 rounded-full bg-red-500/10 flex items-center justify-center"
        >
          <Lock className="w-12 h-12 text-red-500" />
        </motion.div>

        {/* Title */}
        <motion.h1
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.4 }}
          className="text-3xl font-sora font-bold text-white mb-2"
        >
          Access Restricted
        </motion.h1>

        {/* Message */}
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.4, duration: 0.4 }}
          className="text-muted text-sm mb-6"
        >
          You don&apos;t have permission to view this page
        </motion.p>

        {/* User role info */}
        {user && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.5, duration: 0.4 }}
            className="mb-8 p-4 bg-white/5 border border-white/10 rounded-xl backdrop-blur-sm"
          >
            <div className="flex items-center justify-center gap-2 text-sm">
              <AlertTriangle className="w-4 h-4 text-warning" />
              <span className="text-gray-300">Your role:</span>
              <span className="px-2 py-1 rounded-full bg-cyan/20 text-cyan text-xs font-medium border border-cyan/30">
                {getRoleLabel(user.role)}
              </span>
            </div>
          </motion.div>
        )}

        {/* Return button */}
        <motion.button
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6, duration: 0.3 }}
          whileHover={{ scale: 1.02 }}
          whileTap={{ scale: 0.98 }}
          onClick={() => navigate('/overview')}
          className="inline-flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-cyan to-violet text-white font-medium rounded-xl transition-all shadow-lg shadow-cyan/20 hover:shadow-cyan/30"
        >
          Return to Dashboard
        </motion.button>
      </motion.div>
    </div>
  )
}
