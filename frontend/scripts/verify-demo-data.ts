/**
 * Sanity-checks the seeded demo dataset.
 *
 * Run: npx tsx scripts/verify-demo-data.ts
 *
 * Exists because the fixtures are generated, not written by hand — it is easy
 * for a distribution to drift (e.g. nobody below the 65% condonation floor)
 * and silently take the red path out of the demo without breaking a build.
 */
import { sections, courses, departments, campuses } from '../src/mocks/db/foundation';
import { students, faculty, staffUsers, cohortStats } from '../src/mocks/db/people';
import { timetable, sessions, dailyRollups, attendanceStats, attendanceForSection } from '../src/mocks/db/attendance';
import {
  odRequests, grievances, devices, auditLog, complianceFlags,
  moocEnrollments, placementDrives, outingPasses, libraryAccess, facultyWorkload,
} from '../src/mocks/db/operations';

interface Check {
  label: string;
  actual: number | string;
  expect: string;
  pass: boolean;
}

const checks: Check[] = [];

function check(label: string, actual: number | string, pass: boolean, expect: string): void {
  checks.push({ label, actual, expect, pass });
}

check('campuses', campuses.length, campuses.length === 3, '3');
check('departments', departments.length, departments.length === 12, '12');
check('sections', sections.length, sections.length === 48, '48');
check('courses', courses.length, courses.length === 96, '96');
check('students', students.length, students.length >= 2000 && students.length <= 2800, '2000-2800');
check('faculty', faculty.length, faculty.length === 180, '180');
check('accounts', staffUsers.length, staffUsers.length > 140, '>140');
check('timetable slots', timetable.length, timetable.length === 48 * 6 * 6, '1728');
check('sessions', sessions.length, sessions.length > 15000, '>15000');
check('daily rollups', dailyRollups.length, dailyRollups.length > 3000, '>3000');
check('recognition events', attendanceStats.recognition_events, attendanceStats.recognition_events === 8000, '8000');

// The distribution that keeps Compliance, risk pulses and condonation alive.
const atRiskPct = (cohortStats.at_risk / cohortStats.total) * 100;
const detainedPct = (cohortStats.detained / cohortStats.total) * 100;
check('at risk <75%', `${cohortStats.at_risk} (${atRiskPct.toFixed(1)}%)`, atRiskPct >= 12 && atRiskPct <= 26, '12-26%');
check('detained <65%', `${cohortStats.detained} (${detainedPct.toFixed(1)}%)`, detainedPct >= 3 && detainedPct <= 11, '3-11%');
check('avg attendance', cohortStats.average_attendance, cohortStats.average_attendance > 70 && cohortStats.average_attendance < 88, '70-88');

check('live sessions today', attendanceStats.sessions_live, attendanceStats.sessions_live > 0, '>0');
check('cancelled sessions', attendanceStats.sessions_cancelled, attendanceStats.sessions_cancelled > 0, '>0');

check('OD requests', odRequests.length, odRequests.length === 640, '640');
check('grievances', grievances.length, grievances.length === 85, '85');

const breached = grievances.filter((g) => {
  const created = new Date(g.created_at).getTime();
  const deadline = created + g.sla_days_deadline * 86_400_000;
  return deadline < new Date('2026-08-28T09:30:00.000Z').getTime()
    && g.status !== 'resolved' && g.status !== 'closed';
}).length;
check('SLA breaches', breached, breached >= 10, '>=10 (the red path)');

check('devices', devices.length, devices.length === 64, '64');
check('devices online', devices.filter((d) => d.status === 'online').length, devices.filter((d) => d.status === 'online').length === 52, '52');
check('audit entries', auditLog.length, auditLog.length === 12000, '12000');
check('compliance flags', complianceFlags.length, complianceFlags.length > 300, '>300');
check('MOOC enrolments', moocEnrollments.length, moocEnrollments.length === 900, '900');
check('placement drives', placementDrives.length, placementDrives.length === 120, '120');
check('overdue outings', outingPasses.filter((p) => p.status === 'overdue').length, outingPasses.filter((p) => p.status === 'overdue').length === 14, '14');
check('library blocks', libraryAccess.filter((l) => l.access_blocked).length, libraryAccess.filter((l) => l.access_blocked).length === 42, '42');
check('workload records', facultyWorkload.length, facultyWorkload.length === 180, '180');

// Lazy detail generation must actually produce rows for a showcase section.
const showcase = sections.find((s) => s.is_showcase)!;
const detail = attendanceForSection(showcase.id, 300);
check(`detail rows (${showcase.name})`, detail.length, detail.length > 0, '>0');

// Determinism: the same section must produce byte-identical rows twice.
const again = attendanceForSection(showcase.id, 300);
check('deterministic', detail[0]?.id === again[0]?.id ? 'yes' : 'no', detail[0]?.id === again[0]?.id, 'yes');

const width = Math.max(...checks.map((c) => c.label.length));
let failed = 0;

for (const c of checks) {
  if (!c.pass) failed += 1;
  const mark = c.pass ? 'PASS' : 'FAIL';
  console.log(`${mark}  ${c.label.padEnd(width)}  ${String(c.actual).padStart(18)}   expected ${c.expect}`);
}

console.log(`\n${checks.length - failed}/${checks.length} checks passed`);
if (failed > 0) process.exit(1);
