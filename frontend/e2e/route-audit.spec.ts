import { test, expect, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';

/**
 * Visits every route a superadmin can reach and reports whether the page
 * actually rendered content — not merely whether the request returned 200.
 *
 * A blank page with a healthy network log means the failure is in React, not
 * the server: a render throw, a suspended boundary that never resolves, or an
 * unmounted outlet. This spec captures the DOM signal (text length, node
 * count), any page errors, and a screenshot for each route.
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

const SHOT_DIR = 'test-results/routes';
mkdirSync(SHOT_DIR, { recursive: true });

async function loginAsAdmin(page: Page): Promise<void> {
  await page.goto('/login');
  await page.waitForLoadState('networkidle');
  await page.locator('input[type="text"], input[name="username"]').first().fill('admin');
  await page.locator('input[type="password"]').first().fill('admin123');
  await page.locator('button[type="submit"]').first().click();
  await page.waitForURL(/overview|dashboard/, { timeout: 20_000 });
}

test('every route renders content', async ({ page }) => {
  test.setTimeout(600_000);

  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(`${error.name}: ${error.message}`));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(`console: ${message.text().slice(0, 200)}`);
  });

  await loginAsAdmin(page);

  const results: Array<{
    route: string;
    chars: number;
    nodes: number;
    blank: boolean;
    shellAlive: boolean;
    errored: boolean;
    errors: string[];
  }> = [];

  for (const route of ROUTES) {
    errors.length = 0;
    await page.goto(route);

    // Give lazy chunks, queries and animations a fair chance.
    await page.waitForTimeout(2500);

    const measured = await page.evaluate(() => {
      // Measure the routed content area, not the shell — the sidebar and
      // header render regardless and would mask an empty page.
      const main = document.querySelector('main');
      const shellAlive = Boolean(document.querySelector('[data-testid="sidebar"]'));
      const errored = Boolean(document.querySelector('[role="alert"]'));
      if (!main) return { chars: 0, nodes: 0, shellAlive, errored };
      return {
        chars: (main.innerText ?? '').trim().length,
        nodes: main.querySelectorAll('*').length,
        shellAlive,
        errored,
      };
    });

    // Recorded, not asserted here — failing fast would skip the screenshot
    // and throw away the evidence for every route after this one.

    // The shell (header + scroll container) alone is roughly 200 nodes; a real
    // page is far more. Low text with low nodes means nothing rendered.
    const blank = measured.chars < 120 || measured.nodes < 60;

    results.push({
      route,
      chars: measured.chars,
      nodes: measured.nodes,
      blank,
      shellAlive: measured.shellAlive,
      errored: measured.errored,
      errors: [...new Set(errors)].slice(0, 3),
    });

    await page.screenshot({
      path: `${SHOT_DIR}/${route.replace(/\//g, '_') || 'root'}.png`,
    });
  }

  const blankRoutes = results.filter((r) => r.blank);
  const shellDead = results.filter((r) => !r.shellAlive);
  const erroredButContained = results.filter((r) => r.errored && r.shellAlive);

  console.log('\n=== ROUTE AUDIT ===');
  for (const r of results) {
    const flag = !r.shellAlive ? 'DEAD ' : r.blank ? 'BLANK' : r.errored ? 'ERR  ' : ' ok  ';
    console.log(
      `${flag} ${r.route.padEnd(24)} chars=${String(r.chars).padStart(6)} nodes=${String(r.nodes).padStart(5)}`
    );
    for (const e of r.errors) console.log(`        ! ${e}`);
  }

  console.log(`\nblank:            ${blankRoutes.length}/${results.length}`);
  console.log(`shell destroyed:  ${shellDead.length}/${results.length}`);
  console.log(`errored, but shell survived (recoverable): ${erroredButContained.length}`);
  if (shellDead.length > 0) console.log('DEAD: ' + shellDead.map((b) => b.route).join(', '));
  if (blankRoutes.length > 0) console.log('BLANK: ' + blankRoutes.map((b) => b.route).join(', '));

  // Losing the shell is the outage: no sidebar means no way out of the failure.
  expect(shellDead.map((b) => b.route), 'routes that destroyed the app shell').toEqual([]);
  expect(blankRoutes.map((b) => b.route), 'routes that rendered nothing').toEqual([]);
});
