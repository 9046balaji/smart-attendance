import { motion } from 'framer-motion';
import { ReactNode } from 'react';
import { cn } from '@/utils/cn';

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  glow?: 'cyan' | 'violet' | 'green' | 'red' | 'amber' | 'none';
  hover?: boolean;
  padding?: 'sm' | 'md' | 'lg' | 'none';
  animate?: boolean;
  isRisk?: boolean; // Red border pulse if attendance < 75%
  onClick?: React.MouseEventHandler<HTMLDivElement>;
}

export default function GlassCard({
  children,
  className,
  glow = 'none',
  hover = false,
  padding = 'md',
  animate = false,
  isRisk = false,
  onClick,
}: GlassCardProps) {
  const paddingClasses = {
    sm: 'p-4',
    md: 'p-6',
    lg: 'p-8',
    none: 'p-0',
  };

  const Component = animate ? motion.div : 'div';

  const baseClass = cn(
    'relative overflow-hidden rounded-2xl bg-white dark:bg-[#0f172a]/70 border border-slate-200 dark:border-slate-800/80 shadow-sm dark:shadow-lg transition-all duration-200 text-slate-900 dark:text-slate-100',
    paddingClasses[padding],
    glow === 'cyan' && 'border-cyan-400 dark:border-cyan-500/40 shadow-[0_0_20px_rgba(14,165,233,0.15)]',
    glow === 'violet' && 'border-indigo-400 dark:border-indigo-500/40 shadow-[0_0_20px_rgba(99,102,241,0.15)]',
    glow === 'green' && 'border-emerald-400 dark:border-emerald-500/40 shadow-[0_0_20px_rgba(16,185,129,0.15)]',
    glow === 'red' && 'border-rose-400 dark:border-rose-500/50 shadow-[0_0_20px_rgba(244,63,94,0.2)]',
    glow === 'amber' && 'border-amber-400 dark:border-amber-500/40 shadow-[0_0_20px_rgba(245,158,11,0.15)]',
    isRisk && 'risk-pulse-red border-rose-500/70',
    (hover || Boolean(onClick)) && 'cursor-pointer hover:border-slate-300 dark:hover:border-slate-700 hover:bg-slate-50 dark:hover:bg-[#1e293b]/60 hover:-translate-y-0.5',
    className
  );

  const motionProps = animate
    ? {
        initial: { opacity: 0, y: 15 },
        animate: { opacity: 1, y: 0 },
        transition: { duration: 0.3, ease: 'easeOut' },
      }
    : {};

  return (
    <Component className={baseClass} onClick={onClick} {...motionProps}>
      {children}
    </Component>
  );
}

GlassCard.displayName = 'GlassCard';