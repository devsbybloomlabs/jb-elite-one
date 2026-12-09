// P3 exit flow through the UI: visit check-in -> recording -> minutes -> action items -> PO matching -> heat map.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");

test.use({ geolocation: { latitude: 14.1952, longitude: 121.1242 }, permissions: ["geolocation"] });

test("P3 SAL-07 SAL-08 SAL-09 SAL-10 SAL-11 visit to minutes to follow-ups to worked PO on the map", async ({ page, request }) => {
  test.setTimeout(90_000);
  const purpose = `P3 flow ${uid()}`;
  await loginAs(page, request, "usr_rep_ph", "/field");
  // plan the visit
  await page.getByRole("button", { name: "Plan visit" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByRole("button", { name: "Customer", exact: true }).click();
  await page.getByPlaceholder("Search customer name or code").last().fill("Laguna");
  await page.getByRole("option", { name: /Laguna Microdevices/ }).click();
  await dlg.getByLabel("Purpose").fill(purpose);
  await dlg.getByRole("button", { name: "Plan visit" }).click();
  await expect(page).toHaveURL(/\/field\/visits\/vis_/);
  const visitUrl = page.url();
  // check in on site
  await expect(page.getByText(/Got your position/)).toBeVisible();
  await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
  await page.getByRole("button", { name: "Check in", exact: true }).click();
  await expect(page.getByText(/at site · \d+ m/)).toBeVisible();
  // record (with consent) -> transcript -> draft minutes
  await page.getByLabel("The customer agreed to this meeting being recorded.").check();
  await page.getByLabel("Upload recording").setInputFiles({ name: "meeting.webm", mimeType: "audio/webm", buffer: Buffer.from("fake-audio") });
  await expect(page.getByText("Minutes of meeting")).toBeVisible();
  await expect(page.getByText(/Prepare a proposal for TH-5800/)).toBeVisible();
  // confirm -> opportunity, tasks, forecast
  await page.getByRole("button", { name: "Confirm and create follow-ups" }).click();
  await expect(page.getByText("Created from this visit")).toBeVisible();
  await expect(page.getByText(/^Task for Paolo Garcia/)).toBeVisible();
  await expect(page.getByText(/^Forecast: TH-5800 x 1/)).toBeVisible();
  // the rep's follow-up task is in Inbox & Tasks and opens the visit
  await page.goto("/comms/tasks");
  await page.getByLabel("Search tasks").fill("Laguna Microdevices: Please follow up");
  await page.getByRole("row").filter({ hasText: "Laguna Microdevices: Please follow up" }).first().click();
  await expect(page).toHaveURL(/\/field\/visits\/vis_/);
  // the customer's PO arrives -> worked deal
  const rep = await apiAs(request, "usr_rep_ph");
  const q = (await rep.post("/quotations", { customer_code: "CUS-0002", lines: [{ sku: "SPR-SUCTION", qty: 2 }] })).body;
  await rep.post(`/quotations/${q.id}/send`);
  const so = (await rep.post(`/quotations/${q.id}/accept`, { customer_po: `PO-${uid()}` })).body.sales_order;
  await page.goto("/field/matching");
  const row = page.getByRole("row").filter({ hasText: so.number });
  await expect(row.getByText("worked")).toBeVisible();
  await row.getByRole("link").first().click();
  await expect(page).toHaveURL(/\/field\/visits\/vis_/);
  // and the account is on the heat map with its recent visit
  await page.goto("/field/map");
  await expect(page.locator(".leaflet-container")).toBeVisible();
  await expect(page.getByText("South Luzon").first()).toBeVisible();
  const mgr = await apiAs(request, "usr_rep_ph");
  const pt = (await mgr.get("/field/map")).body.points.find((p) => p.code === "CUS-0002");
  expect(pt.days_since_visit).toBe(0);
  expect(visitUrl).toContain("/field/visits/");
});
