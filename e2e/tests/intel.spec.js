// P7 competitor and market intelligence through the UI: competitor database and installed base (CMI-01), changes and
// visit notes feeding it (CMI-02), comparison sheets (CMI-03), competitor analysis (CMI-04), market trends and the mock
// feed (CMI-05, INT-09), markets by country (CMI-06), target accounts (CMI-07) and AI analyst briefs (AI-04).
// One reusable "E2E Rival" competitor holds this spec's equipment (unique models per run), so runs don't pile up cards.
const { test, expect } = require("@playwright/test");
const { API, apiAs, loginAs, uid } = require("../support/helpers");

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
const MGR = "usr_salesmgr";
const CUSTOMER = { code: "CUS-0003", name: "Cavite Test Services" };
const RIVAL = { name: "E2E Rival Handling", brand: "E2ERival" };

async function rival(api) {
  const list = (await api.get(`/intel/competitors?q=${encodeURIComponent(RIVAL.name)}`)).body.items;
  if (list.length) return list[0];
  const r = await api.post("/intel/competitors", {
    name: RIVAL.name, brands: [RIVAL.brand], hq_country: "KR", strengths: ["Low price"],
    weaknesses: ["Slow spare parts in the region"], pricing_notes: "About 15% under list", performance_notes: "Jams after a year",
  });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

async function addEquipment(api, competitorId, model, qty = 3) {
  const r = await api.post("/intel/competitor-equipment", { customer_code: CUSTOMER.code, competitor_id: competitorId, model, qty });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

const model = () => `RV-${uid().toUpperCase()}`;

test.describe("P7 competitor and market intelligence", () => {
  test("CMI-01 manager sees competitors, adds one, and finds equipment by brand and model", async ({ page, request }) => {
    const api = await apiAs(request, MGR);
    const c = await rival(api);
    const m = model();
    await addEquipment(api, c.id, m, 4);
    await loginAs(page, request, MGR, "/intel/competitors");
    await expect(page.getByRole("heading", { name: "Competitors", exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: /Nordtek Handling/ })).toBeVisible();
    await page.getByLabel("Search installed base").fill(m);
    const row = page.getByRole("row", { name: new RegExp(m) });
    await expect(row).toContainText(CUSTOMER.name);
    await expect(row).toContainText(`${RIVAL.brand} ${m}`);
    // new competitor through the form, then removed again so runs don't add cards
    const name = `E2E Temp Rival ${uid()}`;
    await page.getByRole("button", { name: "New competitor" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill(name);
    await dlg.getByLabel("Brands").fill(`Temp${uid()}`);
    await dlg.getByLabel("Strengths (one per line)").fill("Cheap\nFast delivery");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page).toHaveURL(/\/intel\/competitors\/cmp_/);
    await expect(page.getByRole("heading", { name })).toBeVisible();
    await expect(page.getByText("Fast delivery")).toBeVisible();
    const id = page.url().split("/").pop();
    const admin = await apiAs(request, "usr_admin");
    expect((await admin.del(`/intel/competitors/${id}`)).status).toBe(200);
  });

  test("CMI-02 quantity change and removal show in the installed base history", async ({ page, request }) => {
    const api = await apiAs(request, MGR);
    const c = await rival(api);
    const m = model();
    await addEquipment(api, c.id, m, 3);
    await loginAs(page, request, MGR, "/intel/competitors");
    await page.getByLabel("Search installed base").fill(m);
    await page.getByRole("button", { name: `Change quantity of ${RIVAL.brand} ${m} at ${CUSTOMER.name}` }).click();
    await page.getByRole("dialog").getByLabel("Quantity").fill("5");
    await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Quantity updated")).toBeVisible();
    await expect(page.getByRole("list", { name: "Installed base changes" })).toContainText(`3 to 5 x ${RIVAL.brand} ${m}`);
    await page.getByRole("button", { name: `Mark ${RIVAL.brand} ${m} at ${CUSTOMER.name} removed` }).click();
    await page.getByRole("dialog").getByLabel("Reason").fill("Replaced by our TH-5800");
    await page.getByRole("dialog").getByRole("button", { name: "Mark removed" }).click();
    await expect(page.getByText("Marked as removed")).toBeVisible();
    await expect(page.getByRole("list", { name: "Installed base changes" })).toContainText(`removed 5 x ${RIVAL.brand} ${m}`);
    await expect(page.getByRole("row", { name: new RegExp(m) })).toHaveCount(0);
  });

  test("CMI-02 visit notes are read into the installed base once", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    await rival(mgr);
    const m = model();
    // a rep visits, checks in and types notes that mention the competitor
    const rep = await apiAs(request, "usr_rep_ph");
    const v = (await rep.post("/field/visits", { customer_code: CUSTOMER.code, purpose: `E2E intel ${uid()}` })).body;
    const ci = await request.post(`${API}/field/visits/${v.id}/check-in`, {
      headers: rep.headers,
      multipart: { photo: { name: "a.png", mimeType: "image/png", buffer: PNG }, lat: "14.4131", lng: "120.8641", accuracy_m: "10" },
    });
    expect(ci.ok()).toBeTruthy();
    const n = await rep.post(`/field/visits/${v.id}/notes`, { notes: `Toured the test floor. They run 6 ${RIVAL.brand} ${m} handlers on the QFN line.` });
    expect(n.status, JSON.stringify(n.body)).toBe(200);
    await loginAs(page, request, MGR, "/intel/competitors");
    await page.getByLabel("Search visits").fill(v.number);
    const item = page.getByRole("list", { name: "Visits" }).getByRole("listitem").filter({ hasText: v.number });
    await item.getByRole("button", { name: "Read for competitors" }).click();
    await expect(page.getByText("1 installed-base change(s) recorded")).toBeVisible();
    await expect(item).toContainText("Recorded: 1 change(s)");
    await page.getByLabel("Search installed base").fill(m);
    const row = page.getByRole("row", { name: new RegExp(m) });
    await expect(row).toContainText("6");
    await expect(row.getByRole("link", { name: "visit" })).toHaveAttribute("href", `/field/visits/${v.id}`);
    // reading the same visit again changes nothing
    const again = await mgr.post(`/intel/competitor-equipment/from-visit/${v.id}`);
    expect(again.body.status).toBe("applied");
    expect((await mgr.get(`/intel/competitor-equipment?q=${m}`)).body.total).toBe(1);
  });

  test("CMI-03 comparison sheet shows the spec table and an AI summary", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/intel/comparison?ours=TH-5800&theirs=NX-700");
    await expect(page.getByRole("heading", { name: "JB Elite TH-5800 vs Nordtek NX-700" })).toBeVisible();
    const tput = page.getByRole("row", { name: /Throughput/ });
    await expect(tput).toContainText("9,500");
    await expect(tput).toContainText("Ours");
    await expect(page.getByRole("row", { name: /Temperature span/ })).toContainText("Theirs");
    await expect(page.getByText(/TH-5800 leads Nordtek NX-700 on \d+ of \d+ measured specs/)).toBeVisible();
    await expect(page.getByText("Placeholder specs until JB Elite confirms the figures.")).toBeVisible();
    await page.getByRole("list", { name: "Sources" }).getByRole("link", { name: /Nordtek Handling/ }).click();
    await expect(page).toHaveURL(/\/intel\/competitors\/cmp_/);
  });

  test("CMI-04 competitor analysis shows strengths, weaknesses, pricing, performance and units", async ({ page, request }) => {
    const api = await apiAs(request, MGR);
    const c = await rival(api);
    await addEquipment(api, c.id, model(), 2);
    await loginAs(page, request, MGR, `/intel/competitors/${c.id}`);
    await expect(page.getByRole("heading", { name: RIVAL.name })).toBeVisible();
    await expect(page.getByText("Low price")).toBeVisible();
    await expect(page.getByText("Slow spare parts in the region")).toBeVisible();
    await expect(page.getByText("About 15% under list")).toBeVisible();
    await expect(page.getByText("Jams after a year")).toBeVisible();
    await expect(page.getByRole("list", { name: "Accounts with their equipment" })).toContainText(CUSTOMER.name);
  });

  test("CMI-05 INT-09 market trends come from the feed and refresh without duplicates", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/intel/markets");
    await expect(page.getByRole("heading", { name: "Markets", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Check feeds" }).click();
    await expect(page.getByText("Feed checked: 0 new signal(s)")).toBeVisible();
    const signals = page.getByRole("list", { name: "Market signals" });
    await expect(signals).toContainText("Penang OSAT adds a second test floor");
    await expect(page.getByText(/Public news \(mock\) \(unlicensed\)/)).toBeVisible();
    await page.getByLabel("Kind").click();
    await page.getByRole("option", { name: "New technologies" }).click();
    await expect(signals).toContainText("Vision-based jam detection");
    await expect(signals).not.toContainText("Penang OSAT");
  });

  test("CMI-06 markets by country flag untapped countries with potential", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/intel/markets");
    const my = page.getByRole("row", { name: /Malaysia/ });
    await expect(my).toContainText("Untapped");
    await expect(my).toContainText("PHP");
    await expect(page.getByRole("row", { name: /Philippines/ })).not.toContainText("Untapped");
    await expect(page.getByText(/per factory/)).toBeVisible();
  });

  test("CMI-07 target accounts are ranked with a penetration plan and evidence", async ({ page, request }) => {
    const api = await apiAs(request, MGR);
    await rival(api);
    const nesting = [];
    page.on("console", (m) => { if (m.type() === "error" && /descendant of|validateDOMNesting/.test(m.text())) nesting.push(m.text()); });
    await loginAs(page, request, MGR, "/intel/targets");
    const list = page.getByRole("list", { name: "Ranked target accounts" });
    await expect(list.getByRole("listitem").first()).toContainText("#1");
    await expect(list).toContainText("Penetration plan");
    await page.getByLabel("Competitor").click();
    await page.getByRole("option", { name: RIVAL.name }).click();
    const top = list.locator("> li").first();
    await expect(top).toContainText(CUSTOMER.name);
    await expect(top).toContainText("Lead with their pain point: Slow spare parts in the region");
    await expect(top.getByRole("list", { name: `Evidence for ${CUSTOMER.name}` }).getByRole("link").first()).toBeVisible();
    expect(nesting, "no invalid HTML nesting on the targets page").toEqual([]);
  });

  test("AI-04 analyst writes a competitor brief whose citations open the records", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/intel/briefs");
    await expect(page.getByRole("heading", { name: "Market research briefs" })).toBeVisible();
    await page.getByLabel("Competitor", { exact: true }).click();
    await page.getByRole("option", { name: "Nordtek Handling" }).click();
    await page.getByRole("button", { name: "Write brief" }).click();
    await expect(page.getByText("Brief ready")).toBeVisible();
    await expect(page).toHaveURL(/\/intel\/briefs\?id=brf_/);
    const brief = page.getByRole("article", { name: "Brief" });
    await expect(brief.getByRole("heading", { name: "Competitor brief: Nordtek Handling" })).toBeVisible();
    await expect(brief.getByRole("heading", { name: "Installed base" })).toBeVisible();
    await expect(brief.getByRole("heading", { name: "Strengths and weaknesses" })).toBeVisible();
    await brief.getByRole("list", { name: "Sources for Installed base" }).getByRole("link", { name: /Nordtek Handling/ }).first().click();
    await expect(page).toHaveURL(/\/intel\/competitors\/cmp_/);
    await expect(page.getByRole("heading", { name: "Nordtek Handling" })).toBeVisible();
  });
});
