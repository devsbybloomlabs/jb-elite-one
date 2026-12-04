// Store screenshot set from the Expo web build (MOB-02). Run from repo e2e/ so Playwright resolves:
//   cd e2e && MOBILE_URL=http://localhost:3015 API_URL=http://localhost:8011 node ../mobile/store/screenshots.mjs
// Writes mobile/store/screenshots/<size>-<screen>.png at 6.7" iPhone and Play phone sizes.
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Playwright is resolved from the current directory (run it from e2e/)
const { chromium } = createRequire(join(process.cwd(), "noop.js"))("@playwright/test");
const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "screenshots");
mkdirSync(out, { recursive: true });
const WEB = process.env.MOBILE_URL || "http://localhost:3015";
const API = (process.env.API_URL || "http://localhost:8011") + "/api";
const SIZES = { "iphone-6.7": { width: 430, height: 932, scale: 3 }, "android-phone": { width: 412, height: 915, scale: 2.625 } };
const SCREENS = [["today", "/"], ["visits", "/visits"], ["jobs", "/jobs"], ["approvals", "/approvals"], ["expenses", "/expenses"], ["settings", "/settings"]];

const browser = await chromium.launch({ channel: "chrome" });
const token = async (userId) => (await (await fetch(`${API}/auth/demo-login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user_id: userId }) })).json()).access_token;
const users = { default: await token("usr_rep_ph"), jobs: await token("usr_fse_ph") };
for (const [size, v] of Object.entries(SIZES)) {
  for (const [name, path] of SCREENS) {
    const ctx = await browser.newContext({ viewport: { width: v.width, height: v.height }, deviceScaleFactor: v.scale });
    const t = name === "jobs" ? users.jobs : users.default;
    await ctx.addInitScript((tok) => window.sessionStorage.setItem("jb_mobile_token", tok), t);
    const page = await ctx.newPage();
    await page.goto(WEB + path);
    await page.waitForTimeout(2500);
    await page.screenshot({ path: join(out, `${size}-${name}.png`) });
    await ctx.close();
  }
}
await browser.close();
console.log("screenshots in", out);
