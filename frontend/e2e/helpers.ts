import { expect, type Page, test } from '@playwright/test';

type StaffCreds = { username: string; password: string };
type StudentCreds = { rollNumber: string; dob: string };

const readEnv = (key: string): string => {
  const runtime = globalThis as { process?: { env?: Record<string, string | undefined> } };
  return runtime.process?.env?.[key] ?? '';
};

export const getStaffCreds = (): StaffCreds | null => {
  const username = readEnv('E2E_STAFF_USERNAME');
  const password = readEnv('E2E_STAFF_PASSWORD');
  if (!username || !password) return null;
  return { username, password };
};

export const getAdminCreds = (): StaffCreds | null => {
  const username = readEnv('E2E_ADMIN_USERNAME');
  const password = readEnv('E2E_ADMIN_PASSWORD');
  if (!username || !password) return null;
  return { username, password };
};

export const getStudentCreds = (): StudentCreds | null => {
  const rollNumber = readEnv('E2E_STUDENT_ROLL');
  const dob = readEnv('E2E_STUDENT_DOB');
  if (!rollNumber || !dob) return null;
  return { rollNumber, dob };
};

export async function loginAsStaff(page: Page, creds: StaffCreds): Promise<void> {
  await page.goto('/login');
  await page.getByTestId('login-tab-staff').click();
  await page.getByTestId('staff-username-input').fill(creds.username);
  await page.getByTestId('staff-password-input').fill(creds.password);
  await page.getByTestId('staff-login-submit').click();
  await expect(page).toHaveURL(/\/overview$/);
}

export async function loginAsStudent(page: Page, creds: StudentCreds): Promise<void> {
  await page.goto('/login');
  await page.getByTestId('login-tab-student').click();
  await page.getByTestId('student-roll-input').fill(creds.rollNumber);
  await page.getByTestId('student-dob-input').fill(creds.dob);
  await page.getByTestId('student-login-submit').click();
  await expect(page).toHaveURL(/\/student\/portal$/);
}

export const skipIfMissing = (condition: boolean, message: string): void => {
  test.skip(condition, message);
};
