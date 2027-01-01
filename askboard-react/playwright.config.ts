/**
 * End-to-end tests (plan 00, 7.3 item 14), on a desktop window and a 390 px phone.
 *
 * Needs the API stack running (docker compose up in ../askboard-server, migrated and seeded with
 * `python -m app.cli seed`) and Mailpit on :8025. Vite is started here when it isn't already running.
 *
 * Tests run one at a time: the app allows one signed-in device per account, so two tests signing in
 * as the same person at once would sign each other out.
 *
 * Browser: `npx playwright install chromium`, or point PW_CHROMIUM_PATH at a Chromium you already have.
 */
import { defineConfig, devices } from '@playwright/test';

const executablePath = process.env.PW_CHROMIUM_PATH;

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [['list']],
  use: {
    trace: 'retain-on-failure',
    launchOptions: executablePath ? { executablePath } : {}
  },
  webServer: [
    { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true, timeout: 60_000 },
    // The embed specs' stand-in for a customer's site, on :4100 and :4200 (dev/embed-host.mjs).
    { command: 'npm run embed:host', url: 'http://localhost:4100/health', reuseExistingServer: true, timeout: 30_000 }
  ],
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    { name: 'phone', use: { ...devices['Pixel 7'], viewport: { width: 390, height: 844 } } }
  ]
});
