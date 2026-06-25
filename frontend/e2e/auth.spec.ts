import { expect, test } from '@playwright/test';
import { getStaffCreds, getStudentCreds, loginAsStaff, loginAsStudent, skipIfMissing } from './helpers';

test.describe('Auth smoke', () => {
  test('staff login with valid credentials lands on overview with sidebar', async ({ page }) => {
    const staff = getStaffCreds();
    skipIfMissing(!staff, 'Set E2E_STAFF_USERNAME and E2E_STAFF_PASSWORD to run staff auth tests.');

    await loginAsStaff(page, staff!);
    await expect(page.getByTestId('sidebar').first()).toBeVisible();
  });

  test('staff login with wrong password shows inline error and stays on login', async ({ page }) => {
    const staff = getStaffCreds();
    skipIfMissing(!staff, 'Set E2E_STAFF_USERNAME and E2E_STAFF_PASSWORD to run staff auth tests.');

    await page.goto('/login');
    await page.getByTestId('login-tab-staff').click();
    await page.getByTestId('staff-username-input').fill(staff!.username);
    await page.getByTestId('staff-password-input').fill('wrong-password-for-smoke-test');
    await page.getByTestId('staff-login-submit').click();

    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByTestId('auth-inline-error')).toBeVisible();
  });

  test('student login with valid credentials lands on student portal', async ({ page }) => {
    const student = getStudentCreds();
    skipIfMissing(!student, 'Set E2E_STUDENT_ROLL and E2E_STUDENT_DOB to run student auth tests.');

    await loginAsStudent(page, student!);
    await expect(page).toHaveURL(/\/student\/portal$/);
    await expect(page.getByRole('heading', { name: /student portal/i })).toBeVisible();
  });

  test('student submit button does not route back to staff login', async ({ page }) => {
    const student = getStudentCreds();
    skipIfMissing(!student, 'Set E2E_STUDENT_ROLL and E2E_STUDENT_DOB to run student auth tests.');

    await page.goto('/login');
    await page.getByTestId('login-tab-student').click();
    await page.getByTestId('student-roll-input').fill(student!.rollNumber);
    await page.getByTestId('student-dob-input').fill(student!.dob);
    await page.getByTestId('student-login-submit').click();

    await expect(page).toHaveURL(/\/student\/portal$/);
    await expect(page.getByTestId('staff-login-form')).toHaveCount(0);
  });

  test('logout redirects to login and back navigation does not restore session', async ({ page }) => {
    const staff = getStaffCreds();
    skipIfMissing(!staff, 'Set E2E_STAFF_USERNAME and E2E_STAFF_PASSWORD to run logout test.');

    await loginAsStaff(page, staff!);
    await page.getByTestId('sidebar-logout-button').first().click();

    await expect(page).toHaveURL(/\/login$/);
    await page.goBack();
    await expect(page).toHaveURL(/\/login$/);
  });
});
