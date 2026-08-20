import apiClient, { typedApi, getToken, setToken, clearToken, downloadFile, uploadFile } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const api = apiClient;
export { typedApi, getToken, setToken, clearToken, downloadFile, uploadFile, ENDPOINTS };

export default api;
