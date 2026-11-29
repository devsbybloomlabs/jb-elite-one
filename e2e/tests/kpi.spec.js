const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const month = () => new Date().toISOString().slice(0, 7);

/** A fresh JBE-PH order for rep.ph, classified as the given deal type. */
async function deal(request, type) {
  const mgr = await apiAs(request, "usr_salesmgr");
  const c = await mgr.post("/customers", { name: `KPI E2E ${uid()}`, company_id: "JBE-PH", country: "PH", currency: "PHP",
    account_owner_email: "rep.ph@jbelite.demo" });
  await mgr.post(`/customers/${c.body.code}/contacts`, { name: "Buyer", email: `kpi-${uid()}@example.com`, is_primary: true });
  const rep = await apiAs(request, "usr_rep_ph");
  const q = await rep.post("/quotations", { customer_code: c.body.code, lines: [{ sku: "SPR-SUCTION", qty: 1 }] });
  await rep.post(`/quotations/${q.body.id}/send`);
  const a = await rep.post(`/quotations/${q.body.id}/accept`, { customer_po: `PO-${uid()}` });
  const so = a.body.sales_order;
  await mgr.post(`/field/matching/${so.id}/override`, { type, reason: "E2E deal type" });
  return so;
}

/** This month's JBE-PH draft run, recomputed so it holds the newest deals. */
async function draftRun(request) {
  const fin = await apiAs(request, "usr_fin");
  const list = await fin.get(`/kpi/commissions/runs?company_id=JBE-PH&period=${month()}&status=draft`);
  if (list.body.items.length) return (await fin.post(`/kpi/commissions/runs/${list.body.items[0].id}/recompute`)).body;
  const r = await fin.post("/kpi/commissions/runs", { company_id: "JBE-PH", period: month() });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

test.describe("KPI & Commissions", () => {
  test("KPI-01 company dashboard shows sales, service and people measures", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi");
    await expect(page.getByRole("heading", { name: "KPI dashboard" })).toBeVisible();
    for (const t of ["PO value", "Gross profit", "Sales target attainment", "Service tickets", "Attendance"]) {
      await expect(page.getByText(t, { exact: true }).first()).toBeVisible();
    }
    await expect(page.getByRole("heading", { name: "By department" })).toBeVisible();
    await page.getByRole("link", { name: /Paolo Garcia/ }).first().click();
    await expect(page.getByRole("heading", { name: "Paolo Garcia" })).toBeVisible();
    await expect(page.getByText("Last six months")).toBeVisible();
  });

  test("KPI-01 a department head only sees their department", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/kpi/people");
    await expect(page.getByRole("heading", { name: "People" })).toBeVisible();
    await expect(page.getByText("Paolo Garcia")).toBeVisible();
    await expect(page.getByText("Arnel Torres")).toHaveCount(0);
  });

  test("KPI-02 targets against actuals per rep, department and company", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi/targets");
    await expect(page.getByRole("heading", { name: "Targets against actuals" })).toBeVisible();
    for (const h of ["By rep", "By department", "By company"]) await expect(page.getByRole("heading", { name: h })).toBeVisible();
    await expect(page.getByText("KPI targets per person")).toBeVisible();
  });

  test("KPI-03 funnel from visits to gross profit with conversions", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi/funnel");
    const funnel = page.getByRole("region", { name: "Funnel" });
    for (const s of ["Visits", "RFQs", "Quotations", "POs"]) await expect(funnel.getByText(s, { exact: true })).toBeVisible();
    await expect(funnel.getByText("GP margin")).toBeVisible();
    await page.getByLabel("Group by").click();
    await page.getByRole("option", { name: "Company" }).click();
    await expect(page.getByRole("cell", { name: "JBE-PH" })).toBeVisible();
  });

  test("KPI-04 KPI-05 run detail shows worked and windfall treatment per deal, then goes to approval", async ({ page, request }) => {
    const worked = await deal(request, "worked");
    const windfall = await deal(request, "windfall");
    const run = await draftRun(request);
    // prepared by an admin so the finance manager can approve (nobody approves their own request)
    await loginAs(page, request, "usr_admin", `/kpi/commissions/${run.id}`);
    await expect(page.getByRole("heading", { name: new RegExp(run.number) })).toBeVisible();
    await page.getByRole("button", { name: "Recompute" }).click();
    await expect(page.getByText("Recomputed from the current rules")).toBeVisible();
    const rep = page.locator("section", { has: page.getByRole("link", { name: "Paolo Garcia" }) });
    const summary = rep.locator("details summary");
    await expect(summary).toBeVisible();
    if (!(await rep.locator("details").evaluate((d) => d.open))) await summary.click();
    await expect(rep.locator("li", { hasText: worked.number }).getByText(/Worked: \d/)).toBeVisible();
    await expect(rep.locator("li", { hasText: windfall.number }).getByText(/Windfall: .* x /)).toBeVisible();
    await page.getByRole("button", { name: "Add adjustment" }).click();
    await page.getByLabel("Person", { exact: true }).click();
    await page.getByRole("option", { name: /Paolo Garcia/ }).click();
    await page.getByLabel("Amount (PHP)").fill("250");
    await page.getByLabel("Reason").fill("E2E trade show incentive");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await expect(page.getByText("E2E trade show incentive")).toBeVisible();
    await page.getByRole("button", { name: "Submit for approval" }).click();
    await expect(page.getByText("Sent for approval")).toBeVisible();
    await expect(page.getByText("submitted", { exact: true }).first()).toBeVisible();
    // finance (and the CEO above the limit) approve; the run posts and queues payroll
    for (let i = 0; i < 3; i++) {
      const d = await (await apiAs(request, "usr_fin")).get(`/kpi/commissions/runs/${run.id}`);
      if (d.body.approval.status !== "pending") break;
      const who = d.body.approval.steps[d.body.approval.current].role === "ceo" ? "usr_ceo" : "usr_fin";
      const api = await apiAs(request, who);
      expect((await api.post(`/approvals/${d.body.approval.id}/decide`, { approve: true })).status).toBe(200);
    }
    await page.reload();
    await expect(page.getByText(/Posted as JE-PH-/)).toBeVisible();
    await expect(page.getByText(/pending$/).first()).toBeVisible();
  });

  test("KPI-06 engineer response and resolution with trend", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi/performance");
    await page.getByLabel("Show").click();
    await page.getByRole("option", { name: "Engineers" }).click();
    const row = page.getByRole("row", { name: /Arnel Torres/ });
    await expect(row).toBeVisible();
    await expect(row.getByRole("img", { name: /Response minutes/ })).toBeVisible();
  });

  test("KPI-07 incentive report with worked and windfall split, CSV and print", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi/incentives");
    await page.getByLabel("Period").click();
    await page.getByRole("option", { name: "This year" }).click();
    await expect(page.locator("th", { hasText: /^Worked$/ })).toBeVisible();
    await expect(page.locator("th", { hasText: /^Windfall$/ })).toBeVisible();
    await expect(page.getByRole("row", { name: /Paolo Garcia/ })).toBeVisible();
    const dl = page.waitForEvent("download");
    await page.getByRole("button", { name: "CSV" }).click();
    expect((await dl).suggestedFilename()).toMatch(/^incentives-\d{4}\.csv$/);
    await expect(page.getByRole("button", { name: "Print" })).toBeVisible();
  });

  test("KPI-04 reps have no KPI module; the API refuses them", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/");
    await expect(page.getByRole("navigation", { name: "Modules" }).getByRole("link", { name: "KPI & Commissions" })).toHaveCount(0);
    const rep = await apiAs(request, "usr_rep_ph");
    expect((await rep.get("/kpi/commissions/runs")).status).toBe(403);
    expect((await rep.get("/kpi/me")).status).toBe(200);
  });

  test("KPI-04 run list export buttons only for roles with export; People shows target and attainment", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/kpi/commissions");
    await expect(page.getByRole("heading", { name: "Commission runs" })).toBeVisible();
    await expect(page.locator("th", { hasText: /^Run$/ })).toBeVisible();
    await expect(page.getByRole("link", { name: "CSV" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Excel" })).toHaveCount(0);
    await page.goto("/kpi/people");
    await expect(page.locator("th", { hasText: /^Attainment$/ })).toBeVisible();
    await expect(page.locator("th", { hasText: /^Target$/ })).toBeVisible();
    await loginAs(page, request, "usr_fin", "/kpi/commissions");
    await expect(page.getByRole("link", { name: "CSV" })).toBeVisible();
  });

  test("KPI-04 deal breakdown shows whole SO numbers and exact amounts at 390 px @mobile", async ({ page, request }) => {
    test.setTimeout(90_000);
    const so = await deal(request, "worked");
    const run = await draftRun(request);
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAs(page, request, "usr_fin", `/kpi/commissions/${run.id}`);
    const rep = page.locator("section", { has: page.getByRole("link", { name: "Paolo Garcia" }) });
    const summary = rep.locator("details summary");
    await expect(summary).toBeVisible();
    if (!(await rep.locator("details").evaluate((d) => d.open))) await summary.click();
    const num = rep.locator("li", { hasText: so.number }).getByText(so.number, { exact: true });
    await expect(num).toBeVisible();
    const box = await num.boundingBox();
    const li = await rep.locator("li", { hasText: so.number }).boundingBox();
    expect(box.x + box.width).toBeLessThanOrEqual(li.x + li.width + 1);
    // commission amounts keep their centavos
    await expect(rep.locator("p.text-2xl")).toHaveText(/^PHP\s[\d,]+\.\d\d$/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)).toBe(false);
  });

  test("KPI-01 dashboard and run list fit a phone @mobile", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/kpi");
    await expect(page.getByRole("heading", { name: "KPI dashboard" })).toBeVisible();
    await expect(page.getByText("PO value", { exact: true }).first()).toBeVisible();
    const wide = async () => page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    expect(await wide()).toBe(false);
    await page.goto("/kpi/commissions");
    await expect(page.getByRole("heading", { name: "Commission runs" })).toBeVisible();
    expect(await wide()).toBe(false);
  });
});
