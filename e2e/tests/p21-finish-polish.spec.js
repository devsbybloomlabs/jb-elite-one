// P21 H2c: the polish list. A real 404 and no-access page (PLAT-6), one clock prompt on the phone's first screen
// (PLAT-3, SALES-3, FIN-18), bars that never cover the field being typed in (PLAT-10, SALES-21), the browser chrome
// colour matching the top bar (PLAT-21) and no route transition at Motion and effects Off.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, settle, tokenFor, uid } = require("../support/helpers");

const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";
const PHONE = { width: 390, height: 844 };

/** A fresh user with an employee record and no clock-in today; returns the token. */
async function newPerson(request, roles) {
  const admin = await apiAs(request, "usr_admin");
  const fin = await apiAs(request, "usr_fin");
  const email = `h2c-${uid()}@jbelite.demo`;
  const u = (await admin.post("/admin/users", { email, name: `Polish ${uid()}`, role_ids: roles, company_ids: ["JBE-PH"], department: "Sales" })).body;
  await fin.post("/hr/employees", { name: u.user.name, email, company_id: "JBE-PH", department: "Sales", position: "Tester", hire_date: "2024-01-15",
    user_id: u.user.id, pay: { basis: "monthly", base_minor: 3000000, allowances: [] } });
  const login = await request.post(`${API}/auth/login`, { data: { email, password: u.temporary_password } });
  return (await login.json()).access_token;
}

async function phoneAs(browser, token, extra = {}) {
  const ctx = await browser.newContext({ viewport: PHONE, hasTouch: true, ...extra });
  const page = await ctx.newPage();
  await page.addInitScript((t) => localStorage.setItem("jb_token", t), token);
  return { ctx, page };
}

const rect = (loc) => loc.evaluate((el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; });

test.describe("P21 H2 404 and no-access pages", () => {
  test("P21 H2 PLAT-6 an unknown address shows Page not found with a way back to Home Base", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/no-such-page-h2c");
    const notice = page.getByTestId("route-notice");
    await expect(notice).toHaveAttribute("data-kind", "not-found");
    await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/no-such-page-h2c");     // no silent bounce
    const back = page.getByTestId("route-notice-home");
    await expect(back).toHaveText(/Go to Home Base/);
    await back.click();
    await expect(page).toHaveURL(/\/home$/);
  });

  test("P21 H2 PLAT-6 an unknown address inside a module shows Page not found, not the module's first tab", async ({ page, request }) => {
    for (const path of ["/sales/no-such-tab", "/finance/no-such-tab", "/admin/no-such-tab", "/account/no-such-tab", "/account/work/no-such-tab"]) {
      await loginAs(page, request, "usr_admin", path);
      await expect(page.getByTestId("route-notice"), path).toHaveAttribute("data-kind", "not-found");
      expect(new URL(page.url()).pathname, path).toBe(path);
    }
  });

  test("P21 H2 PLAT-6 old addresses that saved links still use go to their page, keeping the query", async ({ page, request }) => {
    for (const [from, to] of [["/intel/forecast", "/intel"], ["/sales/pipeline?mine=1", "/sales?mine=1"],
                              ["/service/reports", "/service/work-orders"], ["/logistics/orders", "/logistics"]]) {
      await loginAs(page, request, "usr_admin", from);
      await expect(page, from).toHaveURL(new RegExp(`^[^?#]*//[^/]+${to.replace(/[?.]/g, "\\$&")}$`));
      await expect(page.getByTestId("route-notice"), from).toHaveCount(0);
    }
  });

  test("P21 H2 PLAT-6 a module the person cannot open says so with its brand name and links to their own landing", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/finance");
    const notice = page.getByTestId("route-notice");
    await expect(notice).toHaveAttribute("data-kind", "no-access");
    await expect(page.getByRole("heading", { name: "You don't have access to Treasury" })).toBeVisible();
    expect(new URL(page.url()).pathname).toBe("/finance");
    const back = page.getByTestId("route-notice-home");
    await expect(back).toHaveText(/Go to your day/);
    await back.click();
    await expect(page).toHaveURL(/\/today$/);
  });
});

test.describe("P21 H2 phone first screen", () => {
  test("P21 H2 PLAT-3 SALES-3 FIN-18 one clock prompt on phone Home before clocking in; the top-bar clock returns once it scrolls away", async ({ browser, request }) => {
    const token = await newPerson(request, ["staff"]);
    const { ctx, page } = await phoneAs(browser, token);
    await page.goto("/home");
    await expect(page.getByTestId("feed-clock-card")).toBeVisible();
    await settle(page);
    // the feed card is the only "Clock in" on screen: the top-bar button steps aside while the card is in view
    await expect(page.locator(`[data-testid="topbar-clock"]:visible`)).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Clock in$/ }).filter({ visible: true })).toHaveCount(1);
    // scrolled past the card, the top-bar button is back so clocking in stays one tap away
    const card = page.getByTestId("feed-clock-card");
    const { bottom } = await rect(card);
    await page.evaluate((y) => window.scrollTo(0, y), bottom + 400);
    const scrolled = await page.evaluate(() => window.scrollY);
    if (scrolled > bottom) await expect(page.locator(`[data-testid="topbar-clock"]:visible`)).toHaveCount(1);
    await ctx.close();
  });

  test("P21 H2 SALES-3 the rep's day on a phone shows the clock shortcut and no second top-bar clock", async ({ browser, request }) => {
    const token = await newPerson(request, ["sales_rep"]);
    const { ctx, page } = await phoneAs(browser, token);
    await page.goto("/today");
    await expect(page.getByTestId("shortcut-clock")).toHaveCount(1);
    await expect(page.getByTestId("shortcut-clock")).toBeVisible();
    await settle(page);
    await expect(page.locator(`[data-testid="topbar-clock"]:visible`)).toHaveCount(0);
    await ctx.close();
  });
});

test.describe("P21 H2 bars never cover the field being typed in", () => {
  test("P21 H2 PLAT-10 the JB AI input sits above the bottom bar on a phone", async ({ browser, request }) => {
    const { ctx, page } = await phoneAs(browser, await tokenFor(request, "usr_qa"));
    await page.goto("/assistant");
    const input = page.getByLabel("Message JB AI");
    await expect(input).toBeVisible();
    await input.click();
    await page.waitForTimeout(600);
    const box = await rect(input);
    const bar = page.locator('[data-testid="bottom-bar"]:not([data-hidden="true"]) > *').first();
    if (await bar.count()) {
      const b = await rect(bar);
      expect(box.bottom, "input bottom vs bar top").toBeLessThanOrEqual(b.top + 1);
    }
    expect(box.bottom).toBeLessThanOrEqual(PHONE.height);
    await ctx.close();
  });

  test("P21 H2 SALES-21 a focused quotation Price field is clear of the total bar and the top bar on a phone", async ({ browser, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const cust = (await mgr.post("/customers", { name: `E2E Polish ${uid()}`, company_id: "JBE-PH", country: "PH", currency: "PHP",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    const token = await tokenFor(request, "usr_rep_ph");
    const { ctx, page } = await phoneAs(browser, token);
    await page.goto(`/sales/quotations/new?customer=${cust.code}`);
    const add = page.getByRole("button", { name: "Add item" });
    for (let i = 0; i < 3; i += 1) await add.click();
    const prices = page.getByLabel(/^Price \(/);
    await expect(prices).toHaveCount(4);
    const total = page.getByTestId("quote-total-bar");
    await expect(total).toBeVisible();
    for (const i of [3, 1]) {
      await page.evaluate(() => window.scrollTo(0, 0));
      await prices.nth(i).focus();
      await page.waitForTimeout(800);                      // the check runs at 60 and 450 ms, then a smooth scroll
      const f = await rect(prices.nth(i));
      const t = await rect(total);
      const top = await rect(page.getByTestId("phone-topbar"));
      expect(f.bottom, `line ${i + 1} bottom vs total bar top`).toBeLessThanOrEqual(t.top + 1);
      expect(f.top, `line ${i + 1} top vs top bar bottom`).toBeGreaterThanOrEqual(top.bottom - 1);
    }
    await ctx.close();
  });
});

test.describe("P21 H2 browser chrome and route transitions", () => {
  const toHex = (rgb) => `#${rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("")}`;

  for (const theme of ["dark", "light"]) {
    test(`P21 H2 PLAT-21 theme-color matches the phone top bar in the ${theme} theme`, async ({ browser, request }) => {
      const token = await tokenFor(request, "usr_qa");
      const { ctx, page } = await phoneAs(browser, token);
      await page.addInitScript((t) => localStorage.setItem("jb_theme", t), theme);
      await page.goto("/home");
      const bar = page.getByTestId("phone-topbar");
      await expect(bar).toBeVisible();
      await settle(page);
      const got = await page.evaluate(() => {
        const nums = (s) => (String(s).match(/[\d.]+/g) || []).map(Number);
        const bar = document.querySelector('[data-testid="phone-topbar"]');
        // the bar's own colour, or the nearest painted surface inside it (the glass layer)
        const layers = [bar, ...bar.querySelectorAll("*")].map((el) => nums(getComputedStyle(el).backgroundColor)).filter((c) => c.length >= 3 && (c[3] ?? 1) > 0);
        const page = nums(getComputedStyle(document.body).backgroundColor);
        const [r, g, b, a = 1] = layers[0];
        return { meta: document.querySelector('meta[name="theme-color"]').getAttribute("content"), mix: [r, g, b].map((v, i) => v * a + page[i] * (1 - a)) };
      });
      const want = toHex(got.mix);
      // allow one step of rounding per channel
      const diff = [1, 3, 5].map((i) => Math.abs(parseInt(got.meta.slice(i, i + 2), 16) - parseInt(want.slice(i, i + 2), 16)));
      expect(Math.max(...diff), `${got.meta} vs ${want}`).toBeLessThanOrEqual(2);
      await ctx.close();
    });
  }

  test("P21 H2 route transition plays between modules at Full and is absent at Off", async ({ page, request }) => {
    const qa = await apiAs(request, "usr_qa");
    const watch = () => page.evaluate(() => {
      window.__vt = false;
      new MutationObserver(() => { if (document.documentElement.hasAttribute("data-route-transition")) window.__vt = true; })
        .observe(document.documentElement, { attributes: true, attributeFilter: ["data-route-transition"] });
    });
    const go = async (path) => {
      await page.locator(`a[href="${path}"]`).filter({ visible: true }).first().click();
      await expect(page).toHaveURL(new RegExp(`${path}$`));
    };
    try {
      await qa.patch("/auth/me/prefs", { effects: "full" });
      await loginAs(page, request, "usr_qa", "/home");
      await settle(page);
      await watch();
      await go("/expenses");
      await settle(page);
      expect(await page.evaluate(() => window.__vt), "transition at Full").toBe(true);
      await expect(page.locator("html[data-route-transition]")).toHaveCount(0);   // cleaned up after it finishes

      await qa.patch("/auth/me/prefs", { effects: "off" });
      await page.goto("/home");
      await expect(page.locator("html[data-effects=off]")).toHaveCount(1);
      await settle(page);
      await watch();
      await go("/expenses");
      await page.waitForTimeout(400);
      expect(await page.evaluate(() => window.__vt), "no transition at Off").toBe(false);
      expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    } finally {
      await qa.patch("/auth/me/prefs", { effects: "auto" });
    }
  });
});
