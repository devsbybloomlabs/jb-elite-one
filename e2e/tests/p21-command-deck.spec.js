// P21 D: Command Deck Full view as four slides (Sales, Money, Operations, People), moved between with the tab row,
// the arrow keys and a swipe on phones; every tile opens the list filtered to exactly what it counts (SVC-02).
const { test, expect } = require("@playwright/test");
const { apiAs, loginFullDashboard } = require("../support/helpers");

const SLIDES = ["Sales", "Money", "Operations", "People"];

/** Start every test on the Sales slide (the last slide is remembered per person). */
async function openFull(page, request, path = "/dashboard") {
  // once per tab, so a reload keeps whatever slide the test moved to
  await page.addInitScript(() => {
    if (window.sessionStorage.getItem("p21d_start")) return;
    window.sessionStorage.setItem("p21d_start", "1");
    window.localStorage.setItem("jb_ceo_slide:usr_ceo", "sales");
  });
  await loginFullDashboard(page, request, "usr_ceo", path);
  await expect(page.getByTestId("deck-slide-sales")).toBeVisible();
}

/** A one-finger horizontal swipe, as touch events (Playwright has taps but no swipe). */
async function swipe(page, locator, dx) {
  const box = await locator.boundingBox();
  const x = box.x + box.width / 2, y = box.y + Math.min(box.height / 2, 200);
  await locator.evaluate((el, [x0, y0, d]) => {
    const t = (cx) => new Touch({ identifier: 1, target: el, clientX: cx, clientY: y0 });
    const fire = (type, cx) => el.dispatchEvent(new TouchEvent(type, { bubbles: true, cancelable: true,
      touches: type === "touchend" ? [] : [t(cx)], changedTouches: [t(cx)] }));
    fire("touchstart", x0);
    for (let i = 1; i <= 6; i += 1) fire("touchmove", x0 + (d * i) / 6);
    fire("touchend", x0 + d);
  }, [x, y, dx]);
}

test.describe("P21 D Command Deck slides", () => {
  test("P21 D CEO opens Full and steps through the four slides by tabs and arrow keys", async ({ page, request }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openFull(page, request);
    const tabs = page.getByRole("tablist", { name: "Slides" });
    await expect(tabs.getByRole("tab")).toHaveText(SLIDES);
    for (const name of SLIDES) {
      await tabs.getByRole("tab", { name, exact: true }).click();
      const slide = page.getByRole("tabpanel", { name });
      await expect(slide).toBeVisible();
      await expect(tabs.getByRole("tab", { name, exact: true })).toHaveAttribute("aria-selected", "true");
      // every figure keeps its info tip
      const tips = await slide.locator("[data-testid^=today-figure-]").count();
      expect(tips).toBeGreaterThan(0);
      expect(await slide.locator("[data-testid^=today-figure-] [data-infotip]").count()).toEqual(tips);
      // the slide fits the screen: once its entrance has settled, its bottom edge is inside the 900 px viewport
      await slide.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => null))));
      const box = await slide.boundingBox();
      expect(box.y + box.height, `${name} slide ends inside the screen`).toBeLessThanOrEqual(900);
    }
    // arrow keys: back to Sales, then forward
    await page.locator("body").click({ position: { x: 5, y: 300 } });
    for (const name of ["Operations", "Money", "Sales"]) {
      await page.keyboard.press("ArrowLeft");
      await expect(page.getByRole("tabpanel", { name })).toBeVisible();
    }
    await page.keyboard.press("ArrowLeft");  // already on the first slide
    await expect(page.getByRole("tabpanel", { name: "Sales" })).toBeVisible();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByRole("tabpanel", { name: "Money" })).toBeVisible();
    // not while typing: the arrow moves the caret in the Ask box, not the slide
    await page.getByLabel("Ask a question").fill("late orders");
    await page.keyboard.press("ArrowLeft");
    await expect(page.getByRole("tabpanel", { name: "Money" })).toBeVisible();
    // remembered: the Money slide is open after a reload
    await page.reload();
    await expect(page.getByRole("tabpanel", { name: "Money" })).toBeVisible();
  });

  test("@mobile P21 D the phone swipes between slides, none wider than the screen", async ({ browser, request }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const page = await ctx.newPage();
    await openFull(page, request);
    const region = page.getByRole("region", { name: "Command Deck slides" });
    for (const name of ["Money", "Operations", "People"]) {
      await swipe(page, page.getByRole("tabpanel"), -160);
      await expect(page.getByRole("tabpanel", { name })).toBeVisible();
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(over).toBeLessThanOrEqual(1);
    }
    await swipe(page, page.getByRole("tabpanel"), 160);
    await expect(page.getByRole("tabpanel", { name: "Operations" })).toBeVisible();
    // a short drag is not a swipe
    await swipe(page, page.getByRole("tabpanel"), -20);
    await expect(page.getByRole("tabpanel", { name: "Operations" })).toBeVisible();
    // labels wrap, never cut mid-word: no tile label is wider than its tile
    const cut = await region.evaluate((el) => [...el.querySelectorAll("[data-testid^=today-figure-] .line-clamp-2")]
      .filter((t) => t.scrollHeight > t.clientHeight + 1 || t.scrollWidth > t.clientWidth + 1).map((t) => t.textContent));
    expect(cut).toEqual([]);
    await ctx.close();
  });

  test("P21 D SVC-02 a tile opens a filtered list whose count matches the tile", async ({ page, request }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openFull(page, request);
    const ceo = await apiAs(request, "usr_ceo");
    const tiles = Object.fromEntries((await ceo.get("/dashboard/ceo")).body.slides.flatMap((s) => s.tiles).map((t) => [t.key, t]));
    await page.getByRole("tab", { name: "Operations", exact: true }).click();

    // open orders -> customer orders, Open, with the count on the filter line
    const open = page.getByTestId("today-figure-open_orders");
    await expect(open).toContainText(String(tiles.open_orders.count));
    await open.click();
    await expect(page).toHaveURL(/\/logistics\?status=awaiting_stock,ready,partially_shipped,shipped$/);
    await expect(page.getByRole("combobox", { name: "Status" })).toHaveText("Open");
    await expect(page.getByTestId("linked-filter")).toHaveAttribute("data-count", String(tiles.open_orders.count));

    // stock below safety level -> stock list narrowed to that tier, count on the filter line
    await page.goBack();
    await page.getByRole("tab", { name: "Operations", exact: true }).click();
    await page.getByTestId("today-figure-stock_urgent").click();
    await expect(page).toHaveURL(/\/inventory\?alert=urgent/);
    await expect(page.getByTestId("linked-filter")).toHaveAttribute("data-count", String(tiles.stock_urgent.count));

    // tickets past the SLA -> service tickets with the SLA filter set
    await page.goBack();
    await page.getByRole("tab", { name: "Operations", exact: true }).click();
    await page.getByTestId("today-figure-tickets_past_sla").click();
    await expect(page).toHaveURL(/\/service\/tickets\?sla=breached/);
    await expect(page.getByRole("combobox", { name: "SLA" })).toHaveText("Past SLA");
    await expect(page.getByTestId("ticket-count")).toHaveAttribute("data-count", String(tiles.tickets_past_sla.count));

    // open quotations on the Sales slide
    await page.goBack();
    await page.getByRole("tab", { name: "Sales", exact: true }).click();
    await page.getByTestId("today-figure-open_quotes").click();
    await expect(page).toHaveURL(/\/sales\/quotations\?status=/);
    await expect(page.getByTestId("linked-filter")).toHaveAttribute("data-count", String(tiles.open_quotes.count));
  });

  test("P21 D money tiles split by company open that company's Treasury list", async ({ page, request }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openFull(page, request);
    await page.getByRole("tab", { name: "Money", exact: true }).click();
    const recv = page.getByTestId("deck-parts-receivables");
    const part = recv.getByRole("link").first();
    await expect(part).toBeVisible();
    const href = await part.getAttribute("href");
    const company = new URL(href, "http://x").searchParams.get("company");
    await part.click();
    await expect(page).toHaveURL(/\/finance\/sales-invoices\?company=/);
    // the picker is a GlideSelect on desktop since H1 (a native select on phones): read whichever it is
    const biz = page.getByLabel("Business", { exact: true });
    await expect.poll(() => biz.evaluate((el) => (el.tagName === "SELECT" ? el.value : el.getAttribute("data-value")))).toBe(company);
    await expect(page.getByRole("combobox", { name: "Show" })).toHaveText("Unpaid");
  });
});
