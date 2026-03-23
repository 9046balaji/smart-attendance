import { Navigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';

interface PrivateRouteProps {
  children: React.ReactNode;
  allowedRoles?: string[]; // if omitted, any authenticated user can access
  redirectTo?: string; // default: "/login"
}

export const PrivateRoute = ({ children, allowedRoles, redirectTo = '/login' }: PrivateRouteProps) => {
  const { isAuthenticated, role } = useAuthStore();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  // If authenticated but role is null, treat as unauthenticated
  if (!role) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  if (allowedRoles && !allowedRoles.includes(role)) {
    return <Navigate to="/unauthorized" replace />;
  }

  return children;
};