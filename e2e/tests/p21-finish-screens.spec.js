// P21 H2: the AI and screen components rolled out on the first screens. JB AI works under a Lattice Loader and folds
// what it looked at into a Thought Line; 2 to 4 option rows are Rubber Segments; first-screen numbers are Magic Bento
// cards; cards light up (Spotlight) only at Full; a load over 600 ms shows a Lattice Loader; at Off nothing moves.
// Motion and effects is saved on the person, so the tests that change it restore it; the run is serial.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, settle } = require("../support/helpers");

test.describe.configure({ mode: "serial" });
// the app's service worker (public/sw.js) would fetch past page.route, so the slow-response tests could miss it
test.use({ serviceWorkers: "block" });

async function setEffects(request, page, userId, level) {
  const api = await apiAs(request, userId);
  await api.patch("/auth/me/prefs", { effects: level });
  if (page) await page.addInitScript((l) => window.localStorage.setItem("jb_effects", l), level);
}
test.afterAll(async ({ request }) => {
  for (const id of ["usr_admin", "usr_ceo", "usr_salesmgr"]) await setEffects(request, null, id, "auto");
  await (await apiAs(request, "usr_ceo")).patch("/auth/me/prefs", { ceo_view: "simplified" });
});

const level = (page) => page.evaluate(() => document.documentElement.dataset.effects);
/** Hold the JB AI answer back so the working row can be seen. */
const slowChat = (page, ms = 4000) => page.route("**/api/ai/agent/chat", async (route) => {
  await new Promise((r) => setTimeout(r, ms));
  await route.continue();
});

test("P21 H2 JB AI works under a Lattice Loader, then what it looked at folds into one Thought Line", async ({ page, request }) => {
  await setEffects(request, page, "usr_admin", "full");
  await loginAs(page, request, "usr_admin", "/assistant");
  await slowChat(page);
  await page.getByLabel("Message JB AI").fill("show overdue invoices");
  await page.getByRole("button", { name: "Send" }).click();
  const working = page.getByTestId("ace-working");
  await expect(working).toBeVisible();
  await expect(working).toHaveAttribute("role", "status");
  await expect(working).toContainText("JB AI is working");
  await expect(working.locator("[data-lattice=moving]")).toHaveCount(1);
  await expect(working).toContainText(/\d\.\d s/);  // its clock
  await expect(working).toHaveCount(0, { timeout: 15000 });

  // the reads fold into one line with the time it took; it opens to the read cards and their source links
  const fold = page.getByTestId("ace-thought").getByRole("button", { name: /^Looked at \d+ things?, \d+\.\d s$/ });
  await expect(fold).toBeVisible();
  await expect(fold).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByTestId("ace-thought").getByTestId("ace-step")).toHaveCount(0);
  await fold.click();
  await expect(fold).toHaveAttribute("aria-expanded", "true");
  const step = page.getByTestId("ace-thought").getByTestId("ace-step").first();
  await expect(step).toContainText("Looked at");
  await expect(step.getByRole("link", { name: /Sales invoices/ })).toBeVisible();
});

test("P21 H2 a change still shows its Confirm card outside the fold", async ({ page, request }) => {
  await loginAs(page, request, "usr_admin", "/assistant");
  await page.getByLabel("Message JB AI").fill("create a task to call a customer tomorrow");
  await page.getByRole("button", { name: "Send" }).click();
  const step = page.getByTestId("ace-step").first();
  await expect(step).toContainText("Wants to do");
  await expect(step.getByRole("button", { name: "Confirm" })).toBeVisible();
  await step.getByRole("button", { name: "Cancel" }).click();
  await expect(step).toContainText("Cancelled");
});

test("P21 H2 Rubber Segments switch on click and from the keyboard (Command Deck view, summary period, feed filter)", async ({ page, request }) => {
  await setEffects(request, page, "usr_ceo", "full");
  await loginAs(page, request, "usr_ceo", "/dashboard");
  const view = page.getByRole("group", { name: "Dashboard view" });
  const simplified = page.getByTestId("ceo-view-simplified"), full = page.getByTestId("ceo-view-full");
  await simplified.click();
  await expect(simplified).toHaveAttribute("aria-pressed", "true");
  const thumb = view.locator("[data-rubber-thumb]");
  const before = await thumb.evaluate((el) => el.style.left);
  await full.click();
  await expect(full).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("region", { name: "Command Deck slides" })).toBeVisible();
  await expect.poll(() => thumb.evaluate((el) => el.style.left)).not.toBe(before);
  // the arrows move it back, focus follows
  await full.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(simplified).toHaveAttribute("aria-pressed", "true");
  await expect(simplified).toBeFocused();
  await expect(page.getByTestId("ceo-simple")).toBeVisible();

  // the lead's summary period is a radio group
  await setEffects(request, page, "usr_salesmgr", "full");
  await loginAs(page, request, "usr_salesmgr", "/today");
  const card = page.getByTestId("today-summary");
  await expect(card.getByTestId("summary-headline")).toBeVisible({ timeout: 20000 });
  const period = card.getByRole("radiogroup", { name: "Summary period" });
  await expect(period.getByRole("radio", { name: "Week" })).toHaveAttribute("aria-checked", "true");
  await period.getByRole("radio", { name: "Week" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(period.getByRole("radio", { name: "Month" })).toHaveAttribute("aria-checked", "true");
  await expect(card).toContainText("the last 30 days", { ignoreCase: true });
  await period.getByRole("radio", { name: "Today" }).click();
  await expect(period.getByRole("radio", { name: "Today" })).toHaveAttribute("aria-checked", "true");

  // the Home feed filter stays a row of pressed buttons
  await page.goto("/home");
  const feed = page.getByRole("group", { name: "Show posts" });
  await feed.getByRole("button", { name: "System updates" }).click();
  await expect(feed.getByRole("button", { name: "System updates" })).toHaveAttribute("aria-pressed", "true");
  await feed.getByRole("button", { name: "All posts" }).click();
});

test("P21 H2 Magic Bento tiles keep their links and info tips; motes rise on hover at Full", async ({ page, request }) => {
  await setEffects(request, page, "usr_ceo", "full");
  await loginAs(page, request, "usr_ceo", "/dashboard");
  await page.getByTestId("ceo-view-simplified").click();
  const simple = page.getByTestId("ceo-simple");
  const tiles = simple.locator("[data-magic-bento] [data-testid^=today-figure-]");
  await expect(tiles.first()).toBeVisible();
  const n = await tiles.count();
  expect(n).toBeGreaterThan(0);
  expect(await simple.locator("[data-magic-bento] [data-testid^=today-figure-] [data-infotip]").count()).toBe(n);
  const linked = simple.locator("[data-magic-bento] a[data-testid^=today-figure-]");
  expect(await linked.count()).toBeGreaterThan(0);
  const first = linked.first();
  await first.hover();
  await expect(first.locator("canvas[data-bento-particles]")).toHaveCount(1);
  const href = await first.getAttribute("href");
  await first.click();
  await expect(page).toHaveURL(new RegExp(href.split("?")[0].replace(/[/]/g, "\\/")));
});

test("P21 H2 a load over 600 ms shows a Lattice Loader over the skeleton, then the first screen rises in", async ({ page, request }) => {
  await setEffects(request, page, "usr_salesmgr", "full");
  await page.route("**/api/today", async (route) => { await new Promise((r) => setTimeout(r, 1500)); await route.continue(); });
  await loginAs(page, request, "usr_salesmgr", "/today");
  const loading = page.getByTestId("today-loading");
  await expect(loading.locator("[data-page-load=slow] [data-lattice-loader]")).toBeVisible();
  await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
  await expect(page.getByTestId("needs-you")).toBeVisible();
});

test("P21 H2 the spotlight lights cards only at Full; integration health is a Status Mark", async ({ page, request }) => {
  await setEffects(request, page, "usr_admin", "full");
  await loginAs(page, request, "usr_admin", "/admin/integrations");
  const card = page.getByTestId("integration-m365_mail");
  await expect(card).toBeVisible();
  await expect(card).toHaveClass(/jb-spotlight/);
  await card.scrollIntoViewIfNeeded();
  const box = await card.boundingBox();
  await page.mouse.move(box.x + 40, box.y + 20);
  await page.mouse.move(box.x + 120, box.y + 30);
  await expect(card).toHaveAttribute("data-lit", "");
  await expect(page.locator("[data-testid^=integration-] [data-health] [data-status]").first()).toBeVisible();

  await setEffects(request, page, "usr_admin", "light");
  await page.goto("/admin/integrations");
  await expect(card).toBeVisible();
  expect(await level(page)).toBe("light");
  await expect(card).not.toHaveClass(/jb-spotlight/);
  await card.scrollIntoViewIfNeeded();
  const b2 = await card.boundingBox();
  await page.mouse.move(b2.x + 40, b2.y + 20);
  await page.mouse.move(b2.x + 120, b2.y + 30);
  await expect(card).not.toHaveAttribute("data-lit", "");
});

test("P21 H2 at Off everything is static: no animations, still lattice, folded thought, no motes, the thumb jumps", async ({ page, request }) => {
  await setEffects(request, page, "usr_admin", "off");
  await loginAs(page, request, "usr_admin", "/today");
  await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
  await settle(page);
  expect(await level(page)).toBe("off");
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  const fig = page.locator("a[data-testid^=today-figure-]").first();
  if (await fig.count()) {
    await fig.hover();
    await expect(page.locator("canvas[data-bento-particles]")).toHaveCount(0);
    await expect(fig).not.toHaveClass(/jb-spotlight/);
  }

  await page.goto("/assistant");
  await slowChat(page);
  await page.getByLabel("Message JB AI").fill("show overdue invoices");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("ace-working").locator("[data-lattice=still]")).toHaveCount(1);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await expect(page.getByTestId("ace-thought").first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByTestId("ace-thought").first()).toHaveAttribute("data-thought", "folded");

  await page.goto("/home");
  const feed = page.getByRole("group", { name: "Show posts" });
  await feed.getByRole("button", { name: "System updates" }).click();
  expect(await feed.locator("[data-rubber-thumb]").evaluate((el) => el.style.transition)).toBe("none");
  await feed.getByRole("button", { name: "All posts" }).click();
});
