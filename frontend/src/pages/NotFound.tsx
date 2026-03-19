import { Link } from 'react-router-dom'

export const NotFound = () => {
  return (
    <div className="h-screen w-full flex flex-col items-center justify-center bg-primary-navy text-white">
      <h1 className="text-6xl font-sora font-bold text-accent-cyan mb-4">404</h1>
      <p className="text-xl text-gray-400 mb-8">Page not found</p>
      <Link to="/" className="px-6 py-3 bg-white/10 hover:bg-white/20 rounded-lg transition-colors border border-white/10">
        Return to Dashboard
      </Link>
    </div>
  )
}