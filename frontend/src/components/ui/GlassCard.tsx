import { motion } from 'framer-motion'
import { ReactNode } from 'react'
import { cn } from '@/utils/cn'

interface GlassCardProps {
  children: ReactNode
  className?: string
  glow?: 'cyan' | 'violet' | 'green' | 'red' | 'none'
  hover?: boolean
  padding?: 'sm' | 'md' | 'lg' | 'none'
  animate?: boolean
  onClick?: React.MouseEventHandler<HTMLDivElement>
}

export default function GlassCard({
  children,
  className,
  glow = 'none',
  hover = false,
  padding = 'md',
  animate = false,
  onClick,
}: GlassCardProps) {
  const paddingClasses = {
    sm: 'p-4',
    md: 'p-6',
    lg: 'p-8',
    none: 'p-0',
  }

  const Component = animate ? motion.div : 'div'

  const baseClass = cn(
    'glass',
    paddingClasses[padding],
    glow !== 'none' && `glow-${glow}`,
    hover && 'cursor-pointer glass-hover',
    className
  )

  const motionProps = animate
    ? {
        initial: { opacity: 0, y: 16 },
        animate: { opacity: 1, y: 0 },
        transition: { duration: 0.5, ease: 'easeOut' },
      }
    : {}

  return (
    <Component className={baseClass} onClick={onClick} {...motionProps}>
      {children}
    </Component>
  )
}

GlassCard.displayName = 'GlassCard'