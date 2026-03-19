import { ReactNode } from 'react'
import { motion } from 'framer-motion'

export const PageHeader = ({ title, description, action }: { title: string, description?: string, action?: ReactNode }) => {
  return (
    <motion.div 
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      className="mb-8 flex flex-col sm:flex-row sm:items-end justify-between gap-4"
    >
      <div>
        <h1 className="text-2xl font-bold font-sora text-white">{title}</h1>
        {description && <p className="text-gray-400 mt-1">{description}</p>}
      </div>
      {action && <div>{action}</div>}
    </motion.div>
  )
}