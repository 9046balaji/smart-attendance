import axios, { AxiosInstance, AxiosRequestConfig, InternalAxiosRequestConfig } from 'axios';
import { ENDPOINTS } from '@/api/endpoints';
import { decodeTokenRole } from '@/utils/jwt';
import { getApiBaseUrl } from '@/api/baseUrl';

const BYPASS_LOGIN_KEY = 'SMARTCLASS_DEV_BYPASS_LOGIN';

function isBypassModeEnabled(): boolean {
  if (!import.meta.env.DEV) return false; // dead code in production builds
  return window.localStorage.getItem(BYPASS_LOGIN_KEY) === 'on';
}

// Single source of truth for raw JWT storage.
export const getToken = (): string | null => localStorage.getItem('access_token');
export const setToken = (token: string): void => localStorage.setItem('access_token', token);
export const clearToken = (): void => localStorage.removeItem('access_token');

export const getRefreshToken = (): string | null => localStorage.getItem('refresh_token');
export const setRefreshToken = (token: string): void => localStorage.setItem('refresh_token', token);
export const clearRefreshToken = (): void => localStorage.removeItem('refresh_token');

// JWT decoding now uses the shared utility from '@/utils/jwt'

const baseURL = getApiBaseUrl();

const apiClient: AxiosInstance = axios.create({
  baseURL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

let isRefreshing = false;
type QueueItem = { resolve: (token: string) => void; reject: (err: unknown) => void };
let failedQueue: QueueItem[] = [];

function processQueue(error: unknown, token: string | null): void {
  failedQueue.forEach(({ resolve, reject }) => {
    if (error) reject(error);
    else resolve(token as string);
  });
  failedQueue = [];
}

const PUBLIC_ENDPOINTS = [ENDPOINTS.AUTH.LOGIN, ENDPOINTS.STUDENT_PORTAL.LOGIN];

apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    if (isBypassModeEnabled()) {
      return config;
    }

    const isPublic = PUBLIC_ENDPOINTS.some((ep) => config.url?.includes(ep));
    if (!isPublic) {
      const token = getToken();
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error?.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;

    if (!originalRequest) {
      return Promise.reject(error);
    }

    if (isBypassModeEnabled()) {
      return Promise.reject(error);
    }

    const token = getToken();

    const requestUrl = String(originalRequest?.url ?? '');
    const role = decodeTokenRole(token);
    const isStudentSession = role === 'student';
    const isStudentRequest = requestUrl.includes('/api/v1/student/');
    const isAuthTokenRequest = requestUrl.includes(ENDPOINTS.AUTH.LOGIN) || requestUrl.includes(ENDPOINTS.STUDENT_PORTAL.LOGIN);
    const isRefreshRequest = requestUrl.includes(ENDPOINTS.AUTH.REFRESH);

    // Student flow: try student-specific refresh first, then logout.
    if ((isStudentSession || isStudentRequest) && error.response?.status === 401) {
      if (originalRequest._retry) {
        window.dispatchEvent(new Event('auth:logout'));
        return Promise.reject(error);
      }
      const studentRefreshToken = getRefreshToken();
      if (!studentRefreshToken) {
        window.dispatchEvent(new Event('auth:logout'));
        return Promise.reject(error);
      }
      originalRequest._retry = true;
      try {
        const { data } = await axios.post<{ access_token: string }>(
          `${baseURL}${ENDPOINTS.STUDENT_PORTAL.REFRESH}`,
          { refresh_token: studentRefreshToken }
        );
        const newToken = data.access_token;
        setToken(newToken);
        apiClient.defaults.headers.common.Authorization = `Bearer ${newToken}`;
        originalRequest.headers = originalRequest.headers ?? {};
        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return apiClient(originalRequest);
      } catch {
        clearToken();
        clearRefreshToken();
        window.dispatchEvent(new Event('auth:logout'));
        return Promise.reject(error);
      }
    }

    if (error.response?.status !== 401 || originalRequest?._retry || isAuthTokenRequest || isRefreshRequest) {
      return Promise.reject(error);
    }

    // Do not trigger refresh for anonymous sessions.
    if (!token) {
      return Promise.reject(error);
    }

    if (isRefreshing) {
      return new Promise<string>((resolve, reject) => {
        failedQueue.push({ resolve, reject });
      })
        .then((token) => {
          originalRequest.headers = originalRequest.headers ?? {};
          originalRequest.headers.Authorization = `Bearer ${token}`;
          return apiClient(originalRequest);
        })
        .catch((err) => Promise.reject(err));
    }

    originalRequest._retry = true;
    isRefreshing = true;

    try {
      const refreshToken = getRefreshToken();
      if (!refreshToken) {
        clearToken();
        window.dispatchEvent(new Event('auth:logout'));
        return Promise.reject(new Error('No refresh token available'));
      }

      const { data } = await axios.post<{ access_token: string }>(
        `${baseURL}${ENDPOINTS.AUTH.REFRESH}`,
        { refresh_token: refreshToken },
        { withCredentials: true }
      );

      const newToken = data.access_token;
      setToken(newToken);
      processQueue(null, newToken);

      originalRequest.headers = originalRequest.headers ?? {};
      originalRequest.headers.Authorization = `Bearer ${newToken}`;
      return apiClient(originalRequest);
    } catch (refreshError) {
      processQueue(refreshError, null);
      clearToken();
      clearRefreshToken();
      window.dispatchEvent(new Event('auth:logout'));
      return Promise.reject(refreshError);
    } finally {
      isRefreshing = false;
    }
  }
);

export async function downloadFile(
  url: string,
  filename: string,
  params?: Record<string, unknown>
): Promise<void> {
  const response = await apiClient.get(url, { params, responseType: 'blob' });
  const objectUrl = URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(objectUrl);
}

export async function uploadFile<T>(
  url: string,
  formData: FormData,
  onProgress?: (percent: number) => void
): Promise<T> {
  const response = await apiClient.post<T>(url, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (e) => {
      if (onProgress && e.total) {
        onProgress(Math.round((e.loaded * 100) / e.total));
      }
    },
  });
  return response.data;
}

export const typedApi = {
  get: <T>(url: string, params?: Record<string, unknown>, config?: AxiosRequestConfig) =>
    apiClient.get<T>(url, { params, ...config }).then((r) => r.data),
  post: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
    apiClient.post<T>(url, data, config).then((r) => r.data),
  put: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
    apiClient.put<T>(url, data, config).then((r) => r.data),
  patch: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
    apiClient.patch<T>(url, data, config).then((r) => r.data),
  delete: <T>(url: string, config?: AxiosRequestConfig) =>
    apiClient.delete<T>(url, config).then((r) => r.data),
};

// Keep existing imports stable across the codebase.
export const api = apiClient;

export default apiClient;