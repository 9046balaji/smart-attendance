import clsx from 'clsx'

export const Badge = ({ children, status }: { children: React.ReactNode, status: string }) => {
  const styles: Record<string, string> = {
    Present: 'bg-green-500/20 text-green-400 border border-green-500/30 font-semibold',
    Absent: 'bg-red-500/20 text-red-400 border border-red-500/30',
    Late: 'bg-yellow-500/20 text-yellow-400 border border-yellow-500/30',
    active: 'bg-accent-cyan/20 text-accent-cyan border border-accent-cyan/30',
    completed: 'bg-white/10 text-gray-300 border border-white/20',
    online: 'bg-green-500/20 text-green-400 border border-green-500/30',
    offline: 'bg-red-500/20 text-red-400 border border-red-500/30 animate-pulse',
  }
  
  return (
    <span className={clsx("px-2.5 py-0.5 rounded-full text-xs box-border", styles[status] || 'bg-white/10 text-gray-300')}>
      {children}
    </span>
  )
}