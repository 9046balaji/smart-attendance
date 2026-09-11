import { test, expect, type Page } from '@playwright/test';

/**
 * Visual smoke test for the design-system migration.
 *
 * Every automated gate so far — typecheck, lint, build, style presence, data
 * and handler verifiers — passed while `size-icon-*` emitted no CSS and
 * Devices rendered a half-migrated page. Those are invisible to static checks
 * by definition. This spec renders the real thing and captures it.
 *
 * Requires demo mode so the pages have data with no backend:
 *   VITE_DEMO_MODE=1 npx playwright test visual-smoke --project=chromium
 */

const SHOT_DIR = 'test-results/visual';

/** Waits for the app shell rather than an arbitrary timeout. */
async function waitForShell(page: Page): Promise<void> {
  await page.waitForSelector('[data-testid="sidebar"]', { timeout: 15_000 });
  // Let count-up animations and the entrance stagger settle before capture.
  await page.waitForTimeout(1200);
}

async function loginAsAdmin(page: Page): Promise<void> {
  await page.goto('/login');
  await page.waitForLoadState('networkidle');

  // The login form's field names vary; target by type to stay resilient.
  const user = page.locator('input[type="text"], input[name="username"]').first();
  const pass = page.locator('input[type="password"]').first();

  await user.fill('admin');
  await pass.fill('admin123');
  await page.locator('button[type="submit"]').first().click();

  await page.waitForURL(/overview|dashboard/, { timeout: 15_000 });
}

test.describe('design system visual smoke', () => {
  test.beforeEach(async ({ page }) => {
    page.on('pageerror', (error) => {
      console.log(`[pageerror] ${error.message}`);
    });
    page.on('console', (message) => {
      if (message.type() === 'error') console.log(`[console.error] ${message.text()}`);
    });
  });

  test('login page renders', async ({ page }) => {
    await page.goto('/login');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: `${SHOT_DIR}/01-login.png`, fullPage: true });
    await expect(page.locator('input[type="password"]')).toBeVisible();
  });

  test('captures the migrated pages', async ({ page }) => {
    // Four route changes plus a WebGL mount — the config's 10s global timeout
    // is sized for single-action specs.
    test.setTimeout(90_000);
    await loginAsAdmin(page);
    await waitForShell(page);
    await page.screenshot({ path: `${SHOT_DIR}/02-overview.png`, fullPage: false });

    // Pilot migration — StatStrip, MetricCard, StateBlock, DetailPanel.
    await page.goto('/grievances');
    await waitForShell(page);
    await page.screenshot({ path: `${SHOT_DIR}/03-grievances.png`, fullPage: false });

    // Phase 6 — fleet cluster or its fallback.
    await page.goto('/devices');
    await waitForShell(page);
    await page.waitForTimeout(2500); // WebGL scene needs a beat to mount
    await page.screenshot({ path: `${SHOT_DIR}/04-devices.png`, fullPage: false });

    // An unmigrated page, for comparison.
    await page.goto('/students');
    await waitForShell(page);
    await page.screenshot({ path: `${SHOT_DIR}/05-students.png`, fullPage: false });

    // T6.3 — the classroom occupancy scene lives inside the session roster
    // drawer, so the page has to be opened and a session selected.
    await page.goto('/sessions');
    await waitForShell(page);
    // The drawer opens by clicking a session *card*, not a named button.
    // Scope to the main region — a bare text selector matches the sidebar's
    // "Scan Attendance" link and navigates away instead.
    const sessionCard = page.locator('main').getByText('GENERAL').first();
    if (await sessionCard.isVisible().catch(() => false)) {
      await sessionCard.click();
      await page.waitForTimeout(3000); // chunk fetch + scene mount + seat rise
      await expect(page).toHaveURL(/sessions/); // must not have navigated away
    }
    await page.screenshot({ path: `${SHOT_DIR}/08-sessions.png`, fullPage: false });
  });

  test('command palette opens', async ({ page }) => {
    await loginAsAdmin(page);
    await waitForShell(page);
    await page.keyboard.press('Control+k');
    await page.waitForTimeout(600);
    await page.screenshot({ path: `${SHOT_DIR}/06-palette.png` });
    await expect(page.getByRole('dialog', { name: 'Command palette' })).toBeVisible();
  });

  test('light theme renders', async ({ page }) => {
    test.setTimeout(60_000);

    // Must be seeded BEFORE the app boots. Setting the class in `evaluate`
    // and then calling goto() reloads the document, and main.tsx re-applies
    // the persisted theme — which is why the first version of this test
    // produced a dark screenshot and looked like light mode was broken.
    await page.addInitScript(() => {
      window.localStorage.setItem(
        'ui-storage',
        JSON.stringify({ state: { theme: 'light', sidebarCollapsed: false, density: 'comfortable' }, version: 0 })
      );
    });

    await loginAsAdmin(page);
    await page.goto('/grievances');
    await waitForShell(page);

    // Assert the theme actually took, rather than trusting the screenshot.
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');

    await page.screenshot({ path: `${SHOT_DIR}/07-grievances-light.png`, fullPage: false });
  });
});
