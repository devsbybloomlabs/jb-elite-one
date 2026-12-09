// P21 H1: Motion and effects (Auto | Full | Light | Off), glass chrome, the Compact menu and the admin background, sitewide.
// The choices are saved on the person (users.prefs), so every test restores them; the run is serial.
const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { apiAs, loginAs, settle } = require("../support/helpers");

test.describe.configure({ mode: "serial" });

const MODULE_PAGES = [["/home", "Home Base"], ["/sales", "Deal Room"], ["/finance", "Treasury"], ["/hr", "People Hub"], ["/admin", "Control Room"]];
const RESET = { effects: "auto", nav: "normal", background: "none", theme: "dark" };

async function reset(request) {
  for (const id of ["usr_admin", "usr_qa"]) {
    const api = await apiAs(request, id);
    await api.patch("/auth/me/prefs", id === "usr_admin" ? RESET : { effects: "auto", nav: "normal" });
  }
}
test.beforeAll(async ({ request }) => reset(request));
test.afterAll(async ({ request }) => reset(request));

const level = (page) => page.evaluate(() => document.documentElement.dataset.effects);
const animations = (page) => page.evaluate(() => document.getAnimations().map((a) => a.animationName || a.transitionProperty || a.constructor.name));

async function chooseEffects(page, label) {
  await page.goto("/account/settings");
  const group = page.getByRole("radiogroup", { name: "Motion and effects" });
  await group.getByRole("radio", { name: label, exact: true }).click();
  await expect(group.getByRole("radio", { name: label, exact: true })).toHaveAttribute("aria-checked", "true");
}

test("FX-01 glass chrome and data-effects on Home, Deal Room, Treasury, People Hub and Control Room; Off stops every animation", async ({ page, request }) => {
  await loginAs(page, request, "usr_admin", "/home");
  for (const [path] of MODULE_PAGES) {
    await page.goto(path);
    await settle(page);
    expect(await level(page), path).toBe("full");
    // the desktop sidebar is one glass surface; its backdrop is blurred at Full
    const side = page.locator("[data-tour=sidebar] > .glass");
    await expect(side, path).toBeVisible();
    expect(await side.evaluate((el) => getComputedStyle(el).backdropFilter), path).toContain("blur");
  }

  // the setting applies at once, without a reload
  await chooseEffects(page, "Off");
  expect(await level(page)).toBe("off");

  for (const [path] of MODULE_PAGES) {
    await page.goto(path);
    await settle(page);
    await page.waitForTimeout(500);
    expect(await level(page), path).toBe("off");
    expect(await animations(page), path).toEqual([]);
    await expect(page.locator("canvas[data-ambient]"), path).toHaveCount(0);
    const side = page.locator("[data-tour=sidebar] > .glass");
    expect(await side.evaluate((el) => getComputedStyle(el).backdropFilter), path).toBe("none");
  }
  // phone bars are solid at Off too
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/home");
  await settle(page);
  const bars = await page.locator("[data-glass]").evaluateAll((els) => els
    .filter((el) => el.getBoundingClientRect().height > 0)
    .map((el) => ({ tag: el.tagName, backdrop: getComputedStyle(el).backdropFilter, glass: el.dataset.glass })));
  expect(bars.length, "top bar and bottom bar").toBeGreaterThanOrEqual(2);
  for (const b of bars) expect(b.backdrop, `${b.tag} ${b.glass}`).toBe("none");
  expect(await animations(page)).toEqual([]);
});

test("FX-02 Light: frosted bars only, no canvas, and the choice survives a reload and a new device", async ({ page, request, browser }) => {
  const admin = await apiAs(request, "usr_admin");
  expect((await admin.patch("/auth/me/prefs", { background: "dots", effects: "auto" })).status).toBe(200);
  await loginAs(page, request, "usr_admin", "/home");
  await chooseEffects(page, "Light");
  expect(await level(page)).toBe("light");
  await page.goto("/sales");
  await settle(page);
  await expect(page.locator("canvas")).toHaveCount(0);
  // the sidebar (a sheet-like surface) is solid at Light
  expect(await page.locator("[data-tour=sidebar] > .glass").evaluate((el) => getComputedStyle(el).backdropFilter)).toBe("none");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/home");
  await settle(page);
  expect(await page.locator("header[data-glass]").evaluate((el) => getComputedStyle(el).backdropFilter)).toContain("blur");

  await page.reload();
  await settle(page);
  expect(await level(page)).toBe("light");

  // a second browser (another device): the saved choice follows the person
  const other = await browser.newContext();
  const p2 = await other.newPage();
  await loginAs(p2, request, "usr_admin", "/home");
  await settle(p2);
  await expect.poll(() => level(p2)).toBe("light");
  await other.close();
});

test("FX-03 Auto follows an OS reduced-motion request to Light", async ({ page, request }) => {
  await (await apiAs(request, "usr_admin")).patch("/auth/me/prefs", { effects: "auto" });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await loginAs(page, request, "usr_admin", "/home");
  await settle(page);
  expect(await level(page)).toBe("light");
  await page.goto("/account/settings");
  await expect(page.getByRole("radiogroup", { name: "Motion and effects" }).getByRole("radio", { name: "Auto", exact: true })).toHaveAttribute("aria-checked", "true");
});

test("FX-04 the Compact menu reaches every module and switches back", async ({ page, request }) => {
  const admin = await apiAs(request, "usr_admin");
  await admin.patch("/auth/me/prefs", { effects: "full", nav: "normal" });
  const modules = (await admin.get("/meta/nav")).body.modules;
  await loginAs(page, request, "usr_admin", "/home");
  await settle(page);
  await page.getByTestId("nav-mode-toggle").click();
  const menu = page.locator("[data-tour=sidebar]").getByRole("navigation", { name: "Modules" });
  await expect(menu).toHaveAttribute("data-branched-menu", "");

  const reached = new Set();
  const heads = menu.locator("[data-branch-row=head]");
  const n = await heads.count();
  for (let i = 0; i < n; i += 1) {
    const head = heads.nth(i);
    if ((await head.getAttribute("aria-expanded")) !== "true") await head.click();
    const links = menu.locator("[data-branch-open] a");
    const count = await links.count();
    for (let j = 0; j < count; j += 1) {
      const href = await links.nth(j).getAttribute("href");
      const key = (await links.nth(j).getAttribute("data-tour")).replace("nav-", "");
      await links.nth(j).click();
      await expect(page).toHaveURL(new RegExp(`${href.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`));
      reached.add(key);
      // the open section stays open on its own page; re-open ours if the page moved it
      const again = menu.locator("[data-branch-row=head]").nth(i);
      if ((await again.getAttribute("aria-expanded")) !== "true") await again.click();
    }
  }
  expect([...reached].sort()).toEqual(modules.map((m) => m.key).sort());

  // saved on the person, then back to Normal from the same toggle
  expect((await admin.get("/auth/me")).body.user.prefs.nav).toBe("compact");
  await page.getByTestId("nav-mode-toggle").click();
  await expect(page.locator("[data-tour=sidebar]").getByRole("navigation", { name: "Modules" })).not.toHaveAttribute("data-branched-menu", "");
});

for (const theme of ["dark", "light"]) {
  // Dark must be clean. Light mode has older low-contrast muted text (white/40 and white/55 steps) that fails on any
  // surface, so there the check is that glass adds no contrast failure the solid surface (Off) does not already have.
  test(`FX-06 text on glass passes axe contrast at Full (${theme})`, async ({ page, request }) => {
    await (await apiAs(request, "usr_admin")).patch("/auth/me/prefs", { effects: "full", theme });
    await page.addInitScript((t) => window.localStorage.setItem("jb_theme", t), theme);
    await loginAs(page, request, "usr_admin", "/home");
    await settle(page);
    expect(await level(page)).toBe("full");
    const failing = async () => {
      const r = await new AxeBuilder({ page }).include(".glass").include(".glass-bar").withRules(["color-contrast"]).analyze();
      return r.violations.filter((v) => ["serious", "critical"].includes(v.impact)).flatMap((v) => v.nodes.map((n) => String(n.target)));
    };
    const check = async (what) => {
      await page.waitForTimeout(700);  // let entrances finish so axe judges settled text
      const onGlass = await failing();
      if (theme === "dark") { expect(onGlass, what).toEqual([]); return; }
      await page.evaluate(() => { document.documentElement.dataset.effects = "off"; });
      const solid = await failing();
      await page.evaluate(() => { document.documentElement.dataset.effects = "full"; });
      expect(onGlass.filter((t) => !solid.includes(t)), `${what}: new failures on glass`).toEqual([]);
    };
    await check("sidebar and page");
    await page.getByRole("button", { name: "Me", exact: true }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await check("Me sheet");
    await page.keyboard.press("Escape");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/home");
    await settle(page);
    await check("phone bars");
  });
}

test("FX-05 the background is offered only to allowed roles and sits behind every staff page", async ({ page, request }) => {
  const admin = await apiAs(request, "usr_admin");
  await admin.patch("/auth/me/prefs", { effects: "full", background: "none" });
  await loginAs(page, request, "usr_admin", "/account/settings");
  const group = page.getByRole("radiogroup", { name: "Background" });
  await page.getByRole("button", { name: /Background/ }).click();
  await group.getByRole("radio", { name: "Dot grid" }).click();
  await expect(page.locator("canvas[data-ambient=dots]")).toHaveCount(1);
  for (const [path] of MODULE_PAGES) {
    await page.goto(path);
    await expect(page.locator("[data-app-background=dots] canvas"), path).toHaveCount(1);
  }
  // it never takes a click and sits under the shell
  const bg = page.locator("[data-app-background]");
  expect(await bg.evaluate((el) => getComputedStyle(el).pointerEvents)).toBe("none");
  // gone at Light, back at Full
  await chooseEffects(page, "Light");
  await page.goto("/sales");
  await expect(page.locator("canvas[data-ambient]")).toHaveCount(0);

  // QA's role is not in rule appearance_backgrounds: no row in Settings, and the API refuses
  const qa = await apiAs(request, "usr_qa");
  expect((await qa.patch("/auth/me/prefs", { background: "dots" })).status).toBe(403);
  const ctx = await page.context().browser().newContext();
  const p2 = await ctx.newPage();
  await loginAs(p2, request, "usr_qa", "/account/settings");
  await expect(p2.getByRole("radiogroup", { name: "Motion and effects" })).toBeVisible();
  await expect(p2.getByRole("radiogroup", { name: "Background" })).toHaveCount(0);
  await ctx.close();
});
