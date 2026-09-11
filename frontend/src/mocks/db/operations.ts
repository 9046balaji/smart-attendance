import { Rand, times } from '../rng';
import { daysAgo, daysAhead, iso, isoDate, minutesAgo } from '../clock';
import { campuses, departments, sections, courses, personName } from './foundation';
import { students, faculty, staffUsers } from './people';

/* ══════════════════════════════════════════════════════════════════════════
   Workflow & request data — Leave/OD, grievances, appeals, compliance,
   notifications, exams, certificates.
   ══════════════════════════════════════════════════════════════════════════ */

/* ── Leave & OD ────────────────────────────────────────────────────────── */

export type ODStatus = 'pending' | 'approved' | 'rejected' | 'escalated';

export const odRequests = times(640, (index) => {
  const r = new Rand(`od:${index}`);
  const student = r.pick(students);
  const status = r.weighted({ pending: 120, approved: 380, rejected: 90, escalated: 50 }) as ODStatus;
  const createdDaysAgo = r.int(0, 75);

  return {
    id: index + 1,
    student_id: student.id,
    roll_no: student.roll_no,
    student_name: student.name,
    section_name: student.section_name,
    department_code: student.department_code,
    category: r.pick(['sport', 'workshop', 'medical', 'placement', 'conference', 'family']),
    reason: r.pick([
      'Inter-college sports meet at Amaravati',
      'IEEE technical symposium — paper presentation',
      'Medical leave with attached prescription',
      'Campus placement drive at partner firm',
      'National conference on AI in education',
      'Family emergency — verified by warden',
    ]),
    from_date: isoDate(daysAgo(createdDaysAgo)),
    to_date: isoDate(daysAgo(Math.max(0, createdDaysAgo - r.int(0, 3)))),
    periods_affected: r.int(1, 12),
    status,
    has_attachment: r.bool(0.4),
    submitted_at: iso(daysAgo(createdDaysAgo)),
    reviewed_at: status === 'pending' ? null : iso(daysAgo(Math.max(0, createdDaysAgo - 2))),
    reviewer_name: status === 'pending' ? null : r.pick(faculty).name,
    remarks: status === 'rejected' ? 'Supporting document not legible; resubmit.' : null,
  };
});

export const condonationRequests = times(180, (index) => {
  const r = new Rand(`condonation:${index}`);
  const pool = students.filter((s) => s.risk !== 'ok');
  const student = pool.length > 0 ? r.pick(pool) : r.pick(students);
  return {
    id: index + 1,
    student_id: student.id,
    roll_no: student.roll_no,
    student_name: student.name,
    section_name: student.section_name,
    attendance_pct: student.attendance_pct,
    shortfall_pct: Math.max(0, Math.round((75 - student.attendance_pct) * 10) / 10),
    status: r.weighted({
      submitted: 40,
      hod_approved: 35,
      vc_approved: 60,
      rejected: 25,
      withdrawn: 20,
    }),
    fee_paid: r.bool(0.7),
    submitted_at: iso(daysAgo(r.int(1, 60))),
  };
});

/* ── Grievances — 12 deliberately breached so the red path always shows ── */

export const grievances = times(85, (index) => {
  const r = new Rand(`grievance:${index}`);
  const student = r.pick(students);
  const isResolved = index >= 52;
  const isBreached = index < 12;
  const slaDays = 7;
  const createdDaysAgo = isBreached ? r.int(9, 22) : r.int(0, 6);

  return {
    id: `GRV-${String(index + 1).padStart(4, '0')}`,
    student_id: student.roll_no,
    student_name: student.name,
    subject_name: r.pick(courses).title,
    category: r.pick([
      'attendance_correction',
      'medical_rejection',
      'biometric_issue',
      'other',
    ]) as 'attendance_correction' | 'medical_rejection' | 'biometric_issue' | 'other',
    title: r.pick([
      'Marked absent despite being present in class',
      'Face not recognised by classroom camera',
      'Medical certificate rejected without reason',
      'OD approved but attendance not updated',
      'Duplicate absence recorded for the same period',
      'Lab attendance missing for the whole week',
    ]),
    description:
      'Attendance for the period was recorded as absent although the student was present. ' +
      'Requesting review of the edge node capture log and correction of the record.',
    status: (isResolved
      ? r.pick(['resolved', 'closed'])
      : r.pick(['open', 'assigned'])) as 'open' | 'assigned' | 'resolved' | 'closed',
    created_at: iso(daysAgo(createdDaysAgo)),
    resolved_at: isResolved ? iso(daysAgo(Math.max(0, createdDaysAgo - 3))) : undefined,
    assigned_staff_name: isResolved ? r.pick(faculty).name : undefined,
    resolution_remarks: isResolved
      ? 'Edge node log reviewed; capture gap confirmed. Attendance corrected and student notified.'
      : undefined,
    sla_days_deadline: slaDays,
  };
});

/* ── Mark appeals ──────────────────────────────────────────────────────── */

export const markAppeals = times(60, (index) => {
  const r = new Rand(`appeal:${index}`);
  const student = r.pick(students);
  const course = r.pick(courses);
  const original = r.int(8, 24);
  const status = r.weighted({ submitted: 20, under_review: 18, resolved: 15, rejected: 7 });
  return {
    id: index + 1,
    student_id: student.roll_no,
    student_name: student.name,
    subject_code: course.code,
    subject_name: course.title,
    assessment_type: r.pick(['mid1', 'mid2', 'assignment', 'lab', 'quiz']),
    original_marks: original,
    revised_marks: status === 'resolved' ? original + r.int(1, 5) : null,
    max_marks: 30,
    reason: 'Answer to question 4(b) was evaluated but marks were not totalled.',
    status,
    submitted_at: iso(daysAgo(r.int(1, 45))),
    reviewer_name: status === 'submitted' ? null : r.pick(faculty).name,
  };
});

/* ── Notifications ─────────────────────────────────────────────────────── */

export const notifications = times(600, (index) => {
  const r = new Rand(`notification:${index}`);
  const student = r.pick(students);
  return {
    id: index + 1,
    student_id: student.roll_no,
    student_name: student.name,
    recipient: student.guardian_phone,
    recipient_name: student.guardian_name,
    channel: r.weighted({ sms: 40, email: 30, push: 18, whatsapp: 10, voice: 2 }),
    severity: r.weighted({ info: 55, warning: 28, critical: 12, success: 5 }),
    template: r.pick([
      'attendance_shortfall',
      'weekly_review',
      'exam_eligibility',
      'fee_reminder',
      'od_decision',
    ]),
    subject: r.pick([
      'Weekly attendance review',
      'Attendance below 75% threshold',
      'Exam eligibility at risk',
      'Fee instalment due',
      'OD request decision',
    ]),
    body: 'Your ward attendance for the current review week is below the required threshold.',
    status: r.weighted({ delivered: 78, queued: 10, failed: 7, read: 5 }),
    read: r.bool(0.55),
    sent_at: iso(daysAgo(r.int(0, 90))),
  };
});

export const smsCredits = { balance: 41_820, monthly_quota: 60_000, used_this_month: 18_180 };

/* ── Exams ─────────────────────────────────────────────────────────────── */

export const examRooms = times(180, (index) => {
  const r = new Rand(`room:${index}`);
  return {
    id: `ROOM-${String(index + 1).padStart(3, '0')}`,
    block: r.pick(['A', 'B', 'C', 'D', 'E']),
    room_no: `${r.int(1, 4)}${String(index % 30).padStart(2, '0')}`,
    capacity: r.pick([30, 36, 40, 48, 60]),
    has_cctv: r.bool(0.8),
  };
});

export const hallTickets = students.slice(0, 2400).map((student, index) => {
  const r = new Rand(`hallticket:${index}`);
  const eligible = student.risk !== 'detained' && r.bool(0.96);
  return {
    id: `HT-${student.roll_no}`,
    student_id: student.id,
    roll_no: student.roll_no,
    student_name: student.name,
    section_name: student.section_name,
    room_id: r.pick(examRooms).id,
    seat_no: `${r.int(1, 60)}`,
    eligible,
    block_reason: eligible ? null : r.pick(['attendance_shortfall', 'fee_pending', 'library_dues']),
    exams: times(8, (i) => ({
      course_code: courses[(index + i) % courses.length].code,
      course_title: courses[(index + i) % courses.length].title,
      date: isoDate(daysAhead(10 + i * 2)),
      session: i % 2 === 0 ? 'FN' : 'AN',
    })),
  };
});

export const certificateRequests = times(180, (index) => {
  const r = new Rand(`certificate:${index}`);
  const student = r.pick(students);
  return {
    id: `CERT-${String(index + 1).padStart(4, '0')}`,
    student_id: student.id,
    roll_no: student.roll_no,
    student_name: student.name,
    type: r.pick(['bonafide', 'conduct', 'transcript', 'course_completion']),
    status: r.weighted({ requested: 45, processing: 40, ready: 60, collected: 35 }),
    requested_at: iso(daysAgo(r.int(0, 60))),
    fee: r.pick([0, 50, 100, 250]),
  };
});

/* ══════════════════════════════════════════════════════════════════════════
   Platform — devices, agents, archival, audit
   ══════════════════════════════════════════════════════════════════════════ */

export const devices = times(64, (index) => {
  const r = new Rand(`device:${index}`);
  const status = index < 52 ? 'online' : index < 59 ? 'degraded' : 'offline';
  const campus = campuses[index % campuses.length];
  const section = sections[index % sections.length];

  return {
    id: `EDGE-${String(index + 1).padStart(3, '0')}`,
    device_id: `EDGE-${String(index + 1).padStart(3, '0')}`,
    name: `${section.room} Vision Node`,
    campus_id: campus.id,
    campus_name: campus.name,
    room: section.room,
    section_id: section.id,
    status,
    firmware: r.pick(['2.4.1', '2.4.0', '2.3.8', '2.5.0-rc1']),
    ip_address: `10.${r.int(0, 40)}.${r.int(0, 255)}.${r.int(2, 254)}`,
    last_heartbeat: status === 'offline' ? iso(daysAgo(r.int(2, 14))) : iso(minutesAgo(r.int(0, 9))),
    uptime_pct: status === 'online' ? r.num(97, 99.99, 2) : r.num(62, 96, 2),
    fps: status === 'offline' ? 0 : r.num(11, 30, 1),
    temperature_c: r.num(38, 74, 1),
    queue_depth: status === 'degraded' ? r.int(40, 300) : r.int(0, 12),
    // 30-day heartbeat series for the sparkline on each device card.
    heartbeat_series: times(30, (day) => ({
      date: isoDate(daysAgo(29 - day)),
      uptime_pct: r.num(status === 'online' ? 96 : 55, 100, 1),
    })),
    lat: campus.lat + r.num(-0.006, 0.006, 5),
    lng: campus.lng + r.num(-0.006, 0.006, 5),
  };
});

export const agents = [
  { id: 'AG-ATT', name: 'Attendance Compliance Agent', kind: 'compliance' },
  { id: 'AG-OPS', name: 'SmartClass Ops Agent', kind: 'operations' },
  { id: 'AG-NAV', name: 'API Route Navigator', kind: 'routing' },
  { id: 'AG-VLM', name: 'VLM Auto-Resolver', kind: 'vision' },
  { id: 'AG-RPT', name: 'Report Synthesiser', kind: 'reporting' },
].map((agent, index) => {
  const r = new Rand(`agent:${agent.id}`);
  return {
    ...agent,
    status: index === 3 ? 'degraded' : 'healthy',
    runs_24h: r.int(60, 480),
    success_rate: r.num(index === 3 ? 0.71 : 0.94, 0.999, 3),
    p50_latency_ms: r.int(180, 900),
    p95_latency_ms: r.int(1200, 5200),
    token_cost_usd_24h: r.num(0.8, 14.5, 2),
    series: times(24, (hour) => ({
      hour: `${String(hour).padStart(2, '0')}:00`,
      runs: r.int(2, 40),
      p95_ms: r.int(700, 4800),
      errors: r.int(0, index === 3 ? 6 : 2),
    })),
  };
});

export const agentRuns = times(2400, (index) => {
  const r = new Rand(`agentrun:${index}`);
  const agent = agents[index % agents.length];
  const ok = r.bool(agent.success_rate);
  return {
    id: `RUN-${String(index + 1).padStart(6, '0')}`,
    agent_id: agent.id,
    agent_name: agent.name,
    status: ok ? 'succeeded' : r.pick(['failed', 'timeout', 'rejected']),
    latency_ms: r.int(120, 6000),
    tokens_in: r.int(400, 9000),
    tokens_out: r.int(80, 2400),
    cost_usd: r.num(0.001, 0.09, 4),
    started_at: iso(daysAgo(r.int(0, 14))),
  };
});

export const archivalJobs = times(45, (index) => {
  const r = new Rand(`archival:${index}`);
  return {
    id: `ARC-${String(index + 1).padStart(3, '0')}`,
    scope: r.pick(['attendance_events', 'recognition_frames', 'audit_log', 'notifications']),
    retention_days: r.pick([90, 180, 365, 1095]),
    status: r.weighted({ completed: 32, scheduled: 8, running: 3, failed: 2 }),
    rows_affected: r.int(1_200, 480_000),
    bytes_reclaimed: r.int(2_000_000, 9_000_000_000),
    dpdp_basis: r.pick(['consent_withdrawn', 'retention_expiry', 'purge_request']),
    ran_at: iso(daysAgo(r.int(0, 120))),
  };
});

const AUDIT_ACTIONS = [
  'attendance.override', 'attendance.bulk_mark', 'student.create', 'student.update',
  'user.login', 'user.login_failed', 'user.role_change', 'device.reboot',
  'faiss.rebuild', 'faiss.compact', 'report.export', 'grievance.resolve',
  'od.approve', 'od.reject', 'condonation.decide', 'timetable.publish',
  'config.update', 'archival.purge', 'notification.send', 'exam.seating_publish',
];

export const auditLog = times(12_000, (index) => {
  const r = new Rand(`audit:${index}`);
  const actor = r.pick(staffUsers);
  const action = r.pick(AUDIT_ACTIONS);
  return {
    id: `AUD-${String(index + 1).padStart(6, '0')}`,
    action,
    actor_id: actor.id,
    actor_name: actor.display_name,
    actor_role: actor.role,
    target: r.pick(students).roll_no,
    outcome: action.endsWith('failed') ? 'failure' : r.weighted({ success: 94, failure: 6 }),
    ip_address: `10.${r.int(0, 40)}.${r.int(0, 255)}.${r.int(2, 254)}`,
    detail: `${action} performed via web console`,
    created_at: iso(daysAgo(r.int(0, 180))),
  };
});

/* ══════════════════════════════════════════════════════════════════════════
   Campus systems — placement, hostel, library, MOOC, workload, sabbatical
   ══════════════════════════════════════════════════════════════════════════ */

const COMPANIES = [
  'Infosys', 'TCS', 'Wipro', 'Accenture', 'Cognizant', 'Deloitte', 'Amazon',
  'Microsoft', 'Zoho', 'Freshworks', 'Qualcomm', 'Cisco', 'Oracle', 'SAP Labs',
];

export const placementDrives = times(120, (index) => {
  const r = new Rand(`drive:${index}`);
  const applicants = r.int(40, 260);
  return {
    id: `DRV-${String(index + 1).padStart(3, '0')}`,
    company: r.pick(COMPANIES),
    role: r.pick(['SDE-1', 'Analyst', 'Associate Engineer', 'Data Engineer', 'QA Engineer']),
    package_lpa: r.num(3.5, 44, 1),
    drive_date: isoDate(daysAgo(r.int(-30, 180))),
    eligibility_cgpa: r.pick([6.0, 6.5, 7.0, 7.5]),
    applicants,
    shortlisted: Math.round(applicants * r.num(0.3, 0.6)),
    offers: Math.round(applicants * r.num(0.05, 0.25)),
    status: r.weighted({ completed: 70, scheduled: 30, in_progress: 20 }),
  };
});

export const hostelResidents = students
  .filter((s) => s.residence === 'hostel')
  .slice(0, 1200)
  .map((student, index) => {
    const r = new Rand(`hostel:${index}`);
    return {
      id: `HST-${student.roll_no}`,
      student_id: student.id,
      roll_no: student.roll_no,
      student_name: student.name,
      block: r.pick(['Ganga', 'Yamuna', 'Krishna', 'Godavari', 'Kaveri']),
      room_no: `${r.int(1, 4)}${String(r.int(1, 60)).padStart(2, '0')}`,
      warden_name: personName(r),
    };
  });

export const outingPasses = times(340, (index) => {
  const r = new Rand(`outing:${index}`);
  const resident = r.pick(hostelResidents);
  const overdue = index < 14;
  return {
    id: `OUT-${String(index + 1).padStart(4, '0')}`,
    student_id: resident.roll_no,
    student_name: resident.student_name,
    block: resident.block,
    purpose: r.pick(['Home visit', 'Medical', 'Shopping', 'Family function', 'Academic']),
    out_at: iso(daysAgo(overdue ? r.int(2, 6) : r.int(0, 1))),
    expected_return_at: iso(daysAgo(overdue ? r.int(1, 4) : -1)),
    actual_return_at: overdue ? null : iso(daysAgo(0)),
    status: overdue ? 'overdue' : r.weighted({ returned: 260, active: 66 }),
  };
});

export const libraryAccess = students.slice(0, 900).map((student, index) => {
  const r = new Rand(`library:${index}`);
  const blocked = index < 42;
  return {
    id: `LIB-${student.roll_no}`,
    student_id: student.id,
    roll_no: student.roll_no,
    student_name: student.name,
    section_name: student.section_name,
    books_issued: r.int(0, 6),
    overdue_count: blocked ? r.int(1, 4) : 0,
    fine_due: blocked ? r.int(20, 480) : 0,
    access_blocked: blocked,
    block_reason: blocked ? 'Overdue items beyond grace period' : null,
    last_entry_at: iso(daysAgo(r.int(0, 20))),
  };
});

const MOOC_PLATFORMS = ['NPTEL', 'Coursera', 'edX', 'Udemy'];

export const moocCourses = times(40, (index) => {
  const r = new Rand(`mooccourse:${index}`);
  return {
    id: `MOOC-${String(index + 1).padStart(3, '0')}`,
    platform: r.pick(MOOC_PLATFORMS),
    title: r.pick([
      'Deep Learning Specialisation', 'Cloud Architecture Fundamentals',
      'Data Structures in Java', 'Applied Machine Learning', 'Cyber Security Essentials',
      'Embedded Systems Design', 'Business Analytics with Python', 'Design Thinking',
    ]),
    weeks: r.pick([4, 8, 12]),
    credits: r.pick([1, 2, 3]),
  };
});

export const moocEnrollments = times(900, (index) => {
  const r = new Rand(`mooc:${index}`);
  const student = r.pick(students);
  const course = r.pick(moocCourses);
  const progress = r.int(0, 100);
  return {
    id: `ME-${String(index + 1).padStart(4, '0')}`,
    student_id: student.roll_no,
    student_name: student.name,
    section_name: student.section_name,
    platform: course.platform,
    course_title: course.title,
    progress_pct: progress,
    certified: progress === 100 || (progress > 85 && r.bool(0.6)),
    score: progress > 60 ? r.int(55, 99) : null,
    enrolled_at: iso(daysAgo(r.int(20, 300))),
  };
});

export const facultyWorkload = faculty.map((f) => ({
  faculty_id: f.id,
  employee_id: f.employee_id,
  name: f.name,
  department_code: f.department_code,
  designation: f.designation,
  weekly_load_hours: f.weekly_load_hours,
  target_load_hours: f.target_load_hours,
  variance: f.weekly_load_hours - f.target_load_hours,
  status:
    f.weekly_load_hours > f.target_load_hours + 2
      ? 'over'
      : f.weekly_load_hours < f.target_load_hours - 2
        ? 'under'
        : 'on_target',
  sections_handled: sections.filter((s) => s.department_code === f.department_code).length,
}));

export const sabbaticals = faculty
  .filter((f) => f.sabbatical_status !== 'none')
  .slice(0, 22)
  .map((f, index) => {
    const r = new Rand(`sabbatical:${index}`);
    return {
      id: `SAB-${String(index + 1).padStart(3, '0')}`,
      faculty_id: f.id,
      faculty_name: f.name,
      department_code: f.department_code,
      status: f.sabbatical_status,
      purpose: r.pick(['PhD research', 'Industry fellowship', 'Postdoctoral study', 'Book authorship']),
      starts_on: isoDate(daysAgo(r.int(30, 300))),
      ends_on: isoDate(daysAhead(r.int(30, 400))),
      credits_banked: r.int(0, 24),
    };
  });

export const curriculumVersions = times(6, (index) => {
  const r = new Rand(`curriculum:${index}`);
  const code = ['R19', 'R20', 'R21', 'R22', 'R22A', 'R25'][index];
  return {
    id: `CUR-${code}`,
    code,
    name: `Regulation ${code}`,
    status: index === 3 || index === 4 ? 'active' : index === 5 ? 'draft' : 'archived',
    courses_mapped: r.int(90, 145),
    total_credits: r.pick([152, 156, 158, 160]),
    approved_on: isoDate(daysAgo(r.int(200, 2400))),
  };
});

/* ── Compliance ────────────────────────────────────────────────────────── */

export const complianceFlags = students
  .filter((s) => s.risk !== 'ok')
  .map((student, index) => {
    const r = new Rand(`compliance:${index}`);
    return {
      id: `CMP-${student.roll_no}`,
      student_id: student.id,
      roll_no: student.roll_no,
      student_name: student.name,
      section_name: student.section_name,
      department_code: student.department_code,
      attendance_pct: student.attendance_pct,
      threshold_pct: 75,
      shortfall_pct: Math.round((75 - student.attendance_pct) * 10) / 10,
      risk: student.risk,
      condonation_status: r.weighted({
        none: 45,
        applied: 25,
        approved: 20,
        denied: 10,
      }),
      notified_guardian: r.bool(0.7),
      flagged_at: iso(daysAgo(r.int(0, 30))),
    };
  });

export const reviewCycles = times(12, (index) => {
  const r = new Rand(`cycle:${index}`);
  return {
    id: `RC-${index + 1}`,
    week_no: index + 1,
    starts_on: isoDate(daysAgo((11 - index) * 7 + 6)),
    ends_on: isoDate(daysAgo((11 - index) * 7)),
    students_reviewed: r.int(2200, 2560),
    flagged: r.int(280, 520),
    notified: r.int(240, 480),
    status: index === 11 ? 'in_progress' : 'completed',
  };
});

export const operationsStats = {
  od_requests: odRequests.length,
  grievances: grievances.length,
  grievances_breached: 12,
  devices_online: devices.filter((d) => d.status === 'online').length,
  devices_total: devices.length,
  audit_entries: auditLog.length,
  compliance_flags: complianceFlags.length,
  departments: departments.length,
};
