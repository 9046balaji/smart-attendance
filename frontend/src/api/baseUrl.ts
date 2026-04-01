const trimTrailingSlash = (value: string): string => value.replace(/\/+$/, '');

export const getApiBaseUrl = (): string => {
  const configured = import.meta.env.VITE_API_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return trimTrailingSlash(configured.trim());
  }

  // Default to same-origin and rely on dev proxy for local backend routing.
  return trimTrailingSlash(window.location.origin);
};
