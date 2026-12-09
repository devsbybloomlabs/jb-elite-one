// P21 H1 glass spike: scroll frame rate with Glass Surface on the bars, at 1x and 4x CPU (Chrome DevTools throttling).
// Go if scrolling holds 55 fps or more on desktop and 45 fps or more at 4x on Full; otherwise refraction stays on the
// two bars only. Run with both servers up:
//   E2E_WEB_URL=http://localhost:3031 E2E_API_URL=http://localhost:8031 node scripts/glass-spike.js
const { chromium } = require("playwright");

const WEB = process.env.E2E_WEB_URL || "http://localhost:3000";
const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";

async function token() {
  const r = await fetch(`${API}/auth/demo-login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ user_id: "usr_admin" }) });
  return (await r.json()).access_token;
}

// scroll the page in steps for `ms`, one step per frame; frames per second from rAF timestamps
const measure = (ms) => new Promise((done) => {
  const times = [];
  let dir = 1;
  const start = performance.now();
  const step = (t) => {
    times.push(t);
    const max = document.documentElement.scrollHeight - innerHeight;
    if (window.scrollY >= max - 10) dir = -1; else if (window.scrollY <= 0) dir = 1;
    window.scrollBy(0, 14 * dir);
    if (t - start < ms) requestAnimationFrame(step);
    else {
      const gaps = times.slice(1).map((x, i) => x - times[i]).sort((a, b) => a - b);
      done({ fps: Math.round(((times.length - 1) / ((times.at(-1) - times[0]) / 1000)) * 10) / 10,
             p95ms: Math.round(gaps[Math.floor(gaps.length * 0.95)] * 10) / 10, scrollable: max });
    }
  };
  requestAnimationFrame(step);
});

async function run(browser, t, { name, viewport, mobile, level, cpu, sheet }) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: mobile ? 2.6 : 1, isMobile: !!mobile, hasTouch: !!mobile });
  await ctx.addInitScript(([tok, lvl]) => { localStorage.setItem("jb_token", tok); localStorage.setItem("jb_effects", lvl); localStorage.setItem("jb_effects_probe", "full"); }, [t, level]);
  const page = await ctx.newPage();
  await page.goto(`${WEB}/home`);
  await page.waitForSelector("main", { timeout: 30000 });
  await page.waitForTimeout(2500);  // feed and fonts settle
  if (sheet) { await page.getByTestId("tab-me").click(); await page.waitForTimeout(600); }
  const refract = await page.locator('[data-glass="refract"]').count();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: cpu });
  await page.evaluate(measure, 600);   // warm up
  const r = await page.evaluate(sheet ? (ms) => new Promise((done) => {
    // with a sheet open the page is locked: scroll the sheet's own content instead
    const box = document.querySelector('[data-testid="me-sheet"]');
    const times = []; let dir = 1; const start = performance.now();
    const step = (t) => { times.push(t); if (box) { const max = box.scrollHeight - box.clientHeight; if (box.scrollTop >= max - 4) dir = -1; else if (box.scrollTop <= 0) dir = 1; box.scrollTop += 10 * dir; }
      if (t - start < ms) requestAnimationFrame(step); else done({ fps: Math.round(((times.length - 1) / ((times.at(-1) - times[0]) / 1000)) * 10) / 10, scrollable: box ? box.scrollHeight - box.clientHeight : 0 }); };
    requestAnimationFrame(step);
  }) : measure, 3000);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 1 });
  await ctx.close();
  return { name, level, cpu: `${cpu}x`, refractingSurfaces: refract, ...r };
}

(async () => {
  const { use } = require("../playwright.config.js");  // installed Chrome, or the fallback the suite uses
  const browser = await chromium.launch(use.launchOptions || { channel: use.channel || "chrome" });
  const t = await token();
  const phone = { width: 412, height: 915 };
  const tablet = { width: 900, height: 1100 };
  const desktop = { width: 1440, height: 900 };
  const out = [];
  for (const level of ["full", "light", "off"]) {
    out.push(await run(browser, t, { name: "desktop /home (sidebar glass)", viewport: desktop, level, cpu: 1 }));
    out.push(await run(browser, t, { name: "tablet /home (bars)", viewport: tablet, level, cpu: 1 }));
    out.push(await run(browser, t, { name: "phone /home (bars)", viewport: phone, mobile: true, level, cpu: 1 }));
    out.push(await run(browser, t, { name: "phone /home (bars)", viewport: phone, mobile: true, level, cpu: 4 }));
    out.push(await run(browser, t, { name: "phone Me sheet (bars + sheet)", viewport: phone, mobile: true, level, cpu: 4, sheet: true }));
  }
  console.table(out);
  await browser.close();
})();
