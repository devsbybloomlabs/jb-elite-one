// E2E suite for JB Elite One. Needs the backend and frontend running with DEMO_LOGIN=true.
// Override URLs with E2E_WEB_URL / E2E_API_URL when 3000/8001 are taken.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { defineConfig, devices } = require("@playwright/test");

// The suite asks for installed Google Chrome. Where it is missing, use E2E_CHROME_PATH or the newest Chrome for
// Testing / Chromium in Playwright's browser cache, so the suite still runs on that machine.
function fallbackBrowser() {
  if (process.env.E2E_CHROME_PATH) return process.env.E2E_CHROME_PATH;
  if (process.platform !== "darwin" || fs.existsSync("/Applications/Google Chrome.app")) return null;
  const cache = path.join(os.homedir(), "Library/Caches/ms-playwright");
  const dirs = fs.existsSync(cache) ? fs.readdirSync(cache).filter((d) => /^chromium-\d+$/.test(d)).sort((a, b) => b.split("-")[1] - a.split("-")[1]) : [];
  for (const d of dirs) {
    for (const app of ["chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
      "chrome-mac/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing", "chrome-mac/Chromium.app/Contents/MacOS/Chromium"]) {
      const exe = path.join(cache, d, app);
      if (fs.existsSync(exe)) return exe;
    }
  }
  return null;
}
const exe = fallbackBrowser();
// installed Google Chrome by default (no browser download needed), else the fallback above
const browser = exe ? { channel: undefined, launchOptions: { executablePath: exe } } : { channel: "chrome" };

module.exports = defineConfig({
  testDir: "./tests",
  timeout: 45_000,
  expect: { timeout: 8_000 },
  fullyParallel: false, // every test shares one dev database
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.E2E_WEB_URL || "http://localhost:3000",
    ...browser,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], ...browser }, grepInvert: /@mobile/ },
    { name: "mobile", use: { ...devices["Pixel 7"], ...browser }, grep: /@mobile/ },
  ],
});
