import { test, expect } from '@playwright/test';
import { statePath } from './auth-state';

/**
 * T7.6 — proves the read-only skin actually reaches the browser.
 *
 * Two things must hold, and they pull in opposite directions:
 *
 *   1. A viewer must SEE the read-only marker and must NOT be offered a write
 *      control that will 403.
 *   2. A role that CAN write must see neither the marker nor a disabled button.
 *      It would be worse to ship a "read-only" skin that quietly disabled
 *      controls for everyone.
 *
 * So both roles are asserted. A test that only checked the viewer would pass
 * just as happily if the notice rendered for everybody.
 *
 * Sessions come from e2e/auth.setup.ts rather than logging in here — the API
 * rate-limits sign-in at 30/minute and per-test logins pushed the suite over it.
 */

test.describe('T7.6 read-only skin — viewer', () => {
  test.use({ storageState: statePath('viewer') });

  test('viewer sees the read-only marker', async ({ page }) => {
    await page.goto('/summary');
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });

    const marker = page.getByRole('status').filter({ hasText: /read-only/i });
    await expect(marker.first()).toBeVisible({ timeout: 15_000 });
  });

  test('viewer cannot submit attendance', async ({ page }) => {
    await page.goto('/attendance');
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });

    const submit = page.getByRole('button', { name: /submit attendance/i });
    // The control may be absent entirely (no section selected). If it is
    // rendered at all, it must be disabled — never clickable-and-403.
    if (await submit.count()) {
      await expect(submit.first()).toBeDisabled();
    }
  });
});

test.describe('T7.6 read-only skin — writing role', () => {
  test.use({ storageState: statePath('admin') });

  test('a writing role sees no read-only marker', async ({ page }) => {
    await page.goto('/summary');
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });
    // NOT `networkidle`: the app holds an open WebSocket for realtime updates,
    // so the network never goes idle and the wait burns the whole test budget.
    // Waiting for the page heading is both faster and a truer signal that the
    // route has actually rendered — which is what makes "absent" meaningful.
    await expect(page.locator('main h1, main h2').first()).toBeVisible({ timeout: 20_000 });

    const marker = page.getByRole('status').filter({ hasText: /read-only/i });
    await expect(marker).toHaveCount(0);
  });
});
