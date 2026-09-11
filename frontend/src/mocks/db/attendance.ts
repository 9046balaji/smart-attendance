import { Rand, times } from '../rng';
import { DEMO_TODAY, daysAgo, iso, isoDate, recentWorkingDays, WEEKDAYS } from '../clock';
import { sections, courses, showcaseSections, type Section } from './foundation';
import { faculty, studentsBySection, type Student } from './people';

/* ── Types ─────────────────────────────────────────────────────────────── */

export type AttendanceStatus = 'present' | 'absent' | 'late' | 'od' | 'medical';
export type CaptureSource = 'face' | 'ble' | 'manual' | 'rfid';

export interface TimetableSlot {
  id: string;
  section_id: string;
  section_name: string;
  weekday: string;
  period: number;
  starts_at: string;
  ends_at: string;
  course_code: string;
  course_title: string;
  faculty_id: string;
  faculty_name: string;
  room: string;
  kind: 'lecture' | 'tutorial' | 'practical';
}

export interface SessionRecord {
  id: string;
  slot_id: string;
  section_id: string;
  section_name: string;
  course_code: string;
  course_title: string;
  faculty_name: string;
  room: string;
  date: string;
  period: number;
  starts_at: string;
  ends_at: string;
  status: 'scheduled' | 'live' | 'completed' | 'cancelled';
  present_count: number;
  absent_count: number;
  strength: number;
  capture_source: CaptureSource;
  device_id: string | null;
}

export interface AttendanceRecord {
  id: string;
  session_id: string;
  student_id: string;
  roll_no: string;
  student_name: string;
  section_id: string;
  course_code: string;
  date: string;
  period: number;
  status: AttendanceStatus;
  source: CaptureSource;
  confidence: number | null;
  device_id: string | null;
  marked_at: string;
}

export interface DailyRollup {
  section_id: string;
  section_name: string;
  department_code: string;
  date: string;
  strength: number;
  present: number;
  absent: number;
  od: number;
  attendance_pct: number;
}

/* ── Periods ───────────────────────────────────────────────────────────── */

const PERIODS = [
  { period: 1, starts_at: '09:00', ends_at: '09:50' },
  { period: 2, starts_at: '09:50', ends_at: '10:40' },
  { period: 3, starts_at: '11:00', ends_at: '11:50' },
  { period: 4, starts_at: '11:50', ends_at: '12:40' },
  { period: 5, starts_at: '13:30', ends_at: '14:20' },
  { period: 6, starts_at: '14:20', ends_at: '15:10' },
] as const;

/* ── Timetable — 48 sections x 6 days x 6 periods = 1,728 slots ────────── */

export const timetable: TimetableSlot[] = sections.flatMap((section) => {
  const rand = new Rand(`timetable:${section.id}`);
  const pool = courses.filter(
    (c) => c.department_code === section.department_code && c.year === section.year
  );
  const deptFaculty = faculty.filter((f) => f.department_code === section.department_code);
  const fallback = courses.filter((c) => c.department_code === section.department_code);
  const usable = pool.length > 0 ? pool : fallback;

  return WEEKDAYS.flatMap((weekday) =>
    PERIODS.map(({ period, starts_at, ends_at }) => {
      const course = rand.pick(usable);
      const teacher = rand.pick(deptFaculty);
      const kind: TimetableSlot['kind'] =
        course.type === 'lab' ? 'practical' : period === 6 && rand.bool(0.3) ? 'tutorial' : 'lecture';

      return {
        id: `SLOT-${section.id}-${weekday.slice(0, 3)}-${period}`,
        section_id: section.id,
        section_name: section.name,
        weekday,
        period,
        starts_at,
        ends_at,
        course_code: course.code,
        course_title: course.title,
        faculty_id: teacher.id,
        faculty_name: teacher.name,
        room: kind === 'practical' ? `LAB-${rand.int(1, 12)}` : section.room,
        kind,
      };
    })
  );
});

export const timetableBySection = new Map<string, TimetableSlot[]>();
for (const slot of timetable) {
  const bucket = timetableBySection.get(slot.section_id) ?? [];
  bucket.push(slot);
  timetableBySection.set(slot.section_id, bucket);
}

/* ── Sessions over the last 90 working days ────────────────────────────── */

const WINDOW_DAYS = 90;
const windowDays = recentWorkingDays(WINDOW_DAYS);

function slotsForDate(section: Section, date: Date): TimetableSlot[] {
  const weekday = WEEKDAYS[(date.getUTCDay() + 6) % 7];
  return (timetableBySection.get(section.id) ?? []).filter((s) => s.weekday === weekday);
}

export const sessions: SessionRecord[] = (() => {
  const out: SessionRecord[] = [];
  const todayKey = isoDate(DEMO_TODAY);

  for (const section of sections) {
    const roster = studentsBySection.get(section.id) ?? [];
    for (const date of windowDays) {
      const key = isoDate(date);
      const rand = new Rand(`session:${section.id}:${key}`);
      for (const slot of slotsForDate(section, date)) {
        // A handful of sessions are cancelled; one period today is live so the
        // Sessions screen always has something in flight to show.
        const isToday = key === todayKey;
        const status: SessionRecord['status'] = rand.bool(0.04)
          ? 'cancelled'
          : isToday && slot.period === 3
            ? 'live'
            : isToday && slot.period > 3
              ? 'scheduled'
              : 'completed';

        const strength = roster.length || section.strength;
        const presentRatio =
          status === 'cancelled' || status === 'scheduled'
            ? 0
            : rand.gaussian(0.83, 0.09, 0.42, 1);
        const present = Math.round(strength * presentRatio);

        out.push({
          id: `SESS-${section.id}-${key}-${slot.period}`,
          slot_id: slot.id,
          section_id: section.id,
          section_name: section.name,
          course_code: slot.course_code,
          course_title: slot.course_title,
          faculty_name: slot.faculty_name,
          room: slot.room,
          date: key,
          period: slot.period,
          starts_at: slot.starts_at,
          ends_at: slot.ends_at,
          status,
          present_count: present,
          absent_count: Math.max(0, strength - present),
          strength,
          capture_source: rand.weighted({ face: 78, ble: 12, manual: 8, rfid: 2 }) as CaptureSource,
          device_id: rand.bool(0.9) ? `EDGE-${rand.int(1, 64).toString().padStart(3, '0')}` : null,
        });
      }
    }
  }
  return out;
})();

export const sessionsById = new Map(sessions.map((s) => [s.id, s]));

/* ── Detailed records — showcase sections only ──────────────────────────────
   Materialising all 48 sections would be ~1.3M rows in browser memory for no
   benefit: every chart reads aggregates. The six showcase sections carry full
   per-student rows so drill-down works completely where it is demoed, and the
   rest are served from `dailyRollups` below.
   ────────────────────────────────────────────────────────────────────────── */

const detailedCache = new Map<string, AttendanceRecord[]>();

function buildRecordsForSession(session: SessionRecord): AttendanceRecord[] {
  const roster = studentsBySection.get(session.section_id) ?? [];
  const rand = new Rand(`records:${session.id}`);

  return roster.map<AttendanceRecord>((student: Student) => {
    // A student's own attendance_pct drives their per-session probability, so
    // the roster, the charts and the compliance list all agree.
    const presentChance = student.attendance_pct / 100;
    const roll = rand.float();
    let status: AttendanceStatus;
    if (roll < presentChance - 0.06) status = 'present';
    else if (roll < presentChance) status = 'late';
    else if (roll < presentChance + 0.03) status = 'od';
    else if (roll < presentChance + 0.05) status = 'medical';
    else status = 'absent';

    const source: CaptureSource =
      status === 'absent' ? 'face' : rand.weighted({ face: 80, ble: 11, manual: 7, rfid: 2 }) as CaptureSource;

    return {
      id: `ATT-${session.id}-${student.roll_no}`,
      session_id: session.id,
      student_id: student.id,
      roll_no: student.roll_no,
      student_name: student.name,
      section_id: session.section_id,
      course_code: session.course_code,
      date: session.date,
      period: session.period,
      status,
      source,
      confidence: source === 'face' && status !== 'absent' ? rand.num(0.62, 0.99, 3) : null,
      device_id: session.device_id,
      marked_at: iso(new Date(`${session.date}T${session.starts_at}:00.000Z`)),
    };
  });
}

/** Lazily materialised and cached — a demo rarely opens more than a few. */
export function attendanceForSession(sessionId: string): AttendanceRecord[] {
  const cached = detailedCache.get(sessionId);
  if (cached) return cached;

  const session = sessionsById.get(sessionId);
  if (!session) return [];

  const records = buildRecordsForSession(session);
  detailedCache.set(sessionId, records);
  return records;
}

export const showcaseSectionIds = new Set(showcaseSections.map((s) => s.id));

/** Detailed rows for one showcase section over the window. */
export function attendanceForSection(sectionId: string, limit = 500): AttendanceRecord[] {
  const sectionSessions = sessions
    .filter((s) => s.section_id === sectionId && s.status === 'completed')
    .slice(-40);

  const out: AttendanceRecord[] = [];
  for (const session of sectionSessions) {
    out.push(...attendanceForSession(session.id));
    if (out.length >= limit) break;
  }
  return out.slice(0, limit);
}

/* ── Daily rollups — every section, every day in the window ─────────────── */

export const dailyRollups: DailyRollup[] = (() => {
  const byKey = new Map<string, DailyRollup>();

  for (const session of sessions) {
    if (session.status !== 'completed') continue;
    const key = `${session.section_id}|${session.date}`;
    const existing = byKey.get(key);
    const section = sections.find((s) => s.id === session.section_id);

    if (existing) {
      existing.present += session.present_count;
      existing.absent += session.absent_count;
    } else {
      byKey.set(key, {
        section_id: session.section_id,
        section_name: session.section_name,
        department_code: section?.department_code ?? '',
        date: session.date,
        strength: session.strength,
        present: session.present_count,
        absent: session.absent_count,
        od: 0,
        attendance_pct: 0,
      });
    }
  }

  return [...byKey.values()].map((row) => {
    const total = row.present + row.absent;
    return {
      ...row,
      attendance_pct: total === 0 ? 0 : Math.round((row.present / total) * 1000) / 10,
    };
  });
})();

/* ── Trend series for the dashboards ───────────────────────────────────── */

export const attendanceTrend = windowDays.map((date) => {
  const key = isoDate(date);
  const rows = dailyRollups.filter((r) => r.date === key);
  const present = rows.reduce((sum, r) => sum + r.present, 0);
  const absent = rows.reduce((sum, r) => sum + r.absent, 0);
  const total = present + absent;
  return {
    date: key,
    present,
    absent,
    attendance_pct: total === 0 ? 0 : Math.round((present / total) * 1000) / 10,
  };
});

/** Six-period x six-day grid used by the weekly heatmap. */
export const weeklyHeatmap = WEEKDAYS.map((weekday) => ({
  weekday,
  periods: PERIODS.map(({ period }) => {
    const rand = new Rand(`heatmap:${weekday}:${period}`);
    return { period, attendance_pct: rand.num(64, 96, 1) };
  }),
}));

export const recognitionEvents = times(8000, (index) => {
  const rand = new Rand(`recog:${index}`);
  const session = sessions[index % sessions.length];
  const confidence = rand.num(0.42, 0.99, 3);
  return {
    id: `REC-${String(index + 1).padStart(6, '0')}`,
    session_id: session.id,
    section_id: session.section_id,
    device_id: session.device_id ?? 'EDGE-001',
    confidence,
    matched: confidence >= 0.68,
    bbox: [rand.int(20, 600), rand.int(20, 400), rand.int(60, 140), rand.int(60, 140)] as const,
    captured_at: iso(daysAgo(rand.int(0, 90))),
  };
});

export const reviewQueue = recognitionEvents
  .filter((e) => !e.matched)
  .slice(0, 340)
  .map((event, index) => ({
    ...event,
    queue_id: `RQ-${String(index + 1).padStart(4, '0')}`,
    status: index < 210 ? 'pending' : index < 300 ? 'adjudicated' : 'discarded',
    candidate_roll_no: null as string | null,
  }));

export const attendanceStats = {
  sessions_total: sessions.length,
  sessions_completed: sessions.filter((s) => s.status === 'completed').length,
  sessions_live: sessions.filter((s) => s.status === 'live').length,
  sessions_cancelled: sessions.filter((s) => s.status === 'cancelled').length,
  timetable_slots: timetable.length,
  rollups: dailyRollups.length,
  recognition_events: recognitionEvents.length,
  review_pending: reviewQueue.filter((r) => r.status === 'pending').length,
};
