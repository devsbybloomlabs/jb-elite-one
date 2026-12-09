// P7 CEO view: headline against target and forecast, operations, performance, filters, daily digest,
// Ask the AI with cited records and the management report exports.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, loginFullDashboard } = require("../support/helpers");

async function pick(page, label, option) {
  await page.getByLabel(label, { exact: true }).click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

/** P21 D: the Full view is four slides; open one by its tab and return its panel. */
async function slide(page, name) {
  await page.getByRole("tablist", { name: "Slides" }).getByRole("tab", { name, exact: true }).click();
  return page.getByRole("tabpanel", { name });
}

/** Every figure on a panel carries its info tip. */
async function tipsOn(panel) {
  expect(await panel.locator("[data-metric]").count()).toEqual(await panel.locator("[data-metric] [data-infotip]").count());
  expect(await panel.locator("[data-testid^=today-figure-]").count())
    .toEqual(await panel.locator("[data-testid^=today-figure-] [data-infotip]").count());
}

test.describe("P7 CEO view", () => {
  test("CEO-02 headline shows bookings, revenue, gross profit and cash against target and AI forecast", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    // P21 D: bookings opens the Sales slide, revenue, gross profit and cash open the Money slide
    const sales = await slide(page, "Sales");
    const bookings = sales.getByTestId("headline-bookings");
    await expect(bookings.getByText("Target", { exact: true })).toBeVisible();
    await expect(bookings.getByText("AI forecast", { exact: true })).toBeVisible();
    await expect(bookings.getByText(/vs target/)).toBeVisible();
    const money = await slide(page, "Money");
    for (const k of ["revenue", "gross_profit", "cash"]) await expect(money.getByTestId(`headline-${k}`)).toBeVisible();
    await expect(money.getByTestId("headline-cash").getByText("Floor", { exact: true })).toBeVisible();
  });

  test("CEO-03 operations: delayed orders, collections, receivables, payables", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const money = await slide(page, "Money");
    for (const t of ["Collections this period", "Receivables", "Payables"]) {
      await expect(money.getByText(t, { exact: true })).toBeVisible();
    }
    const ops = await slide(page, "Operations");
    await expect(ops.getByRole("heading", { name: /Delayed orders \(\d+\)/ })).toBeVisible();
  });

  test("CEO-04 performance: conversion, service, machines, competitors, KPIs, country and company", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    // P21 D: conversion and competitors on Sales, by company on Money, machines and service on Operations, KPIs on People
    const sales = await slide(page, "Sales");
    await expect(sales.getByRole("heading", { name: "From visit to PO" })).toBeVisible();
    expect(await sales.getByTestId("perf-value").count()).toBeLessThanOrEqual(4);
    await expect(sales.getByRole("link", { name: "See the full funnel" })).toBeVisible();
    await tipsOn(sales);
    const money = await slide(page, "Money");
    await expect(money.getByRole("cell", { name: "JB Elite Philippines" })).toBeVisible();
    await tipsOn(money);
    const ops = await slide(page, "Operations");
    await expect(ops.getByRole("heading", { name: "Machines at risk" })).toBeVisible();
    await expect(ops.getByText("Tickets past the SLA", { exact: true })).toBeVisible();
    await tipsOn(ops);
    const people = await slide(page, "People");
    await expect(people.getByText("Commissions earned", { exact: true })).toBeVisible();
    await tipsOn(people);
  });

  test("CEO-05 filters narrow the view by period, country and product line", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const deck = page.getByRole("region", { name: "Command Deck slides" });
    await expect(deck.getByRole("heading", { name: /4 companies/ })).toBeVisible();
    await pick(page, "Period", "Year");
    await expect(deck.getByRole("heading", { name: new RegExp(`^${new Date().getFullYear()} `) })).toBeVisible();
    await pick(page, "Country", "PH");
    await expect(deck.getByRole("heading", { name: /JB Elite Philippines/ })).toBeVisible();  // company names, not codes (PLAT-23)
    const money = await slide(page, "Money");
    await expect(money.getByRole("cell", { name: "JB Elite Philippines" })).toBeVisible();
    await expect(money.getByRole("cell", { name: "JB Elite Thailand" })).toHaveCount(0);
    await pick(page, "Product line", "Kit");
    await expect(deck.getByText(/Targets are set per rep/)).toBeVisible();
    const sales = await slide(page, "Sales");
    await expect(sales.getByTestId("headline-bookings").getByText("not set")).toBeVisible();
  });

  test("CEO-06 daily digest collects visit and engineer reports without manual reports", async ({ page, request }) => {
    const ceo = await apiAs(request, "usr_ceo");
    const d = (await ceo.get("/dashboard/digest?date=2026-11-28")).body;
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard?digest=2026-11-28");
    const dig = page.getByRole("region", { name: "Daily digest" });
    await expect(dig.getByLabel("Day")).toHaveValue("2026-11-28");
    await expect(dig.getByRole("heading", { name: `Visit reports (${d.visits.length})` })).toBeVisible();
    await expect(dig.getByRole("heading", { name: `Engineer reports (${d.service.length})` })).toBeVisible();
    await expect(dig.getByText(d.highlights[0])).toBeVisible();
    const run = await (await apiAs(request, "usr_admin")).post("/admin/jobs/ceo_daily_digest/run");
    expect(["stored", "refreshed"]).toContain(run.body.result.status);
  });

  test("CEO-07 AI-06 why are sales below target, with recommendations and a citation that opens its record", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    await page.getByLabel("Ask a question").fill("Why are sales below target?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: /against a target of PHP/ })).toBeVisible();
    await expect(page.getByRole("group", { name: "Recommended actions" }).getByRole("listitem").first()).toBeVisible();
    const src = page.getByRole("group", { name: "Sources" }).getByRole("link").first();
    const href = await src.getAttribute("href");
    expect(href).toMatch(/^\/(kpi|sales|logistics|intel)\//);
    await src.click();
    await expect(page).toHaveURL(new RegExp(href.replace(/[/.?]/g, "\\$&") + "$"));
  });

  test("CEO-08 management reports download as Excel and CSV", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const reps = page.getByRole("region", { name: "Management reports" });
    await expect(reps.getByText("Receivables aging")).toBeVisible();
    const [x] = await Promise.all([page.waitForEvent("download"),
      reps.getByRole("button", { name: "Download Pipeline and forecast as Excel" }).click()]);
    expect(x.suggestedFilename()).toMatch(/^pipeline_forecast-.*\.xlsx$/);
    const [c] = await Promise.all([page.waitForEvent("download"),
      reps.getByRole("button", { name: "Download Sales by period as CSV" }).click()]);
    expect(c.suggestedFilename()).toMatch(/\.csv$/);
  });

  test("@mobile CEO-04 performance fits 390 px with its values visible", async ({ page, request }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const sales = await slide(page, "Sales");
    const value = sales.getByTestId("perf-value").first();
    await value.scrollIntoViewIfNeeded();
    await expect(value).toBeVisible();
    await expect(value).toHaveText(/\S/);
    const box = await value.boundingBox();
    expect(box.x + box.width).toBeLessThanOrEqual(390);
    // P21 D: on every slide nothing reaches past the slide (tables scroll inside their own box)
    for (const name of ["Sales", "Money", "Operations", "People"]) {
      const panel = await slide(page, name);
      const over = await panel.evaluate((el) => {
        const right = el.getBoundingClientRect().right + 1;
        return [...el.querySelectorAll("*")].filter((n) => !n.closest(".overflow-x-auto, [role=tablist]") && n.getClientRects().length
          && n.getBoundingClientRect().right > right).map((n) => `${n.tagName}.${n.className}`.slice(0, 80)).slice(0, 5);
      });
      expect(over, name).toEqual([]);
    }
    const pageOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(pageOverflow).toBeLessThanOrEqual(1);
  });
});
