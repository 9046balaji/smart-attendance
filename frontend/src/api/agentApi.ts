import axios from 'axios';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const agentApi = {
  // Health & Diagnostics
  getDetailedHealth: async () => {
    const res = await axios.get(`${API_URL}/api/v1/health/detailed`);
    return res.data;
  },
  diagnoseHealth: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/diagnose/health`);
    return res.data;
  },
  diagnoseGpu: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/diagnose/gpu`);
    return res.data;
  },
  diagnoseTroubleshoot: async (service: string, query: string) => {
    const res = await axios.post(`${API_URL}/api/v1/agent/diagnose/troubleshoot`, { service, query });
    return res.data;
  },

  // Photo Quality
  analyzePhotoQuality: async (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await axios.post(`${API_URL}/api/v1/agent/photo-quality`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return res.data;
  },

  // FAISS Lifecycle
  getFaissStatus: async () => {
    const res = await axios.get(`${API_URL}/api/v1/agent/faiss/status`);
    return res.data;
  },
  validateFaiss: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/faiss/validate`);
    return res.data;
  },
  backupFaiss: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/faiss/backup`);
    return res.data;
  },
  restoreFaiss: async (backup_path?: string) => {
    const res = await axios.post(`${API_URL}/api/v1/agent/faiss/restore`, { backup_path });
    return res.data;
  },
  rebuildFaiss: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/faiss/rebuild`);
    return res.data;
  },
  compactFaiss: async () => {
    const res = await axios.post(`${API_URL}/api/v1/agent/faiss/compact`);
    return res.data;
  },
};
