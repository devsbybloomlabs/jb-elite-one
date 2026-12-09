// P7 CEO view: headline against target and forecast, operations, performance, filters, daily digest,
// Ask the AI with cited records and the management report exports.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, loginFullDashboard } = require("../support/helpers");

async function pick(page, label, option) {
  await page.getByLabel(label, { exact: true }).click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

test.describe("P7 CEO view", () => {
  test("CEO-02 headline shows bookings, revenue, gross profit and cash against target and AI forecast", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const head = page.getByRole("region", { name: "Headline against target and forecast" });
    for (const k of ["bookings", "revenue", "gross_profit", "cash"]) {
      await expect(head.getByTestId(`headline-${k}`)).toBeVisible();
    }
    const bookings = head.getByTestId("headline-bookings");
    await expect(bookings.getByText("Target", { exact: true })).toBeVisible();
    await expect(bookings.getByText("AI forecast", { exact: true })).toBeVisible();
    await expect(bookings.getByText(/vs target/)).toBeVisible();
    await expect(head.getByTestId("headline-cash").getByText("Floor", { exact: true })).toBeVisible();
  });

  test("CEO-03 operations: quotations, POs, deliveries, delayed orders, collections, receivables, payables", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const ops = page.getByRole("region", { name: "Operations" });
    for (const t of ["Open quotations", "Purchase orders", "Deliveries", "Collections this period", "Receivables", "Payables"]) {
      await expect(ops.getByText(t, { exact: true })).toBeVisible();
    }
    await expect(ops.getByRole("heading", { name: /Delayed orders \(\d+\)/ })).toBeVisible();
  });

  test("CEO-04 performance: conversion, service, machines, competitors, KPIs, country and company", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const perf = page.getByRole("region", { name: "Performance" });
    // P11.1: one subject per tab, at most four headline figures, each with an info tip
    for (const [tab, h] of [["Sales conversion", "Visit conversion"], ["Service", "Machine and service issues"],
      ["KPIs and commissions", "KPIs and commissions"], ["Machines", "Machines at risk"], ["Competitors", "Competitor opportunities"],
      ["By company", "Country and company performance"]]) {
      await perf.getByRole("tab", { name: tab, exact: true }).click();
      await expect(perf.getByRole("heading", { name: h })).toBeAttached();
      const panel = perf.getByRole("tabpanel");
      expect(await panel.getByTestId("perf-value").count()).toBeLessThanOrEqual(4);
      expect(await panel.locator("[data-metric]").count()).toEqual(await panel.locator("[data-metric] [data-infotip]").count());
    }
    await expect(perf.getByRole("cell", { name: "JB Elite Philippines" })).toBeVisible();
  });

  test("CEO-05 filters narrow the view by period, country and product line", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const head = page.getByRole("region", { name: "Headline against target and forecast" });
    await expect(head.getByRole("heading", { name: /4 companies/ })).toBeVisible();
    await pick(page, "Period", "Year");
    await expect(head.getByRole("heading", { name: new RegExp(`^${new Date().getFullYear()} `) })).toBeVisible();
    await pick(page, "Country", "PH");
    await expect(head.getByRole("heading", { name: /JBE-PH/ })).toBeVisible();
    const perf = page.getByRole("region", { name: "Performance" });
    await perf.getByRole("tab", { name: "By company" }).click();
    await expect(perf.getByRole("cell", { name: "JB Elite Philippines" })).toBeVisible();
    await expect(perf.getByRole("cell", { name: "JB Elite Thailand" })).toHaveCount(0);
    await pick(page, "Product line", "kit");
    await expect(head.getByText(/Targets are set per rep/)).toBeVisible();
    await expect(head.getByTestId("headline-bookings").getByText("not set")).toBeVisible();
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
    const perf = page.getByRole("region", { name: "Performance" });
    await perf.getByRole("tab", { name: "Sales conversion" }).click();
    const value = perf.getByTestId("perf-value").first();
    await perf.scrollIntoViewIfNeeded();
    await expect(value).toBeVisible();
    await expect(value).toHaveText(/\S/);
    const box = await value.boundingBox();
    expect(box.x + box.width).toBeLessThanOrEqual(390);
    // nothing in the Performance card reaches past the card (the card clips, so the page itself would not scroll)
    const over = await perf.evaluate((el) => {
      const right = el.getBoundingClientRect().right + 1;
      return [...el.querySelectorAll("*")].filter((n) => !n.closest(".overflow-x-auto") && n.getBoundingClientRect().right > right)
        .map((n) => `${n.tagName}.${n.className}`.slice(0, 80)).slice(0, 5);
    });
    expect(over).toEqual([]);
    const pageOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(pageOverflow).toBeLessThanOrEqual(1);
  });
});
