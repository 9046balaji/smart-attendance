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
  const { isAuthenticated, role, hasHydrated, token } = useAuthStore();
  const location = useLocation();
  const resolvedAllowedRoles = allowedRoles ?? (pageId ? getAllowedRolesForPage(pageId) : undefined);

  const tokenRole = (() => {
    if (!token) return null;
    try {
      const payloadPart = token.split('.')[1];
      if (!payloadPart) return null;
      const base64 = payloadPart.replace(/-/g, '+').replace(/_/g, '/');
      const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
      const payload = JSON.parse(atob(padded)) as { role?: Role };
      return payload.role ?? null;
    } catch {
      return null;
    }
  })();

  const effectiveAuthenticated = isAuthenticated || !!token;
  const effectiveRole = role ?? tokenRole;

  if (!hasHydrated && !token) {
    return null;
  }

  if (!effectiveAuthenticated) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  // If authenticated but role is null, treat as unauthenticated
  if (!effectiveRole) {
    return <Navigate to={redirectTo} replace state={{ from: location }} />;
  }

  if (resolvedAllowedRoles && !resolvedAllowedRoles.includes(effectiveRole)) {
    track('auth.access_denied', {
      path: location.pathname,
      userRole: effectiveRole,
    });
    return <Navigate to="/unauthorized" replace />;
  }

  return children;
};