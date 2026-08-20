import { z } from 'zod';
import type { Session } from '@/types/api';

const SessionSchema = z.object({
  id: z.string().catch(() => String(Math.random())),
  room_id: z.string().catch('ROOM-001'),
  room_name: z.string().optional(),
  subject: z.string().catch('GENERAL'),
  subject_code: z.string().or(z.object({ subject: z.string() }).transform(v => v.subject)).catch('GENERAL'),
  subject_name: z.string().or(z.object({ subject: z.string() }).transform(v => v.subject)).optional(),
  section: z.string().catch('NA').transform(v => v || 'NA'),
  department: z.string().catch('NA').transform(v => v || 'NA'),
  year: z.number().catch(0).transform(v => v || 0),
  faculty_id: z.string().optional(),
  faculty_name: z.string().optional(),
  session_type: z.string().transform(v => v.toUpperCase()).pipe(z.enum(['L', 'T', 'P'])).catch('L'),
  start_time: z.string().or(z.object({ started_at: z.string() }).transform(v => v.started_at)).catch(''),
  end_time: z.string().or(z.object({ ended_at: z.string() }).transform(v => v.ended_at)).optional().nullable().transform(v => v || null),
  status: z.enum(['active', 'ended', 'scheduled']).optional(),
  attendance_count: z.number().catch(0).optional(),
  total_students: z.number().catch(0).optional(),
  timetable_slot_id: z.string().optional(),
}).transform((data) => {
  const status = data.status || (data.end_time ? 'ended' : 'active');
  return {
    ...data,
    status: status as 'active' | 'ended' | 'scheduled',
  };
});

export function adaptSession(raw: unknown): Session {
  return SessionSchema.parse(raw);
}

export function adaptSessions(raw: unknown): Session[] {
  return z.array(SessionSchema).catch([]).parse(raw);
}
