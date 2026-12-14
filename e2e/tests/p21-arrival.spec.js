// P21 G Arrival: the sign-in page, the welcome after sign-in and first-login onboarding.
// The welcome and onboarding never show under navigator.webdriver (so every other spec is unaffected); these tests turn
// them on with localStorage.jb_force_welcome and jb_force_onboarding.
const { test, expect } = require("@playwright/test");
const { API, apiAs, loginWithForm, uid } = require("../support/helpers");

const made = [];

/** A brand-new staff user (first login), signed in through the API. */
async function newcomer(request) {
  const admin = await apiAs(request, "usr_admin");
  const email = `arrival-${uid()}@jbelite.demo`;
  const created = await admin.post("/admin/users", { email, name: `Nova Arrival ${uid()}`, role_ids: ["staff"] });
  expect(created.status).toBe(200);
  made.push(created.body.user.id);
  const r = await request.post(`${API}/auth/login`, { data: { email, password: created.body.temporary_password } });
  expect(r.ok()).toBeTruthy();
  const token = (await r.json()).access_token;
  const headers = { Authorization: `Bearer ${token}` };
  const prefs = async () => ((await (await request.get(`${API}/auth/me`, { headers })).json()).user.prefs || {}).onboarding;
  const setPrefs = (onboarding) => request.patch(`${API}/auth/me/prefs`, { headers, data: { onboarding } });
  return { email, password: created.body.temporary_password, token, prefs, setPrefs, name: created.body.user.name };
}

async function openAs(page, token, flags = {}) {
  await page.addInitScript(([t, f]) => {
    localStorage.setItem("jb_token", t);
    for (const [k, v] of Object.entries(f)) localStorage.setItem(k, v);
  }, [token, flags]);
  await page.goto("/");
}

test.afterAll(async ({ request }) => {
  const admin = await apiAs(request, "usr_admin");
  for (const id of made) await admin.patch(`/admin/users/${id}`, { active: false, reason: "e2e cleanup" });
});

test.describe("P21 G sign-in", () => {
  test("P21 G sign-in page renders the logo, the glass form and demo roles by department, and signs in", async ({ page, request }) => {
    const u = await newcomer(request);
    await page.goto("/login");
    await expect(page.getByText("JB ELITE ONE")).toBeVisible();
    await expect(page.getByRole("form", { name: "Sign in" })).toHaveClass(/glass/);
    const demo = page.getByTestId("demo-accounts");
    await expect(demo.getByRole("group", { name: "Leadership" }).getByRole("button", { name: /^CEO/ })).toBeVisible();
    await expect(demo.getByRole("group", { name: "Sales" }).getByRole("button", { name: /^Sales Representative/ })).toBeVisible();
    await expect(demo.getByRole("group", { name: "HR" }).getByRole("button", { name: /^HR Officer/ })).toBeVisible();
    await loginWithForm(page, u.email, u.password);
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await expect(page.getByTestId("welcome")).toHaveCount(0);   // automated browser, no force flag
    await expect(page.getByTestId("onboarding")).toHaveCount(0);
  });
});

test.describe("P21 G welcome", () => {
  test("P21 G welcome shows after sign-in with the force flag and leaves on its own", async ({ page }) => {
    await page.addInitScript(() => { localStorage.setItem("jb_force_welcome", "1"); localStorage.setItem("jb_effects", "full"); });
    await page.goto("/login");
    await page.getByRole("button", { name: /^Staff/ }).click();
    const w = page.getByTestId("welcome");
    await expect(w).toBeVisible();
    await expect(w.getByRole("heading", { level: 1 })).toHaveText(/^Good (morning|afternoon|evening), \S+$/);  // the Staff demo account (its first name)
    await expect(w.getByTestId("welcome-meta")).toContainText("Staff");
    await expect(w.getByRole("status")).toBeVisible();   // the Lattice Loader line
    await page.waitForTimeout(500);
    await expect(w).toBeVisible();                       // at Full it stays at least 900 ms
    await expect(w).toHaveCount(0, { timeout: 3500 });   // and never past 2.5 s (plus the fade)
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
  });

  test("P21 G welcome leaves on Esc", async ({ page }) => {
    await page.addInitScript(() => { localStorage.setItem("jb_force_welcome", "1"); localStorage.setItem("jb_effects", "full"); });
    await page.goto("/login");
    await page.getByRole("button", { name: /^Staff/ }).click();
    await expect(page.getByTestId("welcome")).toBeVisible();
    await page.keyboard.press("Escape");
    // it starts leaving at once (a 0.42 s fade), well before the 0.9 s minimum or the 2.5 s cap would end it
    await expect(page.getByTestId("welcome")).toHaveAttribute("data-leaving", "true", { timeout: 300 });
    await expect(page.getByTestId("welcome")).toHaveCount(0, { timeout: 1500 });
  });

  test("P21 G welcome never shows at Off, and not again on a reload", async ({ page }) => {
    await page.addInitScript(() => { localStorage.setItem("jb_force_welcome", "1"); localStorage.setItem("jb_effects", "off"); });
    await page.goto("/login");
    let seen = false;
    await page.exposeFunction("__sawWelcome", () => { seen = true; });
    await page.evaluate(() => new MutationObserver(() => { if (document.querySelector("[data-testid=welcome]")) window.__sawWelcome(); })
      .observe(document.body, { childList: true, subtree: true }));
    await page.getByRole("button", { name: /^Staff/ }).click();
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await page.waitForTimeout(1200);
    expect(seen).toBe(false);

    // Full now: it shows once for the sign-in, then a reload keeps the session without it
    await page.evaluate(() => localStorage.setItem("jb_effects", "full"));
    await page.getByTestId("sidebar-profile").click();
    await page.getByTestId("me-sign-out").click();
    await page.addInitScript(() => localStorage.setItem("jb_effects", "full"));
    await page.goto("/login");
    await page.getByRole("button", { name: /^Staff/ }).click();
    await expect(page.getByTestId("welcome")).toBeVisible();
    await expect(page.getByTestId("welcome")).toHaveCount(0, { timeout: 3500 });
    await page.reload();
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await page.waitForTimeout(1000);
    await expect(page.getByTestId("welcome")).toHaveCount(0);
  });
});

test.describe("P21 G onboarding", () => {
  test("P21 G onboarding walks all 5 chapters, saves the step, resumes after a reload and replays from the Me sheet", async ({ page, request }) => {
    const u = await newcomer(request);
    expect(await u.prefs()).toBeUndefined();
    await openAs(page, u.token, { jb_force_onboarding: "1" });
    const ob = page.getByTestId("onboarding");
    await expect(ob).toBeVisible();
    await expect(ob).toHaveAttribute("data-step", "1");
    await expect(ob.getByRole("heading", { name: /^Welcome to JB Elite One, Nova/ })).toBeVisible();
    await expect(ob.getByTestId("onboarding-role")).toContainText("Staff");
    await expect(ob.getByTestId("onboarding-manager")).toContainText("None on file");  // no employee record yet

    await ob.getByTestId("onboarding-next").click();
    await expect(ob).toHaveAttribute("data-step", "2");
    await expect(ob.getByRole("heading", { name: "Your day starts here" })).toBeVisible();
    await expect(ob.getByTestId("onboarding-preview")).toBeVisible();
    await expect.poll(async () => (await u.prefs())?.step).toBe(2);

    // resumes where it was, after a reload
    await page.reload();
    await expect(ob).toBeVisible();
    await expect(ob).toHaveAttribute("data-step", "2");

    await ob.getByTestId("onboarding-next").click();
    await expect(ob.getByRole("heading", { name: "Make it yours" })).toBeVisible();
    await expect(ob.getByRole("radiogroup", { name: "Theme" })).toBeVisible();
    await expect(ob.getByRole("radiogroup", { name: "Motion and effects" })).toBeVisible();
    await expect(ob.getByRole("radiogroup", { name: "Menu" })).toBeVisible();
    await expect(ob.getByRole("switch", { name: "Sounds and haptics" })).toBeVisible();
    await expect(ob.getByRole("radiogroup", { name: "Background" })).toHaveCount(0);  // staff are outside appearance_backgrounds
    await ob.getByRole("radiogroup", { name: "Theme" }).getByRole("radio", { name: "Light" }).click();
    await expect(page.locator("html")).toHaveClass(/light/);

    await ob.getByTestId("onboarding-next").click();
    await expect(ob.getByRole("heading", { name: "Permissions" })).toBeVisible();
    for (const id of ["permission-notifications", "permission-location", "permission-mfa"]) await expect(ob.getByTestId(id)).toBeVisible();
    await expect.poll(async () => (await u.prefs())?.step).toBe(4);

    await ob.getByTestId("onboarding-next").click();
    await expect(ob.getByRole("heading", { name: "Look around" })).toBeVisible();
    await expect(ob.getByTestId("onboarding-tour-stops").getByRole("listitem").first()).toBeVisible();
    await ob.getByTestId("onboarding-finish").click();
    await expect(ob).toHaveCount(0);
    await expect.poll(async () => (await u.prefs())?.done_at).toBeTruthy();

    // done: a reload does not bring it back; the Me sheet replays it from chapter 1
    await page.reload();
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await page.waitForTimeout(800);
    await expect(ob).toHaveCount(0);
    await page.getByTestId("sidebar-profile").click();
    await page.getByTestId("me-replay-onboarding").click();
    await expect(ob).toBeVisible();
    await expect(ob).toHaveAttribute("data-step", "1");
    await expect(ob.getByText("Getting started again")).toBeVisible();
    await ob.getByTestId("onboarding-skip").click();
    await expect(ob).toHaveCount(0);
    expect((await u.prefs()).done_at).toBeTruthy();   // closing a replay keeps the finish
  });

  test("P21 G onboarding keeps Tab inside it, and a cold load of /help?welcome=1 replays it", async ({ page, request }) => {
    const u = await newcomer(request);
    await u.setPrefs({ step: 5 });
    await openAs(page, u.token, { jb_force_onboarding: "1" });
    const ob = page.getByTestId("onboarding");
    await expect(ob).toHaveAttribute("data-step", "5");
    const inside = () => page.evaluate(() => !!document.activeElement?.closest("[data-testid=onboarding]"));
    await expect.poll(inside).toBe(true);                 // focus moved in when it opened
    for (let i = 0; i < 12; i += 1) { await page.keyboard.press("Tab"); expect(await inside(), `Tab ${i + 1}`).toBe(true); }
    for (let i = 0; i < 6; i += 1) { await page.keyboard.press("Shift+Tab"); expect(await inside(), `Shift+Tab ${i + 1}`).toBe(true); }
    await ob.getByTestId("onboarding-skip").click();
    await expect(ob).toHaveCount(0);
    await page.goto("/help?welcome=1");                  // a fresh page load, not a click inside the app
    await expect(ob).toBeVisible();
    await expect(ob).toHaveAttribute("data-step", "1");
    await expect(page).toHaveURL(/\/help$/);
  });

  test("P21 G onboarding 2FA chapter reaches set-up", async ({ page, request }) => {
    const u = await newcomer(request);
    await u.setPrefs({ step: 4 });
    await openAs(page, u.token, { jb_force_onboarding: "1" });
    const ob = page.getByTestId("onboarding");
    await expect(ob).toHaveAttribute("data-step", "4");
    const mfa = ob.getByTestId("permission-mfa");
    await expect(mfa).toContainText("Off");
    await mfa.getByRole("button", { name: "Set up two-factor sign-in" }).click();
    await expect(mfa.locator("code").filter({ hasText: /^[A-Z2-7]{16,}$/ })).toBeVisible();
    await expect(mfa.getByLabel("Code", { exact: true })).toBeVisible();
    await expect(mfa.getByRole("button", { name: "Turn on" })).toBeVisible();
  });

  test("P21 G onboarding skip works, stays skipped, and the last chapter hands off to the trimmed tour", async ({ page, request }) => {
    const u = await newcomer(request);
    await openAs(page, u.token, { jb_force_onboarding: "1" });
    const ob = page.getByTestId("onboarding");
    await expect(ob).toBeVisible();
    await ob.getByTestId("onboarding-skip").click();
    await expect(ob).toHaveCount(0);
    await expect.poll(async () => (await u.prefs())?.skipped).toBe(true);
    await page.reload();
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await page.waitForTimeout(800);
    await expect(ob).toHaveCount(0);

    // Help Desk replays it; Start the tour on the last chapter opens the spotlight tour without the Me sheet stop
    await page.goto("/help");
    await page.getByTestId("help-replay-onboarding").click();
    await expect(ob).toBeVisible();
    for (let i = 1; i < 5; i++) await ob.getByTestId("onboarding-next").click();
    await expect(ob).toHaveAttribute("data-step", "5");
    const stops = ob.getByTestId("onboarding-tour-stops").getByRole("listitem");
    const listed = await stops.allInnerTexts();
    expect(listed.join(" ")).not.toMatch(/Your Me sheet|Help Desk is one tap away/);  // onboarding covered those
    await ob.getByTestId("onboarding-next").click();   // "Start the tour"
    await expect(ob).toHaveCount(0);
    const tour = page.getByRole("dialog", { name: /^Tour step 1 of \d+/ });
    await expect(tour).toBeVisible();
    expect(Number((await tour.getAttribute("aria-label")).match(/of (\d+)/)[1])).toBe(listed.length);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: /^Tour step/ })).toHaveCount(0);
  });

  test("P21 G phone 375 px: sign-in and every onboarding chapter fit the width", async ({ browser, request }) => {
    const u = await newcomer(request);
    const ctx = await browser.newContext({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true });
    const page = await ctx.newPage();
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
    await page.goto("/login");
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    expect(await fits()).toBe(true);
    await openAs(page, u.token, { jb_force_onboarding: "1" });
    const ob = page.getByTestId("onboarding");
    for (let i = 1; i <= 5; i++) {
      await expect(ob).toHaveAttribute("data-step", String(i));
      expect(await fits()).toBe(true);
      expect(await ob.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
      const next = ob.getByTestId("onboarding-next");
      const box = await next.boundingBox();
      expect(box.height).toBeGreaterThanOrEqual(44);
      if (i < 5) await next.click();
    }
    await ob.getByTestId("onboarding-finish").click();
    await expect(ob).toHaveCount(0);
    await ctx.close();
  });
});
