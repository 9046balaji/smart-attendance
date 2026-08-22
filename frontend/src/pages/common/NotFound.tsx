import { Link } from 'react-router-dom'

export const NotFound = () => {
  return (
    <div className="h-screen w-full flex flex-col items-center justify-center bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-white">
      <h1 className="text-6xl font-sora font-bold text-cyan-500 mb-4">404</h1>
      <p className="text-xl text-slate-600 dark:text-slate-400 mb-8 font-mono">Page not found</p>
      <Link to="/" className="px-6 py-3 bg-cyan-600 hover:bg-cyan-500 text-white rounded-xl transition-all shadow-lg font-sora font-semibold text-xs cursor-pointer">
        Return to Dashboard
      </Link>
    </div>
  )
}