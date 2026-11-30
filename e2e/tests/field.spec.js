const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

// 1x1 PNG standing in for the arrival photo
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
const AUDIO = Buffer.from("1a45dfa3-fake-webm-audio");
const PIN = { CUS_0002: { latitude: 14.1951, longitude: 121.1241 }, CUS_0003: { latitude: 14.413, longitude: 120.864 } };

async function planVisit(request, code = "CUS-0003", who = "usr_rep_ph") {
  const api = await apiAs(request, who);
  const r = await api.post("/field/visits", { customer_code: code, purpose: `E2E ${uid()}` });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

async function checkInViaApi(request, vid) {
  const token = (await apiAs(request, "usr_rep_ph")).headers.Authorization;
  const r = await request.post(`${process.env.E2E_API_URL || "http://localhost:8001"}/api/field/visits/${vid}/check-in`, {
    headers: { Authorization: token },
    multipart: { photo: { name: "a.png", mimeType: "image/png", buffer: PNG }, lat: "14.4131", lng: "120.8641", accuracy_m: "10" },
  });
  expect(r.ok()).toBeTruthy();
}

test.describe("Field sales visits", () => {
  test.use({ geolocation: PIN.CUS_0003, permissions: ["geolocation"] });

  test("SAL-07 INT-04 rep checks in on site with GPS and an arrival photo", async ({ page, request }) => {
    const v = await planVisit(request);
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await expect(page.getByAltText("Arrival preview")).toBeVisible();
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/at site · \d+ m/)).toBeVisible();
    await expect(page.getByAltText(/Arrival at/)).toBeVisible();
    await expect(page.getByRole("region", { name: "Visit location" })).toBeVisible();
  });

  test("SAL-07 a check-in far from the customer is flagged off site", async ({ page, request, context }) => {
    await context.setGeolocation({ latitude: 14.6, longitude: 121.0 });
    const v = await planVisit(request);
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/off site · \d+\.\d km/)).toBeVisible();
  });

  test("SAL-08 AI-01 typed notes become draft minutes with next best actions", async ({ page, request }) => {
    const v = await planVisit(request);
    await checkInViaApi(request, v.id);
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await page.getByLabel(/Notes \(instead of/).fill("They need a quotation for 3 units of SKT-QFN-55. Please call the plant director next week.");
    await page.getByRole("button", { name: "Draft minutes from notes" }).click();
    await expect(page.getByText("Minutes of meeting")).toBeVisible();
    await expect(page.getByLabel("Opportunity 1 items")).toHaveValue("SKT-QFN-55 x 3");
    await expect(page.getByText("Next best actions")).toBeVisible();
    await expect(page.getByText(/Send the quotation for SKT-QFN-55/)).toBeVisible();
  });

  test("SAL-08 SAL-09 recording needs consent, then edited minutes create follow-ups", async ({ page, request }) => {
    const v = await planVisit(request);
    await checkInViaApi(request, v.id);
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await expect(page.getByRole("button", { name: "Record meeting" })).toBeDisabled();
    await page.getByLabel("The customer agreed to this meeting being recorded.").check();
    await page.getByLabel("Upload recording").setInputFiles({ name: "meeting.webm", mimeType: "audio/webm", buffer: AUDIO });
    await expect(page.getByLabel("Meeting recording")).toBeVisible();
    await expect(page.getByLabel("Opportunity 1 items")).toHaveValue("KIT-CHG-QFN55 x 4, CON-KLV-0457 x 2");
    await page.getByLabel("Action 1", { exact: true }).fill("Send the purchasing lead the trial report");
    await page.getByRole("button", { name: "Remove forecast 1" }).click();
    await page.getByRole("button", { name: "Confirm and create follow-ups" }).click();
    await expect(page.getByText("Created from this visit")).toBeVisible();
    await expect(page.getByText(/Send the purchasing lead the trial report/).last()).toBeVisible();
    await expect(page.getByText(/^Forecast:/)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Confirm and create follow-ups" })).toHaveCount(0);
  });

  test("SAL-07 a manager sees the rep's visit but cannot check in for them", async ({ page, request }) => {
    const v = await planVisit(request);
    await loginAs(page, request, "usr_salesmgr", `/field/visits/${v.id}`);
    await expect(page.getByText(/Waiting for Paolo Garcia to check in/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Check in", exact: true })).toHaveCount(0);
  });

  test("SAL-07 rep starts a walk-in visit from the visits list", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/field");
    await page.getByRole("button", { name: "Start visit now" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Customer").click();
    await page.getByRole("option", { name: /Cavite Test Services/ }).click();
    await dlg.getByRole("button", { name: "Start" }).click();
    await expect(page).toHaveURL(/\/field\/visits\/vis_/);
    await expect(page.getByRole("heading", { name: "Check in" })).toBeVisible();
  });
});

test.describe("Field sales QA regressions", () => {
  test("SAL-09 removing a quotation request keeps the next one's items; SKUs may contain x", async ({ page, request }) => {
    const v = await planVisit(request);
    await checkInViaApi(request, v.id);
    const rep = await apiAs(request, "usr_rep_ph");
    await rep.put(`/field/visits/${v.id}/minutes`, { summary: "Two requests", opportunities: [
      { title: "First", items: [{ sku: "CBL-GPIB", qty: 4 }] }, { title: "Second", items: [{ sku: "CAL-KIT-TT", qty: 2 }] }] });
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await page.getByRole("button", { name: "Remove opportunity 1" }).click();
    await expect(page.getByLabel("Opportunity 1 items")).toHaveValue("CAL-KIT-TT x 2");
    await page.getByLabel("Opportunity 1 items").fill("HX-100 x 5, EXT-CBL x 1,000");
    await page.getByRole("button", { name: "Save draft" }).click();
    await expect(page.getByText("Draft saved")).toBeVisible();
    const saved = (await rep.get(`/field/visits/${v.id}`)).body.minutes.opportunities;
    expect(saved).toHaveLength(1);
    expect(saved[0].items).toEqual([{ sku: "HX-100", qty: 5 }, { sku: "EXT-CBL", qty: 1000 }]);
  });

  test("SAL-07 rep cancels a planned visit with a reason", async ({ page, request }) => {
    const v = await planVisit(request);
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await page.getByRole("button", { name: "Cancel visit" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Reason").fill("Customer postponed");
    await dlg.getByRole("button", { name: "Cancel visit" }).click();
    await expect(page.getByText("Cancelled: Customer postponed")).toBeVisible();
  });

  test("SAL-11 the new territory dialog sits above the map and its Save is clickable", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/field/map");
    await expect(page.locator(".leaflet-container")).toBeVisible();
    await page.getByRole("button", { name: "New territory" }).click();
    const save = page.getByRole("dialog").getByRole("button", { name: "Save" });
    await expect(save).toBeVisible();
    const box = await save.boundingBox();
    const top = await page.evaluate(({ x, y }) => document.elementFromPoint(x, y)?.closest("[role=dialog]") != null,
      { x: box.x + box.width / 2, y: box.y + box.height / 2 });
    expect(top).toBe(true);
  });

  test("SAL-09 COM-05 a logistics officer's visit task does not open a page they can't see", async ({ page, request }) => {
    await loginAs(page, request, "usr_logofc", "/comms/tasks");
    const row = page.getByRole("row").filter({ hasText: /delivery date/ }).first();
    if (await row.count()) {
      await row.click();
      await expect(page).toHaveURL(/\/comms\/tasks/);
    }
  });

  test("SAL-07 visit rows open with the keyboard", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/field");
    const row = page.getByRole("row").nth(1);
    await row.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/field\/visits\/vis_/);
  });
});

test.describe("Field sales insight", () => {
  test("SAL-10 manager corrects a windfall PO with a reason", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const cust = (await mgr.post("/customers", { name: `E2E Windfall ${uid()}`, company_id: "JBE-PH", country: "PH", currency: "PHP",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    await mgr.post(`/customers/${cust.code}/contacts`, { name: "E2E Buyer", email: `buyer-${uid()}@example.com`, is_primary: true });
    const rep = await apiAs(request, "usr_rep_ph");
    const q = (await rep.post("/quotations", { customer_code: cust.code, lines: [{ sku: "SPR-SUCTION", qty: 1 }] })).body;
    await rep.post(`/quotations/${q.id}/send`);
    const so = (await rep.post(`/quotations/${q.id}/accept`, { customer_po: `PO-${uid()}` })).body.sales_order;
    await loginAs(page, request, "usr_salesmgr", "/field/matching");
    await page.getByRole("group", { name: "Filter by deal type" }).getByRole("button", { name: "Windfall" }).click();
    const row = page.getByRole("row").filter({ hasText: so.number });
    await expect(row.getByText("windfall", { exact: true })).toBeVisible();
    await expect(row.getByText("No visit or forecast")).toBeVisible();
    await row.getByRole("button", { name: "Correct" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Reason").fill("Phone campaign in October");
    await dlg.getByRole("button", { name: "Save" }).click();
    await page.getByRole("group", { name: "Filter by deal type" }).getByRole("button", { name: "Worked" }).click();
    const fixed = page.getByRole("row").filter({ hasText: so.number });
    await expect(fixed.getByText("corrected")).toBeVisible();
    await expect(fixed.getByText("Phone campaign in October")).toBeVisible();
  });

  test("SAL-11 INT-04 heat map shows territories, metrics and missed opportunities", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/field/map");
    await expect(page.getByRole("region", { name: "Customer heat map" })).toBeVisible();
    await expect(page.locator(".leaflet-container")).toBeVisible();
    await expect(page.getByText("South Luzon").first()).toBeVisible();
    await expect(page.getByText(/penetration/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: /Missed opportunities/ })).toBeVisible();
    await page.getByRole("button", { name: "Visits (90d)" }).click();
    await page.getByRole("button", { name: "Missed opportunities" }).click();
    await expect(page.locator(".leaflet-overlay-pane canvas").first()).toBeVisible(); // markers draw on canvas
  });

  test("SAL-11 manager creates a territory", async ({ page, request }) => {
    const name = `E2E Territory ${uid()}`;
    await loginAs(page, request, "usr_salesmgr", "/field/map");
    await page.getByRole("button", { name: "New territory" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill(name);
    await dlg.getByLabel("Search customers").fill("Visayas");
    await dlg.getByLabel(/Visayas Circuit Works/).check();
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText(name)).toBeVisible();
    const mgr = await apiAs(request, "usr_salesmgr");
    const all = (await mgr.get("/field/territories")).body.items;
    await mgr.del(`/field/territories/${all.find((x) => x.name === name).id}`);
    const home = all.find((x) => x.name === "North Luzon and Visayas");
    if (home) await mgr.patch(`/field/territories/${home.id}`, { customer_codes: [...new Set([...home.customer_codes, "CUS-0004"])] });
  });

  test("SAL-12 targets show actuals, forecast and commission per rep", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/field/targets");
    const row = page.getByRole("row").filter({ hasText: "Paolo Garcia" });
    await expect(row).toBeVisible();
    await expect(row.getByText(/% now/)).toBeVisible();
    await page.getByLabel("Period").click();
    await page.getByRole("option", { name: "This year" }).click();
    await expect(page.getByText(/Rates and targets are placeholders/)).toBeVisible();
  });

  test("SAL-12 a rep sees only their own target row", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/field/targets");
    await expect(page.getByRole("row").filter({ hasText: "Paolo Garcia" })).toBeVisible();
    await expect(page.getByRole("row")).toHaveCount(2); // header + one rep
  });
});

test.describe("Field sales on a phone", () => {
  test.use({ geolocation: PIN.CUS_0003, permissions: ["geolocation"] });

  test("@mobile SAL-07 check-in works at phone width", async ({ page, request }) => {
    const v = await planVisit(request);
    await loginAs(page, request, "usr_rep_ph", "/field");
    await page.getByRole("button", { name: new RegExp(v.purpose) }).click();
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/at site/).first()).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
});
