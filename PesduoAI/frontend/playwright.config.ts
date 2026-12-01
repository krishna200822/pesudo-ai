import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  timeout: 90_000,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.PESDUO_TEST_URL ?? 'http://127.0.0.1:8000',
    channel: process.env.PESDUO_BROWSER ?? 'chrome',
    viewport: { width: 1440, height: 1000 },
    acceptDownloads: true,
  },
});
