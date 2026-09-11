import { test, expect } from '@playwright/test';
import { statePath } from './auth-state';

/**
 * T7.5 — Control Tower.
 *
 * Asserts both directions, for the same reason as the read-only skin: a block
 * gated on `role === 'superadmin'` that actually rendered for everyone would
 * still pass a superadmin-only test.
 *
 * Sessions come from e2e/auth.setup.ts — see the note there on the login rate
 * limit.
 */

test.describe('T7.5 Control Tower — superadmin', () => {
  test.use({ storageState: statePath('superadmin') });

  test('superadmin sees governance metrics on landing', async ({ page }) => {
    await page.goto('/overview');
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });

    // The tower renders once /auth/users, /api/v1/audit and /api/v1/devices
    // resolve, so wait on the element rather than a fixed sleep.
    const tower = page.getByRole('region', { name: /control tower/i });
    await expect(tower).toBeVisible({ timeout: 30_000 });

    await expect(tower.getByText(/accounts/i).first()).toBeVisible();
    await expect(tower.getByText(/audit events/i).first()).toBeVisible();

    // A real number, not the "—" of a failed fetch.
    await expect(tower.locator('text=/^\\d+$/').first()).toBeVisible({ timeout: 15_000 });

    // And it must link to the pages that act on them.
    await expect(tower.getByRole('link', { name: /manage users/i })).toBeVisible();
    await expect(tower.getByRole('link', { name: /audit trail/i })).toBeVisible();
  });
});

test.describe('T7.5 Control Tower — non-superadmin', () => {
  test.use({ storageState: statePath('admin') });

  test('a non-superadmin does not see it', async ({ page }) => {
    await page.goto('/overview');
    await expect(page.getByTestId('sidebar').first()).toBeVisible({ timeout: 30_000 });
    // NOT `networkidle`: the app holds an open WebSocket for realtime updates,
    // so the network never goes idle and the wait burns the whole test budget.
    // Waiting for the page heading is both faster and a truer signal that the
    // route has actually rendered — which is what makes "absent" meaningful.
    await expect(page.locator('main h1, main h2').first()).toBeVisible({ timeout: 20_000 });

    await expect(page.getByRole('region', { name: /control tower/i })).toHaveCount(0);
  });
});
