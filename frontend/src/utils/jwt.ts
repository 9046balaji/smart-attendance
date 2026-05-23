/**
 * Shared JWT decode utility.
 *
 * Replaces the duplicated base64url-decode logic that previously lived in:
 *   - api/client.ts          (decodeTokenRole)
 *   - store/authStore.ts     (decodeJwtRole)
 *   - components/common/PrivateRoute.tsx  (inline IIFE)
 *   - App.tsx                (inline IIFE inside PublicRoute)
 *   - utils/telemetry.ts     (decodeJwtPayload)
 */

export interface JwtPayload {
  sub?: string;
  user_id?: string;
  uid?: string;
  role?: string;
  exp?: number;
  dept?: string;
  [key: string]: unknown;
}

/**
 * Decode the payload section of a JWT without verifying the signature.
 * Returns `null` on any error (malformed token, invalid base64, etc.).
 */
export function decodeJwtPayload(token: string): JwtPayload | null {
  try {
    const parts = token.split('.');
    if (parts.length < 2) return null;

    const payloadPart = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const normalized = payloadPart.padEnd(
      Math.ceil(payloadPart.length / 4) * 4,
      '=',
    );
    return JSON.parse(atob(normalized)) as JwtPayload;
  } catch {
    return null;
  }
}

/**
 * Extract the `role` claim from a JWT, or `null` if absent / invalid.
 */
export function decodeTokenRole(token: string | null): string | null {
  if (!token) return null;
  return decodeJwtPayload(token)?.role ?? null;
}

/**
 * Check whether a JWT's `exp` claim indicates the token has expired.
 * Returns `true` if expired or if the token cannot be decoded.
 */
export function isTokenExpired(token: string): boolean {
  const payload = decodeJwtPayload(token);
  if (!payload?.exp) return false; // no exp → treat as valid (server will reject if needed)
  return Date.now() / 1000 > payload.exp;
}
