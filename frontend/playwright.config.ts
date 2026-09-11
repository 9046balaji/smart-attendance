import { defineConfig, devices } from '@playwright/test';
import process from 'node:process';

export default defineConfig({
  testDir: './e2e',
  testIgnore: '**/backup/**',
  // 10s was the original budget and it is the root cause of a whole class of
  // "flaky" failures in this suite: specs passed when run alone and failed in a
  // full run, because a page here makes several API calls and the backend is
  // slower once the suite has been hammering it for minutes. The symptom was
  // misleading too — an exceeded budget surfaces as
  // "Target page, context or browser has been closed", which reads like a
  // crash rather than a timeout.
  //
  // Raised to a realistic ceiling. This does not slow passing tests down; it
  // only changes how long a genuinely stuck one waits before failing.
  timeout: 60_000,
  expect: {
    timeout: 15_000,
  },
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? 'http://localhost:5173',
    trace: 'on-first-retry',
  },
  projects: [
    // Signs in once per role and saves storage state. Without this, every test
    // logging in separately pushed the suite past the API's
    // RATE_LIMIT_LOGIN = "30/minute" and later tests failed with a misleading
    // "could not sign in". See e2e/auth.setup.ts.
    {
      name: 'setup',
      testMatch: /auth\.setup\.ts/,
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
      dependencies: ['setup'],
    },
  ],
  webServer: {
    command: 'npm run dev',
    port: 5173,
    reuseExistingServer: true,
  },
});
