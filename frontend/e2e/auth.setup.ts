import { test as setup, expect } from '@playwright/test';
import fs from 'node:fs';
import { ACCOUNTS, STATE_DIR, STUDENT, statePath, studentStatePath, type AccountName } from './auth-state';

/**
 * Signs in once per role and saves the session, so the rest of the suite does
 * not have to.
 *
 * Why this exists
 * ---------------
 * Every spec used to log in inside every test. The full suite therefore made
 * 20-30 sign-in requests within a couple of minutes, and the API rate-limits
 * `/auth/token` at `RATE_LIMIT_LOGIN = "30/minute"`. Past that threshold the
 * endpoint returns 429, the login page never navigates away, and the test fails
 * with a misleading "could not sign in" — the same symptom as a genuine auth
 * bug, which is what made it so easy to misread.
 *
 * Confirmed by hammering the endpoint directly: 40 rapid logins returned
 * 25 × 200 followed by 15 × 429.
 *
 * The rate limit is correct and should stay. Tests reusing a session is the
 * standard fix, and it makes the suite faster as a side effect: four logins
 * total instead of one per test.
 */

// Constants live in auth-state.ts because Playwright refuses to let a spec
// import a test file, and the specs need `statePath`.

for (const [name, creds] of Object.entries(ACCOUNTS) as [AccountName, { username: string; password: string }][]) {
  setup(`authenticate as ${name}`, async ({ page }) => {
    fs.mkdirSync(STATE_DIR, { recursive: true });

    await page.goto('/login');
    await page.locator('input[type="text"], input[name="username"]').first().fill(creds.username);
    await page.locator('input[type="password"]').first().fill(creds.password);
    await page.locator('button[type="submit"]').first().click();

    // Fail here, loudly, rather than letting every downstream spec fail with a
    // confusing symptom.
    await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 30_000 });
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });

    await page.context().storageState({ path: statePath(name) });
  });
}

setup('authenticate as student', async ({ page }) => {
  fs.mkdirSync(STATE_DIR, { recursive: true });

  await page.goto('/login');
  await page.getByRole('button', { name: /student login/i }).first().click();
  await page.getByPlaceholder('22CS1A0541').fill(STUDENT.roll);
  // The date-of-birth field defaults to three dropdowns; the free-text mode is
  // a single stable target.
  await page.getByRole('button', { name: /Type DD\/MM\/YYYY/i }).click();
  await page.getByPlaceholder(/DD\/MM\/YYYY/i).fill(STUDENT.dob);
  await page.locator('button[type="submit"]').first().click();

  await page.waitForURL(/\/student\/portal/, { timeout: 30_000 });
  await page.context().storageState({ path: studentStatePath() });
});
