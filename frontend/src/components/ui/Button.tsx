import { ButtonHTMLAttributes, forwardRef } from 'react';
import clsx from 'clsx';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'gradient' | 'outline';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'primary', size = 'md', isLoading, children, disabled, ...props }, ref) => {
    const base =
      'inline-flex items-center justify-center font-semibold transition-all duration-300 rounded-xl cursor-pointer active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus:outline-none focus:ring-2 focus:ring-[#6C63FF]/50';

    const variants = {
      primary:
        'bg-gradient-to-r from-[#6C63FF] to-[#00D4FF] text-white shadow-lg shadow-[#6C63FF]/20 hover:shadow-[0_0_20px_rgba(108,99,255,0.5)] border border-white/10 btn-shimmer',
      gradient:
        'bg-gradient-to-r from-[#6C63FF] via-[#8B5CF6] to-[#00D4FF] text-white shadow-xl hover:shadow-[0_0_25px_rgba(0,212,255,0.5)] border border-white/20 btn-shimmer',
      secondary:
        'bg-slate-100 dark:bg-white/10 text-slate-800 dark:text-slate-100 border border-slate-300 dark:border-white/15 hover:bg-slate-200 dark:hover:bg-white/20 hover:text-slate-900 dark:hover:text-white',
      danger:
        'bg-rose-50 dark:bg-rose-500/20 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-500/40 hover:bg-rose-100 dark:hover:bg-rose-500/30 hover:shadow-[0_0_20px_rgba(244,63,94,0.3)]',
      outline:
        'bg-transparent text-cyan-700 dark:text-[#00D4FF] border border-cyan-500/40 hover:bg-cyan-50 dark:hover:bg-[#00D4FF]/10 hover:border-cyan-500',
      ghost:
        'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-white/5',
    };

    const sizes = {
      sm: 'h-8 px-3 text-xs gap-1.5',
      md: 'h-10 px-4 text-sm gap-2',
      lg: 'h-12 px-6 text-base gap-2.5',
    };

    return (
      <button
        ref={ref}
        className={clsx(base, variants[variant], sizes[size], className)}
        disabled={isLoading || disabled}
        {...props}
      >
        {isLoading ? (
          <span className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin shrink-0" />
        ) : null}
        {children}
      </button>
    );
  }
);

Button.displayName = 'Button';
export default Button;