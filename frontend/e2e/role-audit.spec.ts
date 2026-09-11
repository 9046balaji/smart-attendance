import { test, expect, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';

/**
 * Renders every route for EVERY role.
 *
 * The first audit only signed in as superadmin and passed, while pages were
 * still reported blank — because a page can render fine for one role and throw
 * for another: different permissions return different payload shapes, and the
 * shapes are what break rendering (see the FacultyWorkload `subjects` bug,
 * where the API returned objects instead of strings).
 */

const ROUTES = [
  '/overview', '/attendance', '/sessions', '/section-attendance', '/override',
  '/students', '/student-hierarchy', '/timetable', '/summary', '/devices',
  '/compliance', '/leave-od', '/notifications', '/analytics',
  '/student-analytics', '/student-reports', '/mooc', '/mark-appeal',
  '/timetable-author', '/faculty-workload', '/placement-sync', '/hostel-sync',
  '/archival', '/curriculum', '/sabbatical', '/exam-console', '/grievances',
  '/library-gating', '/campus-config', '/users', '/audit', '/agents',
];

const ACCOUNTS = [
  { label: 'superadmin', username: 'admin', password: 'admin123' },
  { label: 'hod-cse', username: 'hod.cse', password: 'Staff@2025' },
  { label: 'faculty-cse', username: 'fac.cse1', password: 'Staff@2025' },
  { label: 'viewer-cse', username: 'viewer.cse', password: 'Staff@2025' },
];

const SHOT_DIR = 'test-results/roles';
mkdirSync(SHOT_DIR, { recursive: true });

async function login(page: Page, username: string, password: string): Promise<boolean> {
  await page.goto('/login');
  await page.waitForLoadState('networkidle');
  await page.locator('input[type="text"], input[name="username"]').first().fill(username);
  await page.locator('input[type="password"]').first().fill(password);
  await page.locator('button[type="submit"]').first().click();
  try {
    await page.waitForURL(/overview|dashboard|portal/, { timeout: 20_000 });
    return true;
  } catch {
    return false;
  }
}

for (const account of ACCOUNTS) {
  test(`all routes render for ${account.label}`, async ({ page }) => {
    test.setTimeout(600_000);

    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(`${e.name}: ${e.message}`));
    page.on('console', (m) => {
      if (m.type() === 'error' && !m.text().includes('WebSocket')) {
        errors.push(`console: ${m.text().slice(0, 180)}`);
      }
    });

    const signedIn = await login(page, account.username, account.password);
    expect(signedIn, `${account.label}: could not sign in`).toBe(true);

    const broken: string[] = [];
    const dead: string[] = [];
    const seenErrors = new Map<string, string>();

    for (const route of ROUTES) {
      errors.length = 0;
      await page.goto(route);
      await page.waitForTimeout(1800);

      const m = await page.evaluate(() => {
        const main = document.querySelector('main');
        return {
          chars: main ? (main.innerText ?? '').trim().length : 0,
          nodes: main ? main.querySelectorAll('*').length : 0,
          shell: Boolean(document.querySelector('[data-testid="sidebar"]')),
          // A role that cannot access a page is redirected — that is correct
          // behaviour, not a blank render.
          path: window.location.pathname,
        };
      });

      const redirected = m.path !== route;
      const blank = !redirected && (m.chars < 120 || m.nodes < 60);

      if (!m.shell) dead.push(route);
      if (blank) {
        broken.push(route);
        await page.screenshot({ path: `${SHOT_DIR}/${account.label}${route.replace(/\//g, '_')}.png` });
      }
      if (errors.length > 0) seenErrors.set(route, errors[0]);
    }

    console.log(`\n=== ${account.label} ===`);
    console.log(`blank: ${broken.length}/${ROUTES.length}  shell-destroyed: ${dead.length}`);
    if (broken.length) console.log('BLANK: ' + broken.join(', '));
    if (dead.length) console.log('DEAD: ' + dead.join(', '));
    for (const [route, error] of seenErrors) console.log(`  ! ${route}: ${error}`);

    expect(dead, `${account.label}: routes that destroyed the shell`).toEqual([]);
    expect(broken, `${account.label}: routes that rendered nothing`).toEqual([]);
  });
}
