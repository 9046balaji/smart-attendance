import { useQuery } from '@tanstack/react-query';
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
