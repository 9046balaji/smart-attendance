import { expect, test } from '@playwright/test';
import { getStaffCreds, loginAsStaff, skipIfMissing } from './helpers';

test.describe('Sessions smoke', () => {
  test('staff can create and end a session from sessions page', async ({ page }) => {
    const staff = getStaffCreds();
    skipIfMissing(!staff, 'Set E2E_STAFF_USERNAME and E2E_STAFF_PASSWORD to run sessions smoke test.');

    await loginAsStaff(page, staff!);
    await page.goto('/sessions');
    await expect(page.getByTestId('sessions-page')).toBeVisible();

    const uniqueSuffix = Date.now().toString().slice(-6);
    const roomId = `E2E-${uniqueSuffix}`;
    const classId = `E2E-CLASS-${uniqueSuffix}`;
    const subjectName = `E2E Subject ${uniqueSuffix}`;

    await page.getByTestId('session-room-input').fill(roomId);
    await page.getByTestId('session-class-input').fill(classId);
    await page.getByTestId('session-subject-input').fill(subjectName);
    await page.getByTestId('session-start-button').click();

    const createdCard = page.getByTestId('session-card').filter({
      has: page.getByRole('heading', { name: subjectName }),
    });

    await expect(createdCard).toBeVisible();

    await createdCard.getByTestId('session-end-button').click();

    await page.getByTestId('sessions-filter-active').click();
    await expect(page.getByRole('heading', { name: subjectName })).toHaveCount(0);
  });
});
