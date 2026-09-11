import { test } from '@playwright/test';

/**
 * Lists the exact endpoints that reject the viewer role.
 *
 * The role audit reported "403" per route but not which request failed, which
 * is the only detail that identifies the endpoint to fix. This records the
 * failing URLs on the six pages viewer is actually granted by ROLE_PAGES.
 */

const VIEWER_PAGES = [
  '/overview',
  '/attendance',
  '/summary',
  '/analytics',
  '/student-analytics',
  '/student-reports',
];

test('list endpoints that 403 for viewer', async ({ page }) => {
  test.setTimeout(180_000);

  const failures = new Map<string, Set<string>>();

  page.on('response', (response) => {
    if (response.status() !== 403) return;
    const url = new URL(response.url()).pathname;
    const bucket = failures.get(url) ?? new Set<string>();
    bucket.add(page.url().replace(/^https?:\/\/[^/]+/, ''));
    failures.set(url, bucket);
  });

  await page.goto('/login');
  await page.waitForLoadState('networkidle');
  await page.locator('input[type="text"], input[name="username"]').first().fill('viewer.cse');
  await page.locator('input[type="password"]').first().fill('Staff@2025');
  await page.locator('button[type="submit"]').first().click();
  await page.waitForURL(/overview/, { timeout: 20_000 });

  for (const route of VIEWER_PAGES) {
    await page.goto(route);
    await page.waitForTimeout(2500);
  }

  console.log('\n=== ENDPOINTS RETURNING 403 FOR viewer ===');
  if (failures.size === 0) {
    console.log('  none — viewer can load every endpoint its pages request');
  }
  for (const [endpoint, pages] of [...failures.entries()].sort()) {
    console.log(`  ${endpoint}`);
    console.log(`      used by: ${[...pages].join(', ')}`);
  }
});
