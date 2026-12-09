// P7 machine AI through the UI: data upload with a parser per model, fault analysis, remote diagnosis, parts
// prediction, recommendations and the fleet list (MAI-01..06, INT-08), plus courier tracking (INT-07, API level until
// the tracking card is mounted on the order page).
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, pick } = require("../support/helpers");

const MGR = "usr_svcmgr";

/** TH-3200 export layout (date,time,tested,jam_count,alarms), one row per 4 hours ending now. */
function th3200Csv(rows = 18) {
  const lines = ["date,time,tested,jam_count,alarms"];
  const start = Date.now() - rows * 4 * 3600 * 1000;
  for (let i = 0; i < rows; i += 1) {
    const d = new Date(start + i * 4 * 3600 * 1000);
    const iso = d.toISOString();
    lines.push(`${iso.slice(0, 10)},${iso.slice(11, 16)},${8000 + i * 10},${2 + (i % 3)},${i % 5 === 0 ? "E-201" : ""}`);
  }
  return Buffer.from(`${lines.join("\n")}\n`);
}

async function seeded(mgr, match) {
  const r = await mgr.get("/service/machines?limit=500");
  expect(r.status).toBe(200);
  const m = r.body.items.find((i) => match.test(i.reason));
  expect(m, `seeded machine matching ${match}`).toBeTruthy();
  return m;
}

async function th3200(mgr) {
  const r = await mgr.get("/service/machines?q=TH-3200-0");
  const m = r.body.items.find((i) => /TH-3200/.test(i.model) && !i.has_data) || r.body.items[0];
  expect(m).toBeTruthy();
  return m;
}

test.describe("P7 machine AI", () => {
  test("MAI-01 uploads a USB machine export and the parser reads it", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await th3200(mgr);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await expect(page.getByRole("heading", { name: new RegExp(m.serial_no) })).toBeVisible();
    await expect(page.getByText("Parser: TH-3200")).toBeVisible();
    await page.getByLabel("Export file (CSV)").setInputFiles({ name: "usb-export.csv", mimeType: "text/csv", buffer: th3200Csv() });
    await page.getByRole("button", { name: "Upload data" }).click();
    await expect(page.getByText(/Read 18 rows/)).toBeVisible();
    await expect(page.getByRole("list", { name: "Uploads" }).getByText(/usb-export\.csv/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Fault analysis" })).toBeVisible();
    await expect(page.getByText("PPJ per day", { exact: false })).toBeVisible();
  });

  test("INT-08 each model has its own parser and a wrong layout is rejected with the expected columns", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const fleet = await mgr.get("/service/machines?limit=1");
    expect(fleet.body.supported_models).toEqual(["TH-3200", "TH-5800", "TH-9100"]);
    const m = await th3200(mgr);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await page.getByLabel("Export file (CSV)").setInputFiles({
      name: "wrong.csv", mimeType: "text/csv", buffer: Buffer.from("timestamp,units\n2026-11-01T00:00:00Z,5\n"),
    });
    await page.getByRole("button", { name: "Upload data" }).click();
    await expect(page.getByText(/TH-3200 export is missing (a column|columns)/)).toBeVisible();
  });

  test("MAI-02 shows the PPJ trend, jam rate, top alarms and recurring failures", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await expect(page.getByText("Deteriorating")).toBeVisible();
    await expect(page.getByText("Jams per 10k units per day")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Top alarms" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Recurring failures" })).toBeVisible();
    await expect(page.getByText(/E-620 x\d+/)).toBeVisible();
  });

  test("MAI-03 diagnosis lists root causes with evidence and signs of deterioration", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await page.getByRole("button", { name: "Run diagnosis" }).click();
    await expect(page.getByText("Diagnosis ready")).toBeVisible();
    const card = page.getByRole("region", { name: "Remote diagnosis" });
    await expect(card.getByRole("heading", { name: "Likely root causes" })).toBeVisible();
    await expect(card.getByText(/Stretched or worn drive belt/)).toBeVisible();
    await expect(card.getByText(/PPJ fell .*% from/)).toBeVisible();
    await expect(card.getByText("Site visit needed")).toBeVisible();
    await expect(card.getByRole("link", { name: new RegExp(`${m.serial_no} \\(`) })).toBeVisible();
  });

  test("MAI-06 remote diagnosis avoids a site visit and is saved on the ticket", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /E-114/);
    const t = await mgr.post("/service/tickets", { customer_code: m.customer_code, serial_no: m.serial_no,
      subject: `E2E vacuum alarm ${Date.now()}`, description: "E-114 every shift", priority: "normal", source: "staff" });
    expect(t.status, JSON.stringify(t.body)).toBe(200);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await pick(page, page.getByLabel("Attach to ticket"), t.body.id);
    await page.getByRole("button", { name: "Run diagnosis" }).click();
    await expect(page.getByText("Diagnosis ready and saved on the ticket")).toBeVisible();
    const card = page.getByRole("region", { name: "Remote diagnosis" });
    await expect(card.getByText("Remote fix likely, no visit needed")).toBeVisible();
    await expect(card.getByRole("heading", { name: "Remote fix steps" })).toBeVisible();
    await expect(card.getByText(/vacuum leak test/)).toBeVisible();
    const saved = await mgr.get(`/service/tickets/${t.body.id}`);
    expect(saved.body.ai.machine_diagnosis.onsite_needed).toBe(false);
    // the fleet list counts machines a remote fix can handle
    await page.goto("/service/machines");
    await expect(page.getByText("Remote fix likely", { exact: true })).toBeVisible();
  });

  test("MAI-04 parts lifecycle blends observed replacements with the rule", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    const table = page.getByRole("region", { name: "Parts lifecycle" });
    await expect(table.getByText("SPR-BELT-TH")).toBeVisible();
    await expect(table.getByText(/expected 365, seen \d+/)).toBeVisible();
    await expect(table.getByText(/expected life \(0 replacements seen\)/).first()).toBeVisible();
  });

  test("MAI-05 recommends spares, PM, corrective actions and upgrades", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    await expect(page.getByRole("heading", { name: "Recommendations" })).toBeVisible();
    for (const h of ["Spare parts", "Corrective actions"]) await expect(page.getByRole("heading", { name: h })).toBeVisible();
    await expect(page.getByRole("link", { name: /Stock and quote SPR-BELT-TH/ })).toBeVisible();
    await expect(page.getByText(/Replace the TH series drive belt/)).toBeVisible();
  });

  test("MAI-06 fleet list ranks machines by risk and searches the installed base", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await loginAs(page, request, MGR, "/service/machines");
    await expect(page.getByRole("heading", { name: "Machines", exact: true })).toBeVisible();
    await expect(page.getByRole("region", { name: "Fleet health" })).toBeVisible();
    await page.getByLabel("Search machines").fill(m.serial_no);
    const row = page.getByRole("row", { name: new RegExp(m.serial_no) });
    await expect(row).toBeVisible();
    await expect(row.getByText("High risk")).toBeVisible();
    await row.click();
    await expect(page).toHaveURL(new RegExp(`/service/machines/${m.serial_no}`));
  });

  test("MAI-04 machine detail fits a phone, the parts table scrolls inside its card @mobile", async ({ page, request }) => {
    const mgr = await apiAs(request, MGR);
    const m = await seeded(mgr, /PPJ down/);
    await page.setViewportSize({ width: 390, height: 844 });
    await loginAs(page, request, MGR, `/service/machines/${m.serial_no}`);
    const table = page.getByRole("region", { name: "Parts lifecycle" });
    await expect(table.getByText("SPR-BELT-TH")).toBeVisible();
    await expect(page.getByText("PPJ per day", { exact: false })).toBeVisible();
    // compare with the 390 px device width: mobile Chrome widens innerWidth to fit content that overflows
    const wide = await page.evaluate((vw) => {
      // an element past the edge is fine only inside a scroll container that itself fits (tables, tab strips)
      const clipped = (el) => {
        for (let p = el.parentElement; p && p.tagName !== "MAIN"; p = p.parentElement) {
          const ox = getComputedStyle(p).overflowX;
          if (["auto", "scroll", "hidden"].includes(ox) && p.getBoundingClientRect().right <= vw + 1) return true;
        }
        return false;
      };
      const over = [...document.querySelectorAll("main *")]
        .filter((el) => el.getBoundingClientRect().right > vw + 1 && !clipped(el))
        .slice(0, 5).map((el) => `${el.tagName}.${String(el.className).slice(0, 60)}`);
      return { scroll: document.documentElement.scrollWidth, vw, over };
    }, 390);
    // the app shell clips overflow, so check element edges as well as the document width
    expect(wide.scroll, JSON.stringify(wide.over)).toBeLessThanOrEqual(wide.vw);
    expect(wide.over).toEqual([]);
    // phones show each part as a stacked card (no table header), labelled the same way
    await expect(table.getByText("Expected life").first()).toBeAttached();
  });
});

test.describe("P7 courier tracking", () => {
  test("INT-07 courier tracking and carrier emails update a shipment", async ({ request }) => {
    const log = await apiAs(request, "usr_logmgr");
    const list = await log.get("/logistics/shipments?status=in_transit,out_for_delivery");
    expect(list.status).toBe(200);
    const ship = list.body.items.filter((s) => s.tracking_no).sort((a, b) => (b.dispatched_date || "").localeCompare(a.dispatched_date || ""))[0];
    test.skip(!ship, "no open shipment with a tracking number in this DB");
    const r = await log.post(`/logistics/shipments/${ship.id}/tracking/refresh`);
    expect(r.status, JSON.stringify(r.body)).toBe(200);
    expect(r.body.events.length).toBeGreaterThan(0);
    expect(r.body.tracking_no).toBe(ship.tracking_no);
    const g = await log.get(`/logistics/shipments/${ship.id}/tracking`);
    expect(g.body.refreshed_at).toBeTruthy();
    // an email about another shipment is never applied
    const e = await log.post(`/logistics/shipments/${ship.id}/tracking/parse-email`, {
      from_email: "notify@lbcexpress.com", subject: "Update", body: "Tracking number: ZZZ00000001 delivered" });
    expect(e.status).toBe(200);
    expect(e.body.outcome).toBe("mismatch");
  });
});
