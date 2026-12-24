import { defineConfig } from '@playwright/test'

// Browser tests of a RUNNING stack. They create users and devices, so use a disposable one.
// WEB_URL, INITIAL_ADMIN_USERNAME, INITIAL_ADMIN_PASSWORD and DEMO_VIEWER_PASSWORD come from the environment.
export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.e2e.ts',
  outputDir: 'test-results',
  timeout: 30_000,
  workers: 3,
  fullyParallel: true,
  reporter: 'list',
  use: {
    baseURL: process.env.WEB_URL ?? 'http://127.0.0.1:3000',
    // The installed Microsoft Edge is used by default, so no browser has to be downloaded.
    channel: process.env.PW_CHANNEL ?? 'msedge',
    locale: 'uk-UA',
    timezoneId: 'Europe/Kyiv',
    viewport: { width: 1440, height: 900 },
  },
})
