import { defineConfig } from "@playwright/test";

const realBackend = Boolean(process.env.V1_BROWSER_CHECK);
const port = realBackend ? 5187 : 5178;
const url = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "tests/e2e",
  use: {
    baseURL: url,
    channel: process.env.BROWSER_CHANNEL,
  },
  webServer: {
    command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort${realBackend ? " --bypass-lock" : ""}`,
    url,
    reuseExistingServer: !realBackend && !process.env.CI,
  },
});
