import { ButtonHTMLAttributes, forwardRef } from 'react'
import clsx from 'clsx'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'primary', size = 'md', isLoading, children, ...props }, ref) => {
    const base = "inline-flex items-center justify-center rounded-lg font-medium transition-all active:scale-95 disabled:opacity-50 disabled:pointer-events-none focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-offset-[#0a0f1e]"
    
    const variants = {
      primary: "bg-gradient-to-r from-accent-cyan to-blue-600 text-white hover:shadow-[0_0_15px_rgba(0,212,255,0.4)] border border-accent-cyan/50",
      secondary: "glass text-white hover:bg-white/10",
      danger: "bg-red-500/20 text-red-400 border border-red-500/50 hover:bg-red-500/30 hover:shadow-[0_0_15px_rgba(248,113,113,0.3)]",
      ghost: "text-gray-400 hover:text-white hover:bg-white/5",
    }
    
    const sizes = {
      sm: "h-8 px-3 text-xs",
      md: "h-10 px-4 text-sm",
      lg: "h-12 px-6 text-base",
    }

    return (
      <button ref={ref} className={clsx(base, variants[variant], sizes[size], className)} disabled={isLoading || props.disabled} {...props}>
        {isLoading ? <span className="mr-2 inline-block w-4 h-4 border-2 border-white/20 border-t-white rounded-full animate-spin" /> : null}
        {children}
      </button>
    )
  }
)
Button.displayName = 'Button'