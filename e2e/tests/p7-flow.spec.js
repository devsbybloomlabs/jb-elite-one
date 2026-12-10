// P7 exit flow through the UI: new pipeline data moves the forecast -> the shortfall action becomes a task -> a machine
// export is uploaded and diagnosed remotely -> the CEO sees the forecast on the dashboard, the daily digest, and an
// Ask the AI answer whose citation opens the record behind it.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, loginFullDashboard, uid } = require("../support/helpers");

const farYear = () => String(2040 + Math.floor(Math.random() * 40));

/** TH-3200 export layout (date,time,tested,jam_count,alarms), one row per 4 hours ending now. */
function th3200Csv(rows = 12) {
  const lines = ["date,time,tested,jam_count,alarms"];
  const start = Date.now() - rows * 4 * 3600 * 1000;
  for (let i = 0; i < rows; i += 1) {
    const iso = new Date(start + i * 4 * 3600 * 1000).toISOString();
    lines.push(`${iso.slice(0, 10)},${iso.slice(11, 16)},${8000 + i * 10},${3 + (i % 3)},${i % 3 === 0 ? "E-201" : ""}`);
  }
  return Buffer.from(`${lines.join("\n")}\n`);
}

test("P7 flow FCT-05 FCT-07 MAI-01 MAI-03 MAI-06 CEO-02 CEO-06 CEO-07: forecast to action, machine diagnosis, CEO view", async ({ page, request }) => {
  test.setTimeout(180_000);
  const year = farYear();
  const rep = await apiAs(request, "usr_rep_ph");
  const mgr = await apiAs(request, "usr_salesmgr");
  const forecastFor = async () => (await mgr.get(`/intel/forecast?period=year&start=${year}-06-01&dimension=rep`)).body;

  // 1. FCT-07: a new RFQ in the pipeline moves the forecast with no manual step
  const before = await forecastFor();
  const opp = await rep.post("/opportunities", {
    customer_code: "CUS-0003", title: `P7 flow ${uid()}`, value_minor: 0, currency: "PHP", expected_close: `${year}-03-10`,
    rfq: { items: [{ sku: "SPR-HEATER", qty: 3 }] },
  });
  expect(opp.status, JSON.stringify(opp.body)).toBe(200);
  try {
    const after = await forecastFor();
    expect(after.totals.weighted_minor).toBeGreaterThan(before.totals.weighted_minor);

    // 2. FCT-05: the rep's shortfall lists the deal as an action and the manager turns it into a task
    await loginAs(page, request, "usr_salesmgr", "/intel/shortfalls");
    await page.getByLabel("Period", { exact: true }).click();
    await page.getByRole("option", { name: "Year", exact: true }).click();
    await page.getByLabel("Period containing").fill(`${year}-06-01`);
    const card = page.locator("section", { has: page.getByRole("heading", { name: "Paolo Garcia" }) });
    const action = card.locator("label", { hasText: opp.body.number });
    await expect(action).toBeVisible();
    for (const box of await card.getByRole("checkbox").all()) await box.uncheck();
    await action.getByRole("checkbox").check();
    await card.getByRole("button", { name: "Create tasks" }).click();
    await expect(page.getByText(/1 task created for Paolo Garcia|already open|already created for this period|Sent for review/)).toBeVisible();
  } finally {
    await mgr.patch(`/opportunities/${opp.body.id}`, { stage: "lost", lost_reason: "E2E cleanup" });
  }

  // 3. MAI-01 MAI-03 MAI-06: the service manager uploads a machine export and gets a remote diagnosis
  const svc = await apiAs(request, "usr_svcmgr");
  const fleet = (await svc.get("/service/machines?q=TH-3200-0")).body.items;
  const machine = fleet.find((i) => /TH-3200/.test(i.model)) || fleet[0];
  expect(machine).toBeTruthy();
  await loginAs(page, request, "usr_svcmgr", `/service/machines/${machine.serial_no}`);
  await page.getByLabel("Export file (CSV)").setInputFiles({ name: "p7-flow.csv", mimeType: "text/csv", buffer: th3200Csv() });
  await page.getByRole("button", { name: "Upload data" }).click();
  await expect(page.getByText(/Read 12 rows/)).toBeVisible();
  await page.getByRole("button", { name: "Run diagnosis" }).click();
  await expect(page.getByText("Diagnosis ready")).toBeVisible();
  const diag = page.getByRole("region", { name: "Remote diagnosis" });
  await expect(diag.getByRole("heading", { name: "Likely root causes" })).toBeVisible();
  await expect(diag.getByRole("link", { name: new RegExp(`${machine.serial_no} \\(`) })).toBeVisible();

  // 4. CEO-02 CEO-06 CEO-07: the CEO sees headline numbers with forecasts, today's digest, and a cited answer
  // P21 D: the Full view is four slides; Bookings is on the Sales slide
  await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
  await page.getByRole("tablist", { name: "Slides" }).getByRole("tab", { name: "Sales", exact: true }).click();
  await expect(page.getByRole("tabpanel", { name: "Sales" }).getByText("Bookings", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Daily digest" })).toBeVisible();
  await page.getByLabel("Ask a question").fill("Why are sales below target?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: /against a target of PHP/ })).toBeVisible();
  const src = page.getByRole("group", { name: "Sources" }).getByRole("link").first();
  const href = await src.getAttribute("href");
  await src.click();
  await expect(page).toHaveURL(new RegExp(href.replace(/[/.?]/g, "\\$&") + "$"));
});
