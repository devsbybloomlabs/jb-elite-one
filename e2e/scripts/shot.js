// Screenshot helper for manual checks: node scripts/shot.js <path> <out.png> [width] [height] [effects] [theme] [user]
const { chromium } = require("playwright");
const WEB = process.env.E2E_WEB_URL || "http://localhost:3000";
const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";
(async () => {
  const [path = "/home", out = "shot.png", w = "412", h = "915", effects = "full", theme = "dark", user = "usr_admin"] = process.argv.slice(2);
  const r = await fetch(`${API}/auth/demo-login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: user }) });
  const t = (await r.json()).access_token;
  const { use } = require("../playwright.config.js");
  const browser = await chromium.launch(use.launchOptions || { channel: use.channel || "chrome" });
  const mobile = Number(w) < 700;
  const ctx = await browser.newContext({ viewport: { width: Number(w), height: Number(h) }, isMobile: mobile, hasTouch: mobile, deviceScaleFactor: 2 });
  await ctx.addInitScript(([tok, e, th]) => { localStorage.setItem("jb_token", tok); localStorage.setItem("jb_effects", e); localStorage.setItem("jb_theme", th); }, [t, effects, theme]);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => console.log("pageerror", e.message));
  page.on("console", (m) => m.type() === "error" && console.log("console", m.text()));
  await page.goto(`${WEB}${path}`);
  await page.waitForTimeout(3000);
  if (process.env.CLICK) { await page.locator(process.env.CLICK).first().click(); await page.waitForTimeout(800); }
  if (process.env.EVAL) console.log(await page.evaluate(process.env.EVAL));
  await page.screenshot({ path: out });
  await browser.close();
})();
