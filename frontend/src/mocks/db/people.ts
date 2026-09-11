import { Rand, times } from '../rng';
import { daysAgo, iso, isoDate } from '../clock';
import { sections, departments, courses, personName, type Section } from './foundation';

/* ── Types ─────────────────────────────────────────────────────────────── */

export interface Student {
  id: string;
  roll_no: string;
  name: string;
  email: string;
  phone: string;
  section_id: string;
  section_name: string;
  department_code: string;
  year: number;
  semester: number;
  avatar_url: string;
  biometric_consent: boolean;
  face_enrolled_at: string | null;
  enrolled_on: string;
  residence: 'hostel' | 'day_scholar';
  attendance_pct: number;
  /** Derived from attendance_pct against the R22 75% / 65% thresholds. */
  risk: 'ok' | 'at_risk' | 'detained';
  cgpa: number;
  guardian_name: string;
  guardian_phone: string;
  guardian_email: string;
  is_active: boolean;
}

export interface Faculty {
  id: string;
  employee_id: string;
  name: string;
  email: string;
  phone: string;
  department_code: string;
  designation: string;
  subjects: string[];
  weekly_load_hours: number;
  target_load_hours: number;
  joined_on: string;
  sabbatical_status: 'none' | 'applied' | 'approved' | 'on_leave' | 'returned';
  is_active: boolean;
}

export interface StaffUser {
  id: string;
  username: string;
  display_name: string;
  email: string;
  role: 'superadmin' | 'admin' | 'faculty' | 'viewer' | 'student';
  department: string;
  is_active: boolean;
  status: 'active' | 'disabled' | 'locked';
  last_login_at: string | null;
  created_at: string;
  permissions: string[];
}

/* ── Distribution notes ────────────────────────────────────────────────────
   Attendance is gaussian around 81% rather than uniform, then deliberately
   skewed so roughly 18% of the cohort sits below the 75% R22 threshold and 6%
   below the 65% condonation floor. Without that spread the Compliance screen,
   the risk pulses and the condonation report all render empty and the demo
   never shows its most important path.
   ────────────────────────────────────────────────────────────────────────── */

const DESIGNATIONS = [
  'Professor',
  'Associate Professor',
  'Assistant Professor',
  'Senior Assistant Professor',
  'Visiting Faculty',
];

function riskFor(pct: number): Student['risk'] {
  if (pct < 65) return 'detained';
  if (pct < 75) return 'at_risk';
  return 'ok';
}

function slug(name: string): string {
  return name.toLowerCase().replace(/[^a-z]+/g, '.');
}

/**
 * Deterministic avatar. Uses a data-free initials URL rather than an external
 * image host so the demo works fully offline — a broken avatar on 2,400 rows
 * looks far worse than a generated one.
 */
function avatarFor(name: string, seed: number): string {
  const initials = name
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();
  const hue = seed % 360;
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 80 80">` +
    `<rect width="80" height="80" rx="40" fill="hsl(${hue} 45% 42%)"/>` +
    `<text x="40" y="52" font-family="Inter,sans-serif" font-size="30" font-weight="600" ` +
    `fill="#fff" text-anchor="middle">${initials}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}

/* ── Students ──────────────────────────────────────────────────────────── */

function buildStudentsForSection(section: Section, sectionIndex: number): Student[] {
  const rand = new Rand(`students:${section.id}`);
  const admissionYear = 2026 - section.year;

  return times(section.strength, (index) => {
    const name = personName(rand);
    const serial = String(index + 1).padStart(3, '0');
    const rollNo = `${String(admissionYear).slice(2)}${section.department_code}${serial}`;

    // Bands are assigned first, then a value is drawn inside the chosen band.
    // Drawing from one gaussian and *then* forcing a tail double-counts, which
    // pushed the at-risk cohort to 30% instead of the intended 18%.
    const band = rand.float();
    const attendance =
      band < 0.06
        ? rand.num(48, 64.9, 1)                       //  6% detained  (<65)
        : band < 0.18
          ? rand.num(65, 74.4, 1)                     // 12% at risk   (65-75)
          : Math.round(rand.gaussian(86, 6, 75, 99.5) * 10) / 10; // 82% ok

    const consent = rand.bool(0.94);

    return {
      id: `STU-${rollNo}`,
      roll_no: rollNo,
      name,
      email: `${slug(name)}.${serial}@vignan.ac.in`,
      phone: `+91 9${rand.int(100000000, 999999999)}`,
      section_id: section.id,
      section_name: section.name,
      department_code: section.department_code,
      year: section.year,
      semester: section.semester,
      avatar_url: avatarFor(name, sectionIndex * 97 + index * 13),
      biometric_consent: consent,
      face_enrolled_at: consent && rand.bool(0.91) ? iso(daysAgo(rand.int(30, 400))) : null,
      enrolled_on: isoDate(daysAgo((2026 - admissionYear) * 365 + rand.int(0, 30))),
      residence: rand.bool(0.46) ? 'hostel' : 'day_scholar',
      attendance_pct: attendance,
      risk: riskFor(attendance),
      cgpa: rand.num(5.4, 9.7, 2),
      guardian_name: personName(rand),
      guardian_phone: `+91 9${rand.int(100000000, 999999999)}`,
      guardian_email: `guardian.${serial}@example.com`,
      is_active: rand.bool(0.985),
    };
  });
}

export const students: Student[] = sections.flatMap(buildStudentsForSection);

export const studentsBySection = new Map<string, Student[]>();
for (const student of students) {
  const bucket = studentsBySection.get(student.section_id) ?? [];
  bucket.push(student);
  studentsBySection.set(student.section_id, bucket);
}

export const studentById = new Map(students.map((s) => [s.id, s]));
export const studentByRoll = new Map(students.map((s) => [s.roll_no, s]));

/* ── Faculty ───────────────────────────────────────────────────────────── */

export const faculty: Faculty[] = departments.flatMap((dept, deptIndex) => {
  const rand = new Rand(`faculty:${dept.code}`);
  const deptCourses = courses.filter((c) => c.department_code === dept.code);

  return times(15, (index) => {
    const name = personName(rand);
    const load = rand.int(10, 24);
    return {
      id: `FAC-${dept.code}-${String(index + 1).padStart(3, '0')}`,
      employee_id: `VF${String(deptIndex * 15 + index + 1001)}`,
      name,
      email: `${slug(name)}@vignan.ac.in`,
      phone: `+91 9${rand.int(100000000, 999999999)}`,
      department_code: dept.code,
      designation: rand.pick(DESIGNATIONS),
      subjects: rand.sample(deptCourses.map((c) => c.title), rand.int(1, 3)),
      weekly_load_hours: load,
      target_load_hours: 18,
      joined_on: isoDate(daysAgo(rand.int(200, 5200))),
      sabbatical_status: rand.weighted({
        none: 88,
        applied: 4,
        approved: 3,
        on_leave: 3,
        returned: 2,
      }),
      is_active: rand.bool(0.97),
    };
  });
});

export const facultyById = new Map(faculty.map((f) => [f.id, f]));

/* ── Accounts ──────────────────────────────────────────────────────────── */

const accountRand = new Rand('accounts:v1');

const SUPERADMINS = ['Registrar Office', 'Director IT', 'Dean Academics'];
const ADMINS = [
  'Exam Cell Admin',
  'Attendance Cell',
  'Hostel Warden Office',
  'Library Admin',
  'Placement Cell',
  'Transport Office',
  'Accounts Section',
  'Admissions Office',
];

export const staffUsers: StaffUser[] = [
  ...SUPERADMINS.map((label, index) => ({
    id: `USR-SA-${index + 1}`,
    username: slug(label),
    display_name: label,
    email: `${slug(label)}@vignan.ac.in`,
    role: 'superadmin' as const,
    department: 'Administration',
    is_active: true,
    status: 'active' as const,
    last_login_at: iso(daysAgo(accountRand.int(0, 3))),
    created_at: isoDate(daysAgo(accountRand.int(400, 1800))),
    permissions: ['*'],
  })),

  ...ADMINS.map((label, index) => ({
    id: `USR-AD-${index + 1}`,
    username: slug(label),
    display_name: label,
    email: `${slug(label)}@vignan.ac.in`,
    role: 'admin' as const,
    department: 'Administration',
    is_active: accountRand.bool(0.9),
    status: accountRand.weighted({ active: 85, disabled: 10, locked: 5 }) as StaffUser['status'],
    last_login_at: accountRand.bool(0.9) ? iso(daysAgo(accountRand.int(0, 30))) : null,
    created_at: isoDate(daysAgo(accountRand.int(200, 1500))),
    permissions: ['students:write', 'attendance:write', 'reports:read'],
  })),

  ...faculty.slice(0, 120).map((f, index) => ({
    id: `USR-FC-${index + 1}`,
    username: slug(f.name),
    display_name: f.name,
    email: f.email,
    role: 'faculty' as const,
    department: f.department_code,
    is_active: f.is_active,
    status: (f.is_active ? 'active' : 'disabled') as StaffUser['status'],
    last_login_at: accountRand.bool(0.85) ? iso(daysAgo(accountRand.int(0, 21))) : null,
    created_at: f.joined_on,
    permissions: ['attendance:write', 'sessions:write'],
  })),

  ...times(13, (index) => ({
    id: `USR-VW-${index + 1}`,
    username: `viewer.${index + 1}`,
    display_name: `${accountRand.pick(['NAAC', 'NBA', 'Audit', 'Board', 'Trust'])} Reviewer ${index + 1}`,
    email: `viewer${index + 1}@vignan.ac.in`,
    role: 'viewer' as const,
    department: 'External',
    is_active: true,
    status: 'active' as StaffUser['status'],
    last_login_at: accountRand.bool(0.5) ? iso(daysAgo(accountRand.int(1, 90))) : null,
    created_at: isoDate(daysAgo(accountRand.int(60, 600))),
    permissions: ['reports:read'],
  })),
];

/* ── Cohort-level aggregates used by dashboards ────────────────────────── */

export const cohortStats = {
  total: students.length,
  active: students.filter((s) => s.is_active).length,
  at_risk: students.filter((s) => s.risk === 'at_risk').length,
  detained: students.filter((s) => s.risk === 'detained').length,
  consented: students.filter((s) => s.biometric_consent).length,
  face_enrolled: students.filter((s) => s.face_enrolled_at !== null).length,
  hostel: students.filter((s) => s.residence === 'hostel').length,
  average_attendance:
    Math.round(
      (students.reduce((sum, s) => sum + s.attendance_pct, 0) / students.length) * 10
    ) / 10,
};
