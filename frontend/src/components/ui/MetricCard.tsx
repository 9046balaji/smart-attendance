import { ReactNode } from 'react'
import { motion } from 'framer-motion'
import clsx from 'clsx'

interface Props {
  title: string;
  value: string | number;
  icon: ReactNode;
  trend?: string;
  color?: 'cyan' | 'violet' | 'green' | 'red';
}

export const MetricCard = ({ title, value, icon, trend, color = 'cyan' }: Props) => {
  const colorMap = {
    cyan: 'text-accent-cyan shadow-[0_0_15px_rgba(0,212,255,0.15)]',
    violet: 'text-accent-violet shadow-[0_0_15px_rgba(124,58,237,0.15)]',
    green: 'text-green-400 shadow-[0_0_15px_rgba(74,222,128,0.15)]',
    red: 'text-red-400 shadow-[0_0_15px_rgba(248,113,113,0.15)]',
  }

  return (
    <motion.div 
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className={clsx("glass p-5 rounded-xl border-l-[3px] flex items-center gap-4 relative overflow-hidden group", 
        color === 'cyan' ? 'border-l-accent-cyan' :
        color === 'violet' ? 'border-l-accent-violet' :
        color === 'green' ? 'border-l-green-400' : 'border-l-red-400'
      )}
    >
      <div className={clsx("absolute -right-4 -top-4 opacity-5 group-hover:scale-125 transition-transform duration-500", colorMap[color])}>
        <div className="w-24 h-24">{icon}</div>
      </div>
      
      <div className={clsx("w-12 h-12 rounded-lg bg-white/5 flex items-center justify-center", colorMap[color].split(' ')[0])}>
        {icon}
      </div>
      
      <div className="z-10">
        <h3 className="text-gray-400 text-sm font-medium">{title}</h3>
        <div className="flex items-baseline gap-2">
          <span className="text-2xl font-bold font-sora text-white">{value}</span>
          {trend && <span className="text-xs text-green-400">{trend}</span>}
        </div>
      </div>
    </motion.div>
  )
}