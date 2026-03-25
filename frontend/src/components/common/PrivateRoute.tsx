import { Navigate, useLocation } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { getAllowedRolesForPage } from '@/utils/roleGuard';
import type { Role } from '@/types/api';
import { track } from '@/utils/telemetry';

interface PrivateRouteProps {
  children: React.ReactNode;
  allowedRoles?: Role[]; // optional explicit override
  pageId?: string; // derive allowed roles from ROLE_PAGES when provided
  redirectTo?: string; // default: "/login"
}

export const PrivateRoute = ({ children, allowedRoles, pageId, redirectTo = '/login' }: PrivateRouteProps) => {
  const { isAuthenticated, role } = useAuthStore();
  const location = useLocation();
  const resolvedAllowedRoles = allowedRoles ?? (pageId ? getAllowedRolesForPage(pageId) : undefined);

  if (!isAuthenticated) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  // If authenticated but role is null, treat as unauthenticated
  if (!role) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  if (resolvedAllowedRoles && !resolvedAllowedRoles.includes(role)) {
    track('auth.access_denied', {
      path: location.pathname,
      userRole: role,
    });
    return <Navigate to="/unauthorized" replace />;
  }

  return children;
};