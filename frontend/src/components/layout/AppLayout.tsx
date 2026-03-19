import { Outlet } from 'react-router-dom'
import { Sidebar } from './Sidebar'
import { Header } from './Header'

export const AppLayout = () => {
  return (
    <div className="flex h-screen overflow-hidden mesh-bg relative">
      <div className="absolute inset-0 bg-primary-navy/80 z-0 pointer-events-none" />
      <Sidebar />
      <div className="flex-1 flex flex-col relative z-10 overflow-hidden">
        <Header />
        <main className="flex-1 overflow-x-hidden overflow-y-auto bg-transparent p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}