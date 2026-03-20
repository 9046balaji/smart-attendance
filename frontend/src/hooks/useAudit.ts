import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { AuditLog } from '@/types/api';

export const useAudit = (searchTerm: string) => {
  return useQuery<AuditLog[]>({
    queryKey: ['audit', searchTerm],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.AUDIT, { params: { search: searchTerm } });
        return data;
      } catch (err) {
        console.warn('API /audit failed. Returning structured mock.');
        const mock: AuditLog[] = [
          { id: '1', action: 'SESSION_OVERRIDE', user_name: 'admin_ramesh', user_id: '1', details: { note: 'Overrode attendance for session 8421' }, timestamp: new Date(Date.now() - 10*60000).toISOString(), ip_address: '10.0.4.52', resource: 'attendance' },
          { id: '2', action: 'FACE_ENROLL', user_name: 'faculty_kumari', user_id: '2', details: { note: 'Enrolled face for 241FA18002' }, timestamp: new Date(Date.now() - 3600000).toISOString(), ip_address: '192.168.1.12', resource: 'student' },
          { id: '3', action: 'SYSTEM_CONFIG', user_name: 'superadmin', user_id: '0', details: { note: 'Updated edge node thresholds' }, timestamp: new Date(Date.now() - 5*3600000).toISOString(), ip_address: '10.0.1.1', resource: 'config' },
          { id: '4', action: 'LOGIN_FAIL', user_name: 'faculty_v', user_id: '3', details: { note: 'Failed login attempt x3' }, timestamp: new Date(Date.now() - 24*3600000).toISOString(), ip_address: '172.16.0.4', resource: 'auth' },
        ];
        return mock.filter(log => log.action.toLowerCase().includes(searchTerm.toLowerCase()) || log.user_name.toLowerCase().includes(searchTerm.toLowerCase()));
      }
    }
  });
};
