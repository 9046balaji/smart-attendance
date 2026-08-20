import { useQuery } from '@tanstack/react-query';
import { api } from '@/api/client';

export interface ScheduleItem {
  id: string;
  subject_code: string;
  subject_name: string;
  time_start: string;
  time_end: string;
  room: string;
  faculty: string;
  status: 'completed' | 'in_progress' | 'upcoming';
  is_current?: boolean;
}

const MOCK_TODAY_SCHEDULE: ScheduleItem[] = [
  {
    id: 'sch-1',
    subject_code: 'CS401',
    subject_name: 'Deep Learning & Neural Networks',
    time_start: '09:00 AM',
    time_end: '10:00 AM',
    room: 'Lab 4 (N-Block)',
    faculty: 'Dr. K. Srinivas',
    status: 'completed',
  },
  {
    id: 'sch-2',
    subject_code: 'CS402',
    subject_name: 'Computer Vision & SCRFD Detection',
    time_start: '10:15 AM',
    time_end: '11:15 AM',
    room: 'LH-204 (AI Wing)',
    faculty: 'Prof. M. Venu',
    status: 'in_progress',
    is_current: true,
  },
  {
    id: 'sch-3',
    subject_code: 'CS403',
    subject_name: 'Vector Databases & FAISS Indexing',
    time_start: '11:30 AM',
    time_end: '12:30 PM',
    room: 'Lab 2 (S-Block)',
    faculty: 'Dr. P. Radhika',
    status: 'upcoming',
  },
  {
    id: 'sch-4',
    subject_code: 'CS404',
    subject_name: 'Distributed Cloud Microservices',
    time_start: '02:00 PM',
    time_end: '03:30 PM',
    room: 'Seminar Hall B',
    faculty: 'Dr. S. Ramesh',
    status: 'upcoming',
  },
];

export function useTodaySchedule() {
  return useQuery<ScheduleItem[]>({
    queryKey: ['student', 'schedule', 'today'],
    queryFn: async () => {
      try {
        const response = await api.get('/api/v1/student/schedule/today');
        return response.data;
      } catch {
        return MOCK_TODAY_SCHEDULE;
      }
    },
    staleTime: 30000,
    refetchOnWindowFocus: false,
  });
}
