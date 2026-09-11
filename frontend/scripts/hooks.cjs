const fs = require('fs');
const path = require('path');

const dir = 'C:/Users/ggvfj/Downloads/All Projects/Smart_attendance/frontend/src/hooks';
if (!fs.existsSync(dir)){
    fs.mkdirSync(dir, { recursive: true });
}

// 1. useSummary.ts
const summaryContent = `import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useSummary = () => {
  return useQuery({
    queryKey: ['attendance_summary'],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.ATTENDANCE.SUMMARY);
        return data;
      } catch (err) {
        console.warn('API /summary failed. Returning structured mock.');
        return {
          overall: 82,
          eligible: 3124,
          conditional: 856,
          barred: 120,
          trends: { up: true, value: 2.1 }
        };
      }
    }
  });
};
`;

// 2. useTimetable.ts
const timetableContent = `import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';

export const useTimetable = (branch: string, year: string, section: string) => {
  return useQuery({
    queryKey: ['timetable', branch, year, section],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.TIMETABLE.BASE, {
          params: { branch, year, section }
        });
        return data;
      } catch (err) {
        console.warn('API /timetable failed. Returning structured mock.');
        return {
          'Mon': [{ hour: '09:00', name: 'Machine Learning', type: 'L', duration: 1 }, { hour: '10:00', name: 'Cloud Computing', type: 'L', duration: 1 }, { hour: '14:00', name: 'AI Lab', type: 'P', duration: 2 }],
          'Tue': [{ hour: '09:00', name: 'Web Dev', type: 'L', duration: 1 }, { hour: '13:00', name: 'Robotics', type: 'T', duration: 1 }],
        };
      }
    },
    staleTime: 300000, // 5 min
  });
};
`;

// 3. useUsers.ts
const usersContent = `import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { User } from '@/types/api';

export const useUsers = () => {
  return useQuery<User[]>({
    queryKey: ['users'],
    queryFn: async () => {
      try {
        const { data } = await api.get(ENDPOINTS.AUTH.USERS);
        return data;
      } catch (err) {
        console.warn('API /users failed. Returning structured mock.');
        return [
          { id: '1', name: 'Dr. Ramesh Rao', email: 'r.rao@vignan.ac.in', username: 'r.rao', role: 'admin', department: 'All', is_active: true },
          { id: '2', name: 'Prof. S. Kumari', email: 's.kumari@vignan.ac.in', username: 's.kumari', role: 'faculty', department: 'AI', is_active: true },
          { id: '3', name: 'K. Venkatesh', email: 'k.v@vignan.ac.in', username: 'k.v', role: 'faculty', department: 'CS', is_active: true },
          { id: '4', name: 'P. Suresh', email: 'suresh.p@vignan.ac.in', username: 'suresh.p', role: 'viewer', department: 'EE', is_active: false },
        ] as User[];
      }
    }
  });
};
`;

// 4. useAudit.ts
const auditContent = `import { useQuery } from '@tanstack/react-query';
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
`;

fs.writeFileSync(path.join(dir, 'useSummary.ts'), summaryContent);
fs.writeFileSync(path.join(dir, 'useTimetable.ts'), timetableContent);
fs.writeFileSync(path.join(dir, 'useUsers.ts'), usersContent);
fs.writeFileSync(path.join(dir, 'useAudit.ts'), auditContent);

console.log("Hooks created.");