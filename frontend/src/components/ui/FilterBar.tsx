import { ReactNode } from 'react'
import { Button } from './Button'

interface FilterBarProps {
  children: ReactNode
  onReset?: () => void
  className?: string
}

export default function FilterBar({ children, onReset, className }: FilterBarProps) {
  return (
    <div className={[
        'flex items-center gap-4 px-4 py-3 bg-white/80 dark:bg-slate-900/60 backdrop-blur-xl border border-slate-200 dark:border-white/10 rounded-2xl shadow-xs text-slate-900 dark:text-slate-100',
        'overflow-x-auto overflow-y-hidden',
        'max-w-full min-w-0',
        className || ''
      ].join(' ')}>
      <div className="flex items-center gap-3 whitespace-nowrap flex-shrink-0">
        {children}
      </div>
      
      {onReset && (
        <div className="flex-shrink-0 ml-auto pl-4 flex items-center">
          <Button
            variant="ghost"
            size="sm"
            onClick={onReset}
            className="text-muted hover:text-primary"
          >
            Reset
          </Button>
        </div>
      )}
    </div>
  )
}

FilterBar.displayName = 'FilterBar'