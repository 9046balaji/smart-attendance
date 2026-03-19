import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { Login } from '@/pages/Login'
import { Overview } from '@/pages/Overview'
import { Attendance } from '@/pages/Attendance'
import { Sessions } from '@/pages/Sessions'
import { Override } from '@/pages/Override'
import { Students } from '@/pages/Students'
import { Timetable } from '@/pages/Timetable'
import { Summary } from '@/pages/Summary'
import { Devices } from '@/pages/Devices'
import { Users } from '@/pages/Users'
import { Audit } from '@/pages/Audit'
import { NotFound } from '@/pages/NotFound'
import { useAuthStore } from '@/store/authStore'
import { useEffect } from 'react'

function ProtectedRoute({ children, allowedRoles }: { children: React.ReactNode, allowedRoles?: string[] }) {
  const { isAuthenticated, user, checkAuth } = useAuthStore()
  
  useEffect(() => {
    checkAuth()
  }, [checkAuth])

  if (!isAuthenticated) return <Navigate to="/login" replace />
  if (allowedRoles && user && !allowedRoles.includes(user.role)) return <Navigate to="/overview" replace />
  
  return <>{children}</>
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        
        <Route path="/" element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }>
          <Route index element={<Navigate to="/overview" replace />} />
          <Route path="overview" element={<Overview />} />
          <Route path="attendance" element={<Attendance />} />
          <Route path="summary" element={<Summary />} />
          
          <Route path="sessions" element={
            <ProtectedRoute allowedRoles={['superadmin', 'admin', 'faculty']}>
              <Sessions />
            </ProtectedRoute>
          } />
          
          <Route path="override" element={
            <ProtectedRoute allowedRoles={['superadmin', 'admin', 'faculty']}>
              <Override />
            </ProtectedRoute>
          } />
          
          <Route path="timetable" element={
            <ProtectedRoute allowedRoles={['superadmin', 'admin', 'faculty']}>
              <Timetable />
            </ProtectedRoute>
          } />
          
          <Route path="students" element={
            <ProtectedRoute allowedRoles={['superadmin', 'admin']}>
              <Students />
            </ProtectedRoute>
          } />
          
          <Route path="devices" element={
            <ProtectedRoute allowedRoles={['superadmin', 'admin']}>
              <Devices />
            </ProtectedRoute>
          } />
          
          <Route path="users" element={
            <ProtectedRoute allowedRoles={['superadmin']}>
              <Users />
            </ProtectedRoute>
          } />
          
          <Route path="audit" element={
            <ProtectedRoute allowedRoles={['superadmin']}>
              <Audit />
            </ProtectedRoute>
          } />
        </Route>
        
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App