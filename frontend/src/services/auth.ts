import { getToken, setToken, clearToken, setRefreshToken, clearRefreshToken } from '@/api/client';
import { useAuthStore } from '@/store/authStore';

export const authService = {
  getToken,
  setToken,
  clearToken,
  setRefreshToken,
  clearRefreshToken,
  
  isAuthenticated(): boolean {
    return useAuthStore.getState().isAuthenticated || !!getToken();
  },
  
  getUser() {
    return useAuthStore.getState().user;
  },
  
  logout() {
    return useAuthStore.getState().logout();
  }
};

export default authService;
