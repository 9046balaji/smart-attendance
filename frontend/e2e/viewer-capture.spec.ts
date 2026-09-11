import { test } from '@playwright/test';
import { mkdirSync } from 'node:fs';

/**
 * Captures what the viewer role actually sees.
 *
 * The role audit found viewer renders every route without throwing, but every
 * API call returns 403 — so the pages are structurally fine and completely
 * empty. That is indistinguishable from "nothing loads" to a user, and it is a
 * backend permissions problem, not a rendering one.
 */
const SHOT = 'test-results/viewer';
mkdirSync(SHOT, { recursive: true });

test('capture viewer pages', async ({ page }) => {
  test.setTimeout(120_000);

  await page.goto('/login');
  await page.waitForLoadState('networkidle');
  await page.locator('input[type="text"], input[name="username"]').first().fill('viewer.cse');
  await page.locator('input[type="password"]').first().fill('Staff@2025');
  await page.locator('button[type="submit"]').first().click();
  await page.waitForURL(/overview/, { timeout: 20_000 });

  for (const route of ['/overview', '/students', '/analytics']) {
    await page.goto(route);
    await page.waitForTimeout(2500);
    await page.screenshot({ path: `${SHOT}/viewer${route.replace(/\//g, '_')}.png` });
  }
});
