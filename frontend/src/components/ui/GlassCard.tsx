import { ReactNode } from 'react'
import clsx from 'clsx'

export const GlassCard = ({ children, className }: { children: ReactNode, className?: string }) => {
  return (
    <div className={clsx("glass-card p-6", className)}>
      {children}
    </div>
  )
}