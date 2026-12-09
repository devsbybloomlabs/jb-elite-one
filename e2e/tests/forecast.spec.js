// P7 forecasting and supplier intelligence (Agent A): FCT-01..08, SAL-13, PUR-04, PUR-07, PUR-08.
// Works in far-future periods only its own deals touch, and finds records by unique names (the dev DB is large).
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const farYear = () => String(2040 + Math.floor(Math.random() * 40));
const made = [];

// close the far-future deals each test opens so later runs in the same year start clean
test.afterEach(async ({ request }) => {
  const api = await apiAs(request, "usr_salesmgr");
  while (made.length) await api.patch(`/opportunities/${made.pop()}`, { stage: "lost", lost_reason: "E2E cleanup" });
});

async function newOpp(request, { title, items, close, who = "usr_rep_ph", customer = "CUS-0003" }) {
  const api = await apiAs(request, who);
  const r = await api.post("/opportunities", {
    customer_code: customer, title, value_minor: 0, currency: "PHP", expected_close: close,
    rfq: { items: items.map(([sku, qty]) => ({ sku, qty })) },
  });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  made.push(r.body.id);
  return r.body;
}

async function pick(page, label, option) {
  await page.getByLabel(label, { exact: true }).click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

test.describe("Sales forecast", () => {
  test("FCT-01 FCT-02 FCT-04 SAL-13 forecast by period and product line with best, most likely and worst", async ({ page, request }) => {
    const year = farYear();
    await newOpp(request, { title: `E2E forecast ${uid()}`, items: [["TH-3200", 1], ["KIT-CHG-QFN33", 2]], close: `${year}-05-14` });
    await loginAs(page, request, "usr_salesmgr", "/intel");
    await expect(page.getByRole("heading", { name: "Sales forecast" })).toBeVisible();
    await pick(page, "Period", "Quarter");
    await page.getByLabel("Period containing").fill(`${year}-05-01`);
    await pick(page, "View by", "Product line");
    const totals = page.getByTestId("forecast-totals");
    await expect(totals.getByText("Most likely")).toBeVisible();
    await expect(totals.getByText("Best case")).toBeVisible();
    await expect(totals.getByText("Worst case")).toBeVisible();
    await expect(page.getByRole("cell", { name: "Handler", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Kit", exact: true })).toBeVisible();
    await expect(page.getByText(`Apr 1, ${year} to Jun 30, ${year}`)).toBeVisible();  // dates in words (PLAT-23)
    const dl = page.waitForEvent("download");
    await page.getByRole("button", { name: "CSV" }).click();
    expect((await dl).suggestedFilename()).toBe(`forecast-quarter-${year}-04-01-product_line.csv`);
  });

  test("FCT-07 FCT-08 forecast method and accuracy against past snapshots", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/intel");
    const card = page.getByTestId("forecast-method");
    await expect(card).toBeVisible();
    await expect(card.getByText(/closed deals \(\d+ won, \d+ lost\); the history model takes over at \d+/)).toBeVisible();
    await expect(page.getByRole("region", { name: "Forecast accuracy" })).toBeVisible();
  });

  test("FCT-03 closing probability and predicted PO date with the reasons", async ({ page, request }) => {
    const title = `E2E closing ${uid()}`;
    const opp = await newOpp(request, { title, items: [["CON-KLV-0457", 4]], close: `${farYear()}-02-10` });
    const nesting = [];
    page.on("console", (m) => { if (m.type() === "error" && /descendant of|validateDOMNesting/.test(m.text())) nesting.push(m.text()); });
    await loginAs(page, request, "usr_salesmgr", `/intel/deals?opp=${opp.id}`);
    await expect(page.getByText("Showing one deal.")).toBeVisible();
    await expect(page.getByText(title)).toBeVisible();
    await expect(page.getByText(/Stage RFQ received: 30% base probability/).first()).toBeVisible();
    await page.getByRole("row").filter({ hasText: title }).locator("summary").click();  // the full list of reasons opens from the first one
    await expect(page.getByText(`Expected close set to ${new Date(`${opp.expected_close}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" })}`).locator("visible=true").first()).toBeVisible();
    await expect(page.getByText(/^(History model|Weighted pipeline)$/)).toBeVisible();
    expect(nesting, "no invalid HTML nesting on the deals page").toEqual([]);
  });

  test("FCT-05 shortfall against target with recommended actions that become tasks", async ({ page, request }) => {
    const year = farYear();
    const opp = await newOpp(request, { title: `E2E shortfall ${uid()}`, items: [["SPR-HEATER", 2]], close: `${year}-03-10` });
    await loginAs(page, request, "usr_salesmgr", "/intel/shortfalls");
    await pick(page, "Period", "Year");
    await page.getByLabel("Period containing").fill(`${year}-06-01`);
    const card = page.locator("section", { has: page.getByRole("heading", { name: "Paolo Garcia" }) });
    await expect(card.getByText(/short$/)).toBeVisible();
    const action = card.locator("label", { hasText: opp.number });
    await expect(action).toBeVisible();
    for (const box of await card.getByRole("checkbox").all()) await box.uncheck();
    await action.getByRole("checkbox").check();
    await card.getByRole("button", { name: "Create tasks" }).click();
    await expect(page.getByText(/1 task created for Paolo Garcia|already created for this period|Sent for review/)).toBeVisible();
  });

  test("FCT-06 cross-sell candidate becomes one opportunity", async ({ page, request }) => {
    const api = await apiAs(request, "usr_salesmgr");
    const list = await api.get("/intel/cross-sell?type=spares&limit=200");
    const cand = list.body.items.find((c) => !c.opportunity);
    test.skip(!cand, "no open spares candidate in this database");
    await loginAs(page, request, "usr_salesmgr", `/intel/cross-sell?key=${encodeURIComponent(cand.key)}`);
    await expect(page.getByText("Showing one candidate.")).toBeVisible();
    await expect(page.getByText(cand.reason)).toBeVisible();
    await page.getByRole("button", { name: "Create opportunity" }).click();
    await expect(page.getByText(/Opportunity OPP-\S+ created/)).toBeVisible();
    await expect(page.getByRole("link", { name: /^OPP-/ })).toBeVisible();
    const again = await api.post(`/intel/cross-sell/${encodeURIComponent(cand.key)}/opportunity`);
    expect(again.body.created).toBe(false);
  });
});

test.describe("Supplier intelligence", () => {
  test("PUR-04 PUR-07 PUR-08 supplier scorecards, delay buffers and recurring delay flags", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    expect((await admin.post("/admin/jobs/supplier_performance_check/run")).status).toBe(200);
    await loginAs(page, request, "usr_purmgr", "/purchasing/scorecards");
    await expect(page.getByRole("heading", { name: "Scorecards", exact: true })).toBeVisible();
    const row = page.getByRole("row", { name: /Socket Dynamics/ });
    await expect(row.getByText(/^\+\d+ days$/)).toBeVisible();
    await expect(row.getByText(/^[ABC]$/)).toBeVisible();
    const flags = page.getByTestId("supplier-flags");
    await expect(flags.getByText("Late deliveries").first()).toBeVisible();
    await expect(flags.locator("li", { hasText: "Socket Dynamics" }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Customer scorecards" })).toBeVisible();
  });
});
