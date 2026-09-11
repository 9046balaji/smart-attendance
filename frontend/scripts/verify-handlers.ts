/**
 * Exercises the MSW handlers over real fetch calls.
 *
 * Run: npx tsx scripts/verify-handlers.ts
 *
 * A handler that compiles is not a handler that responds — a wrong path glob
 * or a bad envelope only shows up at request time. This hits one endpoint per
 * domain and asserts the shape the pages actually consume.
 */
import { setupServer } from 'msw/node';
import { handlers } from '../src/mocks/handlers';
import { setLatency } from '../src/mocks/state';

setLatency(0);

const server = setupServer(...handlers);
server.listen({ onUnhandledRequest: 'error' });

const BASE = 'http://localhost:8000';

interface Probe {
  path: string;
  expect: (body: unknown) => boolean;
  describe: string;
}

const probes: Probe[] = [
  { path: '/api/v1/health', describe: 'health reports demo mode', expect: (b) => (b as { mode: string }).mode === 'demo' },
  { path: '/api/v1/dashboard/stats', describe: 'dashboard has a student count', expect: (b) => (b as { total_students: number }).total_students > 2000 },
  { path: '/api/v1/students?limit=50', describe: 'students paginate to 50', expect: (b) => Array.isArray(b) && b.length === 50 },
  { path: '/api/v1/students?limit=50&department=CSE', describe: 'students filter by department', expect: (b) => Array.isArray(b) && b.every((r) => (r as { department_code: string }).department_code === 'CSE') },
  { path: '/api/v1/sessions', describe: 'sessions returns rows', expect: (b) => Array.isArray(b) && b.length > 0 },
  { path: '/api/v1/grievances', describe: 'grievances returns 85', expect: (b) => Array.isArray(b) && b.length === 85 },
  { path: '/api/v1/devices', describe: 'devices returns 64', expect: (b) => Array.isArray(b) && b.length === 64 },
  { path: '/api/v1/audit?limit=100', describe: 'audit paginates', expect: (b) => Array.isArray(b) && b.length === 100 },
  { path: '/api/v1/od-requests', describe: 'OD requests returns rows', expect: (b) => Array.isArray(b) && b.length > 0 },
  { path: '/api/v1/compliance/defaulters', describe: 'defaulters returns rows', expect: (b) => Array.isArray(b) && b.length > 300 },
  { path: '/api/v1/timetable/today', describe: 'timetable today returns slots', expect: (b) => Array.isArray(b) && b.length > 0 },
  { path: '/api/v1/analytics/weekly-trend', describe: 'weekly trend returns a series', expect: (b) => Array.isArray(b) && b.length > 0 },
  { path: '/api/v1/filters/sections', describe: 'section filter returns 48', expect: (b) => Array.isArray(b) && b.length === 48 },
  { path: '/api/v1/student/attendance', describe: 'student attendance has subjects', expect: (b) => Array.isArray((b as { subjects: unknown[] }).subjects) },
  { path: '/api/v1/student/fees', describe: 'student fees has 4 instalments', expect: (b) => (b as { instalments: unknown[] }).instalments.length === 4 },
  { path: '/api/v1/config/campuses', describe: 'campuses returns 3', expect: (b) => Array.isArray(b) && b.length === 3 },
  { path: '/api/v1/mooc?limit=100', describe: 'MOOC paginates', expect: (b) => Array.isArray(b) && b.length === 100 },
  { path: '/api/v1/sections/SEC-CSE-1A/students', describe: 'section roster resolves', expect: (b) => Array.isArray(b) && b.length > 40 },
];

let failed = 0;
const width = Math.max(...probes.map((p) => p.describe.length));

for (const probe of probes) {
  try {
    const response = await fetch(`${BASE}${probe.path}`);
    const body = await response.json();
    const pass = response.ok && probe.expect(body);
    if (!pass) failed += 1;
    console.log(`${pass ? 'PASS' : 'FAIL'}  ${probe.describe.padEnd(width)}  ${response.status}  ${probe.path}`);
  } catch (error) {
    failed += 1;
    console.log(`FAIL  ${probe.describe.padEnd(width)}  threw  ${(error as Error).message}`);
  }
}

/* ── Auth: every credential in the demo table maps to the right role ─────── */

async function login(username: string, password: string) {
  const res = await fetch(`${BASE}/auth/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  return { status: res.status, body: res.ok ? await res.json() : null };
}

const AUTH_CASES: Array<[user: string, pass: string, role: string]> = [
  ['admin', 'admin123', 'superadmin'],
  ['hod.cse', 'Staff@2025', 'admin'],
  ['hod.ece', 'Staff@2025', 'admin'],
  ['hod.it', 'Staff@2025', 'admin'],
  ['fac.cse1', 'Staff@2025', 'faculty'],
  ['fac.ece1', 'Staff@2025', 'faculty'],
  ['fac.it1', 'Staff@2025', 'faculty'],
  ['viewer.cse', 'Staff@2025', 'viewer'],
];

for (const [user, pass, expectedRole] of AUTH_CASES) {
  const { status, body } = await login(user, pass);
  const actual = body?.user?.role;
  const pass_ = status === 200 && actual === expectedRole;
  if (!pass_) failed += 1;
  console.log(`${pass_ ? 'PASS' : 'FAIL'}  ${`login ${user} -> ${expectedRole}`.padEnd(width)}  ${status}  got ${actual ?? '-'}`);
}

// A wrong password must be rejected, not silently accepted.
const badPassword = await login('admin', 'wrong');
const badOk = badPassword.status === 401;
if (!badOk) failed += 1;
console.log(`${badOk ? 'PASS' : 'FAIL'}  ${'wrong password rejected'.padEnd(width)}  ${badPassword.status}`);

const unknownUser = await login('nobody', 'Staff@2025');
const unknownOk = unknownUser.status === 401;
if (!unknownOk) failed += 1;
console.log(`${unknownOk ? 'PASS' : 'FAIL'}  ${'unknown user rejected'.padEnd(width)}  ${unknownUser.status}`);

// Students log in with roll number + DOB in any of three formats.
for (const dob of ['2003-05-15', '15-05-2003', '15/05/2003']) {
  const res = await fetch(`${BASE}/api/v1/student/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ roll_no: '211FA04001', dob }),
  });
  const okStatus = res.status === 200;
  if (!okStatus) failed += 1;
  console.log(`${okStatus ? 'PASS' : 'FAIL'}  ${`student DOB format ${dob}`.padEnd(width)}  ${res.status}`);
}

const badDob = await fetch(`${BASE}/api/v1/student/login`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ roll_no: '211FA04001', dob: 'not-a-date' }),
});
const badDobOk = badDob.status === 401;
if (!badDobOk) failed += 1;
console.log(`${badDobOk ? 'PASS' : 'FAIL'}  ${'malformed DOB rejected'.padEnd(width)}  ${badDob.status}`);

const AUTH_CHECKS = AUTH_CASES.length + 6;

// The demo state switch must actually change every response, not just one.
const { setDemoState } = await import('../src/mocks/state');

setDemoState('empty');
const emptyBody = await (await fetch(`${BASE}/api/v1/grievances`)).json();
const emptyOk = Array.isArray(emptyBody) && emptyBody.length === 0;
if (!emptyOk) failed += 1;
console.log(`${emptyOk ? 'PASS' : 'FAIL'}  ${'demo state "empty" empties lists'.padEnd(width)}`);

setDemoState('error');
const errorStatus = (await fetch(`${BASE}/api/v1/grievances`)).status;
const errorOk = errorStatus === 503;
if (!errorOk) failed += 1;
console.log(`${errorOk ? 'PASS' : 'FAIL'}  ${'demo state "error" returns 503'.padEnd(width)}  ${errorStatus}`);

setDemoState('denied');
const deniedStatus = (await fetch(`${BASE}/api/v1/grievances`)).status;
const deniedOk = deniedStatus === 403;
if (!deniedOk) failed += 1;
console.log(`${deniedOk ? 'PASS' : 'FAIL'}  ${'demo state "denied" returns 403'.padEnd(width)}  ${deniedStatus}`);

setDemoState('populated');
server.close();

const total = probes.length + AUTH_CHECKS + 3;
console.log(`\n${total - failed}/${total} handler checks passed`);
if (failed > 0) process.exit(1);
