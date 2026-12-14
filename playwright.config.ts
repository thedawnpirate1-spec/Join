import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:8766';
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.pw.ts',
  workers: 1,
  use: { baseURL, trace: 'retain-on-failure' },
  webServer: {
    command: 'python e2e/server.py',
    url: baseURL + '/api/join/auth/session/',
    reuseExistingServer: false,
  },
});
