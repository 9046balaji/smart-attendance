import { test, expect } from '@playwright/test';
import { studentStatePath } from './auth-state';

/**
 * Characterisation tests for the student portal, written BEFORE the T7.3
 * sub-routing refactor.
 *
 * The refactor moves the portal's 11 sections from a `useState` value into the
 * URL. That is a behaviour change to a live surface, and the route audit only
 * proves a page is not blank — it would not notice that switching to
 * "Attendance Ledger" silently stopped working.
 *
 * The nav is enumerated from the DOM rather than from a hardcoded label list.
 * Two reasons: a hardcoded list is a second source of truth that goes stale,
 * and the portal genuinely has two disagreeing label sets already —
 * `SECTION_LABELS` in types.ts says "Dashboard Overview" and "Marks & Grade
 * Sheets", while the sidebar renders "Dashboard" and "Marks & Syllabus". Any
 * list written here would have to pick one and be wrong for the other.
 *
 * The session comes from e2e/auth.setup.ts. Logging in per test exhausted the
 * API's 30/minute sign-in budget and failed with a misleading "could not sign
 * in" — the same trap the staff specs hit.
 */

test.use({ storageState: studentStatePath() });

test.describe('student portal', () => {
  test('lands on the portal, not the staff shell', async ({ page }) => {
    await page.goto('/student/portal');
    await expect(page).toHaveURL(/\/student\/portal/);
    // The staff sidebar must never appear here — the portal has its own shell.
    await expect(page.getByTestId('sidebar')).toHaveCount(0);
  });

  test('every section renders its own content', async ({ page }) => {
    // This test navigates all eleven sections. The project-wide 10s per-test
    // budget is right for a single assertion and impossible for eleven
    // round-trips — it passed alone and timed out under full-suite load, which
    // surfaced as "Target page ... has been closed" rather than as a clear
    // timeout.
    test.setTimeout(180_000);

    await page.goto('/student/portal');
    await expect(page.locator('button[title]').first()).toBeVisible({ timeout: 30_000 });

    // Section buttons are the ones whose title equals their visible text. The
    // icon-only chrome buttons (Toggle Sidebar, Settings, …) have a title but
    // no text, so this cleanly separates navigation from chrome.
    const sections = await page.evaluate(() =>
      Array.from(document.querySelectorAll('button[title]'))
        .filter((b) => {
          const text = (b.textContent ?? '').trim();
          return text.length > 0 && text === b.getAttribute('title');
        })
        .map((b) => b.getAttribute('title') as string),
    );

    expect(sections.length, 'sidebar sections found').toBeGreaterThan(4);

    const broken: string[] = [];
    for (const label of sections) {
      await page.locator(`button[title="${label}"]`).first().click();

      // Deterministic wait, not a fixed sleep: since T7.3 each section is a
      // route, so the URL settling is a real signal that the section mounted.
      // A constant sleep passed alone and failed under full-suite load.
      await page.waitForURL(/\/student\/portal(\/|$)/, { timeout: 20_000 });

      // expect.poll retries, so a slow section is waited for rather than failed.
      let chars = 0;
      try {
        await expect
          .poll(
            async () => {
              chars = await page.evaluate(() => {
                const main = document.querySelector('main') ?? document.body;
                return (main.textContent ?? '').trim().length;
              });
              return chars;
            },
            { timeout: 15_000 },
          )
          .toBeGreaterThan(120);
      } catch {
        broken.push(`${label}: rendered ${chars} chars`);
      }
    }

    expect(broken, 'sections that rendered nothing').toEqual([]);
  });

  // ---- T7.3: the behaviour the refactor exists to deliver ----

  test('selecting a section puts it in the URL', async ({ page }) => {
    await page.goto('/student/portal');
    await expect(page.locator('button[title]').first()).toBeVisible({ timeout: 30_000 });

    await page.locator('button[title="Attendance Ledger"]').first().click();
    await expect(page).toHaveURL(/\/student\/portal\/attendance/);
  });

  test('a section is deep-linkable and survives a reload', async ({ page }) => {
    await page.goto('/student/portal/fees');
    await expect(page.locator('button[title]').first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/fees/i).first()).toBeVisible();

    // The point of the refactor: reload lands on the same section, not overview.
    await page.reload();
    await expect(page).toHaveURL(/\/student\/portal\/fees/);
    await expect(page.getByText(/fees/i).first()).toBeVisible({ timeout: 20_000 });
  });

  test('browser Back moves between sections', async ({ page }) => {
    await page.goto('/student/portal');
    await expect(page.locator('button[title]').first()).toBeVisible({ timeout: 30_000 });

    // Discover two real sections rather than hardcoding labels: the sidebar's
    // wording differs from SECTION_LABELS, so any literal here would rot.
    const labels = await page.evaluate(() =>
      Array.from(document.querySelectorAll('button[title]'))
        .filter((b) => {
          const text = (b.textContent ?? '').trim();
          return text.length > 0 && text === b.getAttribute('title');
        })
        .map((b) => b.getAttribute('title') as string),
    );
    expect(labels.length).toBeGreaterThan(2);

    await page.locator(`button[title="${labels[1]}"]`).first().click();
    const first = new URL(page.url()).pathname;
    expect(first, 'first section is addressable').not.toBe('/student/portal');

    await page.locator(`button[title="${labels[2]}"]`).first().click();
    await expect(page).not.toHaveURL(new RegExp(`${first.split('/').pop()}$`));

    await page.goBack();
    await expect(page).toHaveURL(new RegExp(`${first.split('/').pop()}$`));
  });

  test('an unknown section falls back to the overview instead of blanking', async ({ page }) => {
    await page.goto('/student/portal/not-a-real-section');
    await expect(page.locator('button[title]').first()).toBeVisible({ timeout: 30_000 });

    const chars = await page.evaluate(() => {
      const main = document.querySelector('main') ?? document.body;
      return (main.textContent ?? '').trim().length;
    });
    expect(chars, 'unknown section still renders the overview').toBeGreaterThan(120);
  });
});
