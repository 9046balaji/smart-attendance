type TelemetryProperties = Record<string, unknown>;

const FRONTEND_EVENTS_ENDPOINT = '/api/v1/audit/frontend-events';

function readPersistedToken(): string | null {
  try {
    const raw = window.localStorage.getItem('auth-storage');
    if (!raw) return null;

    const parsed = JSON.parse(raw) as { state?: { token?: unknown } };
    const token = parsed?.state?.token;
    return typeof token === 'string' && token ? token : null;
  } catch {
    return null;
  }
}

function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split('.');
    if (parts.length < 2) return null;

    const payloadPart = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const normalized = payloadPart.padEnd(Math.ceil(payloadPart.length / 4) * 4, '=');
    const json = window.atob(normalized);
    return JSON.parse(json) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function readUserIdFromToken(): string | null {
  const token = readPersistedToken();
  if (!token) return null;

  const payload = decodeJwtPayload(token);
  if (!payload) return null;

  const rawUserId = payload.sub ?? payload.user_id ?? payload.uid;
  if (rawUserId === undefined || rawUserId === null) return null;

  const value = String(rawUserId).trim();
  return value || null;
}

function hashFNV1a(value: string): string {
  let hash = 0x811c9dc5;
  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

export function toOpaqueId(value: string | number | null | undefined): string | undefined {
  if (value === undefined || value === null) return undefined;
  const normalized = String(value).trim();
  if (!normalized) return undefined;
  return `id_${hashFNV1a(normalized)}`;
}

export function track(event: string, properties: TelemetryProperties = {}): void {
  try {
    const payload = {
      event,
      properties,
      timestamp: new Date().toISOString(),
      userId: readUserIdFromToken(),
    };

    if (import.meta.env.DEV) {
      console.info('[telemetry]', payload);
      return;
    }

    void fetch(FRONTEND_EVENTS_ENDPOINT, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      credentials: 'include',
      keepalive: true,
      body: JSON.stringify(payload),
    });
  } catch {
    // Telemetry must never impact user-facing flows.
  }
}
