import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "tests",
  use: {
    baseURL: process.env.SCRAPEIT_WEB_URL || "http://127.0.0.1:3000",
    channel: process.env.SCRAPEIT_BROWSER_CHANNEL || undefined,
    trace: "retain-on-failure",
  },
});
