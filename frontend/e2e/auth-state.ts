import path from 'node:path';

/**
 * Shared account list and storage-state paths.
 *
 * Deliberately a plain module, not a spec: Playwright refuses to let one test
 * file import another, so these constants cannot live in `auth.setup.ts`
 * alongside the setup tests that write the files.
 */

export const STATE_DIR = path.join('e2e', '.auth');

export const ACCOUNTS = {
  superadmin: { username: 'admin', password: 'admin123' },
  admin: { username: 'hod.cse', password: 'Staff@2025' },
  faculty: { username: 'fac.cse1', password: 'Staff@2025' },
  viewer: { username: 'viewer.cse', password: 'Staff@2025' },
} as const;

export type AccountName = keyof typeof ACCOUNTS;

/**
 * The student portal is a separate auth realm — roll number + date of birth,
 * not username + password — so it cannot go in ACCOUNTS above. It still needs a
 * saved session for the same reason: `/api/v1/student/login` shares the
 * `RATE_LIMIT_LOGIN = "30/minute"` budget, and logging in per test exhausts it.
 */
export const STUDENT = { roll: '211FA04001', dob: '15/05/2003' } as const;

export function studentStatePath(): string {
  return path.join(STATE_DIR, 'student.json');
}

export function statePath(name: AccountName): string {
  return path.join(STATE_DIR, `${name}.json`);
}
