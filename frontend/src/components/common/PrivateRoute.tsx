import { useNavigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';

interface PrivateRouteProps {
  children: React.ReactNode;
  allowedRoles?: string[]; // if omitted, any authenticated user can access
  redirectTo?: string; // default: "/login"
}

export const PrivateRoute = ({ children, allowedRoles, redirectTo = '/login' }: PrivateRouteProps) => {
  const { isAuthenticated, role } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();

  if (!isAuthenticated) {
    navigate(redirectTo, { replace: true, state: { from: location } });
    return null;
  }

  // If authenticated but role is null, treat as unauthenticated
  if (!role) {
    navigate(redirectTo, { replace: true, state: { from: location } });
    return null;
  }

  if (allowedRoles && !allowedRoles.includes(role)) {
    navigate('/unauthorized', { replace: true });
    return null;
  }

  return children;
};