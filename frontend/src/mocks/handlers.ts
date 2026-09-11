import {
  http,
  HttpResponse,
  delay,
  type HttpHandler,
  type JsonBodyType,
  type StrictResponse,
} from 'msw';
import { ENDPOINTS } from '@/api/endpoints';
import { getDemoState, getLatency } from './state';
import { DEMO_TODAY, iso, isoDate } from './clock';

import {
  campuses, departments, regulations, courses, sections, holidays,
  terms, currentTerm, examWindows, demoMeta,
} from './db/foundation';
import {
  students, faculty, staffUsers, cohortStats, studentsBySection, studentByRoll,
} from './db/people';
import {
  timetable, sessions, attendanceForSession, attendanceForSection,
  dailyRollups, attendanceTrend, weeklyHeatmap, reviewQueue, attendanceStats,
} from './db/attendance';
import {
  odRequests, condonationRequests, grievances, markAppeals, notifications,
  smsCredits, examRooms, hallTickets, certificateRequests, devices, agents,
  agentRuns, archivalJobs, auditLog, placementDrives, outingPasses,
  libraryAccess, moocEnrollments, facultyWorkload, sabbaticals,
  curriculumVersions, complianceFlags, reviewCycles,
} from './db/operations';

/* ── Response envelope ─────────────────────────────────────────────────────
   Every handler routes through `respond` so the demo state switch applies
   uniformly. A handler that returns data directly would silently ignore the
   dev panel and defeat the point.
   ────────────────────────────────────────────────────────────────────────── */

async function respond<T extends JsonBodyType>(
  data: T,
  emptyValue?: T
): Promise<StrictResponse<JsonBodyType>> {
  const state = getDemoState();

  if (state === 'loading') {
    // Long enough to inspect a skeleton without hanging the tab forever.
    await delay(60_000);
    return HttpResponse.json(data);
  }

  await delay(getLatency());

  switch (state) {
    case 'error':
      return HttpResponse.json(
        { detail: 'Upstream service unavailable (demo: forced error state).' },
        { status: 503 }
      );
    case 'denied':
      return HttpResponse.json(
        { detail: 'You do not have permission to view this resource.' },
        { status: 403 }
      );
    case 'empty':
      return HttpResponse.json(
        emptyValue ?? (Array.isArray(data) ? [] : {})
      ) as StrictResponse<JsonBodyType>;
    default:
      return HttpResponse.json(data) as StrictResponse<JsonBodyType>;
  }
}

/** Reads `?limit=` / `?page=` and slices, so big lists stay responsive. */
function paginate<T>(rows: T[], url: URL): T[] {
  const limit = Number(url.searchParams.get('limit') ?? url.searchParams.get('page_size') ?? 200);
  const page = Number(url.searchParams.get('page') ?? 1);
  const size = Number.isFinite(limit) && limit > 0 ? Math.min(limit, 2000) : 200;
  const start = (Math.max(1, page) - 1) * size;
  return rows.slice(start, start + size);
}

function matchesFilters(row: object, url: URL): boolean {
  const record = row as Record<string, unknown>;
  const checks: Array<[param: string, field: string]> = [
    ['department', 'department_code'],
    ['dept', 'department_code'],
    ['section_id', 'section_id'],
    ['section', 'section_name'],
    ['status', 'status'],
    ['year', 'year'],
  ];

  for (const [param, field] of checks) {
    const wanted = url.searchParams.get(param);
    if (!wanted) continue;
    const actual = record[field];
    if (actual === undefined || actual === null) continue;
    if (String(actual).toLowerCase() !== wanted.toLowerCase()) return false;
  }

  const q = url.searchParams.get('q') ?? url.searchParams.get('search');
  if (q) {
    const needle = q.toLowerCase();
    const haystack = Object.values(record).filter((v) => typeof v === 'string').join(' ').toLowerCase();
    if (!haystack.includes(needle)) return false;
  }

  return true;
}

const ok = () => HttpResponse.json({ ok: true, demo: true });

/* ── Demo credentials ──────────────────────────────────────────────────────
   Mirrors the real seeded accounts so the same logins work whether demo mode
   is on or off. Note HOD is not a role in ROLE_PAGES — the app has five
   (superadmin / admin / faculty / viewer / student) — so HOD accounts get
   `admin`, which is the closest match to what they can actually reach.
   ────────────────────────────────────────────────────────────────────────── */

const STAFF_PASSWORD = 'Staff@2025';

interface DemoAccount {
  password: string;
  role: 'superadmin' | 'admin' | 'faculty' | 'viewer';
  displayName: string;
  department: string;
}

const STAFF_ACCOUNTS: Record<string, DemoAccount> = {
  admin: { password: 'admin123', role: 'superadmin', displayName: 'System Administrator', department: 'Administration' },
  'hod.cse': { password: STAFF_PASSWORD, role: 'admin', displayName: 'HOD — Computer Science', department: 'CSE' },
  'hod.ece': { password: STAFF_PASSWORD, role: 'admin', displayName: 'HOD — Electronics', department: 'ECE' },
  'hod.it': { password: STAFF_PASSWORD, role: 'admin', displayName: 'HOD — Information Technology', department: 'IT' },
  'fac.cse1': { password: STAFF_PASSWORD, role: 'faculty', displayName: 'Faculty — CSE', department: 'CSE' },
  'fac.ece1': { password: STAFF_PASSWORD, role: 'faculty', displayName: 'Faculty — ECE', department: 'ECE' },
  'fac.it1': { password: STAFF_PASSWORD, role: 'faculty', displayName: 'Faculty — IT', department: 'IT' },
  'viewer.cse': { password: STAFF_PASSWORD, role: 'viewer', displayName: 'Reviewer — CSE', department: 'CSE' },
};

function resolveStaffAccount(username: string): DemoAccount | null {
  const exact = STAFF_ACCOUNTS[username];
  if (exact) return exact;

  // Unlisted hod.*/fac.*/viewer.* accounts still resolve, so the demo does not
  // dead-end on a department that was not enumerated above.
  const [prefix, suffix = ''] = username.split('.');
  const department = suffix.replace(/\d+$/, '').toUpperCase() || 'CSE';
  if (prefix === 'hod') return { password: STAFF_PASSWORD, role: 'admin', displayName: `HOD — ${department}`, department };
  if (prefix === 'fac') return { password: STAFF_PASSWORD, role: 'faculty', displayName: `Faculty — ${department}`, department };
  if (prefix === 'viewer') return { password: STAFF_PASSWORD, role: 'viewer', displayName: `Reviewer — ${department}`, department };

  return null;
}

/**
 * Students authenticate with roll number + date of birth, and the real system
 * accepts three formats. Normalising here means the demo behaves the same.
 */
function normaliseDob(input: string): string | null {
  const value = input.trim();
  let match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);            // YYYY-MM-DD
  if (match) return `${match[1]}-${match[2]}-${match[3]}`;

  match = /^(\d{2})[-/](\d{2})[-/](\d{4})$/.exec(value);          // DD-MM-YYYY | DD/MM/YYYY
  if (match) return `${match[3]}-${match[2]}-${match[1]}`;

  return null;
}

/* ── Handlers ──────────────────────────────────────────────────────────── */

export const handlers: HttpHandler[] = [
  /* ── Auth ─────────────────────────────────────────────────────────────
     Demo auth accepts anything and issues an unsigned token whose payload
     carries the role, which is all the frontend decodes. */
  http.post(`*${ENDPOINTS.AUTH.LOGIN}`, async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as {
      username?: string;
      password?: string;
    };
    const username = (body.username ?? '').trim().toLowerCase();
    const password = body.password ?? '';

    const account = resolveStaffAccount(username);
    if (!account || password !== account.password) {
      return HttpResponse.json(
        { detail: 'Incorrect username or password.' },
        { status: 401 }
      );
    }

    const payload = btoa(
      JSON.stringify({ sub: username, role: account.role, exp: Date.now() / 1000 + 86_400 })
    );
    return HttpResponse.json({
      access_token: `demo.${payload}.signature`,
      refresh_token: `demo-refresh-${account.role}`,
      token_type: 'bearer',
      user: {
        id: `USR-${username}`,
        username,
        displayName: account.displayName,
        role: account.role,
        is_active: true,
        permissions: account.role === 'superadmin' ? ['*'] : ['attendance:write', 'reports:read'],
        department: account.department,
      },
    });
  }),

  http.post(`*${ENDPOINTS.AUTH.REFRESH}`, () =>
    HttpResponse.json({ access_token: `demo.${btoa(JSON.stringify({ role: 'admin', exp: Date.now() / 1000 + 86_400 }))}.signature` })
  ),
  http.post(`*${ENDPOINTS.AUTH.LOGOUT}`, ok),
  http.get(`*${ENDPOINTS.AUTH.ME}`, () =>
    HttpResponse.json({ id: 'USR-demo', username: 'demo.admin', displayName: 'Demo Admin', role: 'admin', is_active: true, permissions: ['*'], department: 'CSE' })
  ),
  http.get(`*${ENDPOINTS.AUTH.USERS}`, () => respond(staffUsers)),

  /* ── Health ───────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.HEALTH}`, () =>
    HttpResponse.json({ status: 'ok', mode: 'demo', ...demoMeta })
  ),

  /* ── Dashboard ────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.DASHBOARD.STATS}`, () =>
    respond({
      total_students: cohortStats.total,
      active_students: cohortStats.active,
      at_risk: cohortStats.at_risk,
      detained: cohortStats.detained,
      face_enrolled: cohortStats.face_enrolled,
      average_attendance: cohortStats.average_attendance,
      sessions_today: sessions.filter((s) => s.date === isoDate(DEMO_TODAY)).length,
      sessions_live: attendanceStats.sessions_live,
      devices_online: devices.filter((d) => d.status === 'online').length,
      devices_total: devices.length,
      review_pending: attendanceStats.review_pending,
      generated_at: iso(DEMO_TODAY),
    })
  ),
  http.get(`*${ENDPOINTS.DASHBOARD.ATTENDANCE_RATES}`, () => respond(attendanceTrend)),
  http.get(`*${ENDPOINTS.DASHBOARD.EVENTS}`, ({ request }) =>
    respond(paginate(auditLog, new URL(request.url)))
  ),

  /* ── Attendance ───────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.ATTENDANCE.EVENTS}`, ({ request }) => {
    const url = new URL(request.url);
    const sectionId = url.searchParams.get('section_id') ?? sections[0].id;
    return respond(paginate(attendanceForSection(sectionId, 1000), url));
  }),
  http.get(`*${ENDPOINTS.ATTENDANCE.SUMMARY}`, () => respond(dailyRollups.slice(-400))),
  http.get(`*${ENDPOINTS.ATTENDANCE.REPORT}`, ({ request }) =>
    respond(paginate(dailyRollups.filter((r) => matchesFilters(r, new URL(request.url))), new URL(request.url)))
  ),
  http.get(`*${ENDPOINTS.ATTENDANCE.ALERTS}`, () => respond(complianceFlags.slice(0, 120))),
  http.get(`*${ENDPOINTS.ATTENDANCE.RATES}`, () => respond(attendanceTrend)),
  http.post(`*${ENDPOINTS.ATTENDANCE.OVERRIDE}`, ok),
  http.post(`*${ENDPOINTS.ATTENDANCE.MARK_BULK}`, ok),

  /* ── Sessions ─────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.SESSIONS.LIST}`, ({ request }) => {
    const url = new URL(request.url);
    const date = url.searchParams.get('date') ?? isoDate(DEMO_TODAY);
    const rows = sessions.filter((s) => s.date === date && matchesFilters(s, url));
    return respond(paginate(rows.length > 0 ? rows : sessions.slice(-120), url));
  }),
  http.get('*/api/v1/sessions/:id/attendance', ({ params }) =>
    respond(attendanceForSession(String(params.id)))
  ),
  http.post('*/api/v1/sessions/:id/end', ok),
  http.post(`*${ENDPOINTS.SESSIONS.CREATE}`, ok),
  http.get('*/api/v1/sections/:sectionId/sessions/active', ({ params }) => {
    const live = sessions.find((s) => s.section_id === String(params.sectionId) && s.status === 'live');
    return respond(live ?? sessions.find((s) => s.section_id === String(params.sectionId)) ?? null);
  }),

  /* ── Students ─────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.STUDENTS.STATS}`, () => respond(cohortStats)),
  http.get(`*${ENDPOINTS.STUDENTS.LIST}`, ({ request }) => {
    const url = new URL(request.url);
    return respond(paginate(students.filter((s) => matchesFilters(s, url)), url));
  }),
  http.get('*/api/v1/sections/:sectionId/students', ({ params }) =>
    respond(studentsBySection.get(String(params.sectionId)) ?? [])
  ),
  http.post('*/api/v1/students/:id/enroll-face', ok),
  http.post(`*${ENDPOINTS.STUDENTS.IMPORT}`, ok),

  /* ── Section attendance / scanner ─────────────────────────────────── */
  http.get('*/api/v1/sections/:sectionId/attendance/today', ({ params }) => {
    const sectionId = String(params.sectionId);
    const today = sessions.filter((s) => s.section_id === sectionId && s.date === isoDate(DEMO_TODAY));
    return respond({
      section_id: sectionId,
      date: isoDate(DEMO_TODAY),
      sessions: today,
      roster: studentsBySection.get(sectionId) ?? [],
    });
  }),
  http.post('*/api/v1/sections/:sectionId/attendance/recognize', async ({ params }) => {
    const roster = studentsBySection.get(String(params.sectionId)) ?? [];
    await delay(900);
    return HttpResponse.json({
      recognised: roster.slice(0, Math.round(roster.length * 0.86)).map((s, i) => ({
        student_id: s.id, roll_no: s.roll_no, name: s.name,
        confidence: 0.72 + ((i * 7) % 27) / 100,
        bbox: [40 + (i % 8) * 82, 60 + Math.floor(i / 8) * 96, 74, 84],
      })),
      unmatched_faces: 3,
      elapsed_ms: 870,
    });
  }),
  http.post('*/api/v1/sections/:sectionId/attendance/mark', ok),
  http.post('*/api/v1/sections/:sectionId/attendance/verify', ok),
  http.post('*/api/v1/sections/:sectionId/sync-index', ok),

  /* ── Timetable ────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.TIMETABLE.TODAY}`, () => {
    const weekdayIndex = (DEMO_TODAY.getUTCDay() + 6) % 7;
    const names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    return respond(timetable.filter((s) => s.weekday === names[Math.min(weekdayIndex, 5)]).slice(0, 200));
  }),
  http.get(`*${ENDPOINTS.TIMETABLE.BASE}`, ({ request }) => {
    const url = new URL(request.url);
    const sectionId = url.searchParams.get('section_id');
    return respond(sectionId ? timetable.filter((s) => s.section_id === sectionId) : timetable.slice(0, 600));
  }),
  http.post(`*${ENDPOINTS.TIMETABLE.UPLOAD}`, ok),
  http.post(`*${ENDPOINTS.TIMETABLE.IMPORT}`, ok),
  http.post(`*${ENDPOINTS.TIMETABLE.SYNC}`, ok),
  http.post(`*${ENDPOINTS.TIMETABLE_AUTHOR.PUBLISH}`, ok),
  http.post(`*${ENDPOINTS.TIMETABLE_AUTHOR.SLOTS_BULK}`, ok),

  /* ── Analytics ────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.ANALYTICS.WEEKLY_TREND}`, () => respond(attendanceTrend.slice(-42))),
  http.get(`*${ENDPOINTS.ANALYTICS.DAY_OF_WEEK}`, () => respond(weeklyHeatmap)),
  http.get(`*${ENDPOINTS.ANALYTICS.PERIOD_ANALYSIS}`, () => respond(weeklyHeatmap)),
  http.get(`*${ENDPOINTS.ANALYTICS.FACULTY_LOAD}`, () => respond(facultyWorkload)),
  http.get(`*${ENDPOINTS.ANALYTICS_EXT.SEMESTER_TREND}`, () => respond(attendanceTrend)),

  /* ── Compliance ───────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.COMPLIANCE.REVIEW_CYCLES}`, () => respond(reviewCycles)),
  http.get(`*${ENDPOINTS.COMPLIANCE.DEFAULTER_LIST}`, () => respond(complianceFlags)),
  http.get(`*${ENDPOINTS.COMPLIANCE.ELIGIBILITY}`, () => respond(complianceFlags.slice(0, 200))),
  http.post(`*${ENDPOINTS.COMPLIANCE.RUN_REVIEW}`, ok),
  http.get(`*${ENDPOINTS.COMPLIANCE_EXT.MARK_APPEALS}`, () => respond(markAppeals)),
  http.post('*/api/v1/mark-appeals/:id/resolve', ok),
  http.get(`*${ENDPOINTS.COMPLIANCE_EXT.R_GRADE_LEDGER}`, () => respond(complianceFlags.slice(0, 80))),
  http.get(`*${ENDPOINTS.COMPLIANCE_EXT.FEE_STATUS}`, () => respond(students.slice(0, 300).map((s) => ({ roll_no: s.roll_no, student_name: s.name, paid: s.cgpa > 6, due_amount: s.cgpa > 6 ? 0 : 24_500 })))),

  /* ── Leave & OD ───────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.LEAVE_OD.OD_LIST}`, ({ request }) =>
    respond(odRequests.filter((r) => matchesFilters(r, new URL(request.url))))
  ),
  http.post(`*${ENDPOINTS.LEAVE_OD.OD_CREATE}`, ok),
  http.post('*/api/v1/od-requests/:id/approve', ok),
  http.get(`*${ENDPOINTS.LEAVE_OD.CONDONATION_LIST}`, () => respond(condonationRequests)),
  http.post(`*${ENDPOINTS.LEAVE_OD.CONDONATION_CREATE}`, ok),
  http.post('*/api/v1/condonation-requests/:id/decide', ok),
  http.post('*/api/v1/condonation-requests/:id/vc-decide', ok),
  http.get(`*${ENDPOINTS.LEAVE_OD.HOLIDAYS}`, () => respond(holidays)),

  /* ── Grievances ───────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.GRIEVANCES.LIST}`, () => respond(grievances)),
  http.get('*/api/v1/grievances/:id', ({ params }) =>
    respond(grievances.find((g) => g.id === String(params.id)) ?? null)
  ),
  http.patch('*/api/v1/grievances/:id/resolve', ok),
  http.post('*/api/v1/grievances/:id/resolve', ok),
  http.post('*/api/v1/grievances/:id/assign', ok),

  /* ── Notifications ────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.NOTIFICATIONS.LIST}`, ({ request }) =>
    respond(paginate(notifications, new URL(request.url)))
  ),
  http.post(`*${ENDPOINTS.NOTIFICATIONS.SEND}`, ok),
  http.get(`*${ENDPOINTS.NOTIFICATIONS.SMS_CREDITS}`, () => respond(smsCredits)),
  http.get('*/api/v1/students/:studentId/guardians', ({ params }) => {
    const student = studentByRoll.get(String(params.studentId)) ?? students[0];
    return respond([
      { id: `G-${student.roll_no}`, name: student.guardian_name, relationship: 'Father', phone: student.guardian_phone, email: student.guardian_email, is_primary: true },
    ]);
  }),
  http.post('*/api/v1/students/:studentId/guardians', ok),

  /* ── Devices, agents, system ──────────────────────────────────────── */
  http.get(`*${ENDPOINTS.DEVICES}`, () => respond(devices)),
  http.get(`*${ENDPOINTS.AUDIT}`, ({ request }) =>
    respond(paginate(auditLog.filter((r) => matchesFilters(r, new URL(request.url))), new URL(request.url)))
  ),
  http.get('*/api/v1/agents', () => respond(agents)),
  http.get('*/api/v1/agents/runs', ({ request }) => respond(paginate(agentRuns, new URL(request.url)))),
  http.get(`*${ENDPOINTS.FAISS.STATUS}`, () =>
    respond({ vectors: cohortStats.face_enrolled, dimension: 512, index_type: 'IVF-Flat', last_rebuilt_at: iso(DEMO_TODAY), healthy: true, sections_indexed: sections.length })
  ),
  http.get(`*${ENDPOINTS.FAISS.LOCK_STATUS}`, () => respond({ locked: false, holder: null })),
  http.post(`*${ENDPOINTS.FAISS.REBUILD}`, ok),
  http.post(`*${ENDPOINTS.FAISS.COMPACT}`, ok),
  http.post(`*${ENDPOINTS.FAISS.VALIDATE}`, ok),
  http.get(`*${ENDPOINTS.SYSTEM.ARCHIVE_HISTORY}`, () => respond(archivalJobs)),
  http.get(`*${ENDPOINTS.SYSTEM.BACKUP_HISTORY}`, () => respond(archivalJobs.slice(0, 20))),
  http.get(`*${ENDPOINTS.SYSTEM.TABLE_SIZES}`, () =>
    respond([
      { table: 'attendance_records', rows: 1_284_000, bytes: 2_140_000_000 },
      { table: 'recognition_events', rows: 486_000, bytes: 940_000_000 },
      { table: 'audit_log', rows: auditLog.length, bytes: 88_000_000 },
      { table: 'sessions', rows: sessions.length, bytes: 42_000_000 },
      { table: 'students', rows: students.length, bytes: 6_400_000 },
    ])
  ),
  http.post(`*${ENDPOINTS.SYSTEM.ARCHIVE}`, ok),
  http.post(`*${ENDPOINTS.SYSTEM.BACKUP}`, ok),

  /* ── Review queue ─────────────────────────────────────────────────── */
  http.get('*/api/v1/review-queue', () => respond(reviewQueue)),

  /* ── Campus systems ───────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.PLACEMENT.EVENTS}`, () => respond(placementDrives)),
  http.post(`*${ENDPOINTS.PLACEMENT.VERIFY_ROSTER}`, ok),
  http.get(`*${ENDPOINTS.HOSTEL.OUTING_LOGS}`, () => respond(outingPasses)),
  http.get(`*${ENDPOINTS.HOSTEL.ANOMALIES}`, () => respond(outingPasses.filter((p) => p.status === 'overdue'))),
  http.get(`*${ENDPOINTS.LIBRARY.LIST}`, () => respond(libraryAccess)),
  http.get('*/api/v1/library/access/:studentId', ({ params }) =>
    respond(libraryAccess.find((l) => l.roll_no === String(params.studentId)) ?? null)
  ),
  http.post(`*${ENDPOINTS.LIBRARY.BULK_UPDATE}`, ok),
  http.get(`*${ENDPOINTS.MOOC.LIST}`, ({ request }) => respond(paginate(moocEnrollments, new URL(request.url)))),
  http.post(`*${ENDPOINTS.MOOC.IMPORT}`, ok),
  http.get(`*${ENDPOINTS.CURRICULUM.VERSIONS}`, () => respond(curriculumVersions)),
  http.get('*/api/v1/curriculum/versions/:id', ({ params }) =>
    respond({ ...curriculumVersions.find((c) => c.id === String(params.id)), courses: courses.slice(0, 60) })
  ),
  http.get('*/api/v1/sabbatical/students/:id/sabbatical', () => respond(sabbaticals)),
  http.get('*/api/v1/sabbatical/students/:id/credits', () =>
    respond(sabbaticals.map((s) => ({ id: s.id, faculty_name: s.faculty_name, credits_banked: s.credits_banked })))
  ),

  /* ── Exams ────────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.EXAMS.SEATING}`, () => respond(hallTickets.slice(0, 400))),
  http.get(`*${ENDPOINTS.EXAMS.ROOMS}`, () => respond(examRooms)),
  http.get(`*${ENDPOINTS.EXAMS.INVIGILATORS}`, () =>
    respond(faculty.slice(0, 90).map((f) => ({ faculty_id: f.id, name: f.name, department_code: f.department_code, room_id: examRooms[0].id, duty_count: 3 })))
  ),

  /* ── Reports ──────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.REPORTS.NAAC}`, () =>
    respond({
      academic_year: currentTerm.academic_year,
      total_students: cohortStats.total,
      average_attendance: cohortStats.average_attendance,
      departments: departments.map((d) => ({
        code: d.code, name: d.name, students: d.student_count, faculty: d.faculty_count,
        average_attendance: 74 + (d.code.length % 18),
      })),
    })
  ),
  http.get(`*${ENDPOINTS.REPORTS.CUSTOM}`, () => respond(dailyRollups.slice(-200))),

  /* ── Filters ──────────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.FILTERS.DEPARTMENTS}`, () => respond(departments.map((d) => ({ code: d.code, name: d.name })))),
  http.get(`*${ENDPOINTS.FILTERS.YEARS}`, () => respond([1, 2, 3, 4])),
  http.get(`*${ENDPOINTS.FILTERS.SECTIONS}`, () => respond(sections.map((s) => ({ id: s.id, name: s.name, department_code: s.department_code, year: s.year })))),
  http.get(`*${ENDPOINTS.FILTERS.SUBJECTS}`, () => respond(courses.map((c) => ({ code: c.code, title: c.title })))),
  http.get(`*${ENDPOINTS.FILTERS.ROOMS}`, () => respond(examRooms.map((r) => `${r.block}-${r.room_no}`))),
  http.get(`*${ENDPOINTS.FILTERS.FACULTY}`, () => respond(faculty.map((f) => ({ id: f.id, name: f.name, department_code: f.department_code })))),

  /* ── Campus config ────────────────────────────────────────────────── */
  http.get(`*${ENDPOINTS.CAMPUS_CONFIG.LIST}`, () => respond(campuses)),
  http.post(`*${ENDPOINTS.CAMPUS_CONFIG.CREATE}`, ok),
  http.put('*/api/v1/config/campuses/:id', ok),
  http.delete('*/api/v1/config/campuses/:id', ok),

  /* ── Student portal ───────────────────────────────────────────────── */
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.LOGIN}`, async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as {
      roll_no?: string;
      username?: string;
      student_id?: string;
      dob?: string;
      password?: string;
    };

    const roll = (body.roll_no ?? body.username ?? body.student_id ?? '').trim().toUpperCase();
    const dob = normaliseDob(body.dob ?? body.password ?? '');

    if (!roll || !dob) {
      return HttpResponse.json(
        { detail: 'Enter your roll number and date of birth.' },
        { status: 401 }
      );
    }

    // Any seeded roll number is accepted; an unknown one falls back to the
    // first student so the portal is always reachable in a demo. The real
    // backend validates the DOB against the record.
    const student = studentByRoll.get(roll) ?? students[0];
    const payload = btoa(
      JSON.stringify({ sub: student.roll_no, role: 'student', exp: Date.now() / 1000 + 86_400 })
    );
    return HttpResponse.json({
      access_token: `demo.${payload}.signature`,
      refresh_token: 'demo-refresh-student',
      student: { id: student.id, roll_no: student.roll_no, name: student.name },
    });
  }),
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.REFRESH}`, () =>
    HttpResponse.json({ access_token: `demo.${btoa(JSON.stringify({ role: 'student', exp: Date.now() / 1000 + 86_400 }))}.signature` })
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.ME}`, () => respond(students[0])),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.ATTENDANCE}`, () => {
    const student = students[0];
    return respond({
      overall_pct: student.attendance_pct,
      subjects: courses.slice(0, 8).map((c, i) => ({
        course_code: c.code, course_title: c.title,
        attended: 38 - i, total: 46, pct: Math.round(((38 - i) / 46) * 1000) / 10,
        lecture_pct: 82 + i, tutorial_pct: 78 + i, practical_pct: 88 - i,
      })),
      daily: attendanceTrend.slice(-90),
    });
  }),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.ELIGIBILITY}`, () => {
    const student = students[0];
    return respond({ eligible: student.risk === 'ok', attendance_pct: student.attendance_pct, threshold: 75, shortfall: Math.max(0, 75 - student.attendance_pct), projected_shortfall_date: isoDate(DEMO_TODAY) });
  }),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.OD_REQUESTS}`, () => respond(odRequests.slice(0, 6))),
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.OD_CREATE}`, ok),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.MARKS}`, () =>
    respond(courses.slice(0, 8).map((c, i) => ({ course_code: c.code, course_title: c.title, mid1: 20 + (i % 8), mid2: 18 + (i % 10), assignment: 8 + (i % 3), total: 46 + i, max: 60 })))
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.RESULTS}`, () =>
    respond(Array.from({ length: 6 }, (_, i) => ({ semester: i + 1, sgpa: 7.2 + (i % 4) * 0.35, cgpa: 7.4 + i * 0.08, credits: 24, rank_percentile: 62 + i * 4 })))
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.BACKLOGS}`, () => respond([])),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.MENTOR}`, () =>
    respond({ mentor_name: faculty[0].name, email: faculty[0].email, phone: faculty[0].phone, meetings: Array.from({ length: 5 }, (_, i) => ({ id: `MTG-${i + 1}`, date: isoDate(new Date(DEMO_TODAY.getTime() - i * 21 * 86_400_000)), notes: 'Reviewed attendance and internal marks; agreed on weekly check-in.', action_items: i < 3 ? ['Improve lab attendance'] : [] })) })
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.HALL_TICKET}`, () => respond(hallTickets[0])),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.FEES}`, () =>
    respond({ total: 98_000, paid: 73_500, due: 24_500, instalments: Array.from({ length: 4 }, (_, i) => ({ id: `INST-${i + 1}`, label: `Instalment ${i + 1}`, amount: 24_500, due_on: isoDate(new Date(DEMO_TODAY.getTime() + (i - 2) * 45 * 86_400_000)), status: i < 2 ? 'paid' : i === 2 ? 'overdue' : 'upcoming', receipt_no: i < 2 ? `RCPT-${1000 + i}` : null, late_fee: i === 2 ? 500 : 0 })) })
  ),
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.FEES_PAY}`, ok),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.CIRCULARS}`, () =>
    respond(Array.from({ length: 40 }, (_, i) => ({ id: `CIR-${i + 1}`, title: ['Semester exam schedule released', 'Holiday notice', 'Hostel mess timings revised', 'Placement drive announcement', 'Library dues reminder'][i % 5], body: 'Please refer to the attached notice for full details.', published_at: iso(new Date(DEMO_TODAY.getTime() - i * 4 * 86_400_000)), read: i >= 8, category: ['exam', 'general', 'hostel', 'placement', 'library'][i % 5] })))
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.NOTIFICATIONS}`, () => respond(notifications.slice(0, 40))),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.MOOC}`, () => respond(moocEnrollments.slice(0, 12))),
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.CHECK_IN}`, ok),
  http.post(`*${ENDPOINTS.STUDENT_PORTAL.CHAT}`, () =>
    HttpResponse.json({ reply: 'Your attendance is currently 81.4%. You can miss at most 3 more classes this month and stay above the 75% threshold.', citations: [] })
  ),
  http.get(`*${ENDPOINTS.STUDENT_PORTAL.REPORT}`, () => respond(attendanceTrend.slice(-60))),

  /* ── Parent portal ────────────────────────────────────────────────── */
  http.post(`*${ENDPOINTS.PARENT_PORTAL.LOGIN}`, () =>
    HttpResponse.json({ access_token: 'demo-parent-token', student: students[0] })
  ),
  http.get('*/api/v1/parent/student/:id/attendance', () => respond(attendanceTrend.slice(-60))),
  http.get('*/api/v1/parent/student/:id/eligibility', () =>
    respond({ eligible: true, attendance_pct: students[0].attendance_pct, threshold: 75 })
  ),

  /* ── Certificates + misc reference ────────────────────────────────── */
  http.get('*/api/v1/certificates', () => respond(certificateRequests)),
  http.get('*/api/v1/regulations', () => respond(regulations)),
  http.get('*/api/v1/terms', () => respond(terms)),
  http.get('*/api/v1/exam-windows', () => respond(examWindows)),
];
