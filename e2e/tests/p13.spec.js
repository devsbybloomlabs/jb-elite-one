// P13 unified spec: SquadZip polish, geofences, Manager.io books, Sprout statutory reports.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";

test.describe("P13 unified spec", () => {
  test("P13a reactions and quick replies on a post", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const word = `React_${uid()}`;
    const r = await request.fetch(`${API}/activity/stories`, { method: "POST", headers: rep.headers, multipart: { body: `Reaction target #${word}` } });
    expect(r.status()).toBe(200);
    await loginAs(page, request, "usr_salesmgr", `/tags/activity:${word.toLowerCase()}`);
    const post = page.locator("[data-post]").first();
    await post.getByRole("button", { name: /^Like/ }).click();
    await expect(post.getByRole("button", { name: "Like, 1" })).toHaveAttribute("aria-pressed", "true");
    await post.getByRole("button", { name: "Comment" }).click();
    await post.getByRole("group", { name: "Quick replies" }).or(post.getByLabel("Quick replies")).getByRole("button", { name: "Follow up" }).click();
    await expect(post.getByText("Follow up").last()).toBeVisible();
    await expect(post.getByRole("button", { name: "1 comment" })).toBeVisible();
  });

  test("P13a Home can show only system updates", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByRole("button", { name: "System updates" }).click();
    await expect(page.locator("[data-post]").first()).toBeVisible();
    await expect(page.locator("[data-post]").filter({ hasText: "wrote a story" })).toHaveCount(0);
    await page.getByRole("button", { name: "All posts" }).click();
  });

  test("P13b HR adds a geofence", async ({ page, request }) => {
    const name = `Makati office ${uid()}`;
    await loginAs(page, request, "usr_fin", "/hr/geofences");
    await page.getByRole("button", { name: "New area" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill(name);
    await dlg.getByLabel("Latitude").fill("14.5547");
    await dlg.getByLabel("Longitude").fill("121.0244");
    await dlg.getByRole("button", { name: "Save" }).click();
    const row = page.getByRole("row", { name: new RegExp(name) });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Turn off" }).click();
    await expect(page.getByText("Area turned off")).toBeVisible();
  });

  test("P13c fixed asset and paste customers from a sheet", async ({ page, request }) => {
    const name = `Demo unit ${uid()}`;
    await loginAs(page, request, "usr_fin", "/finance/fixed-assets");
    await page.getByRole("button", { name: "New asset" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill(name);
    await dlg.getByLabel("Cost (PHP)").fill("120000");
    await dlg.getByLabel("Useful life (months)").fill("12");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("row", { name: new RegExp(name) })).toContainText("10,000.00");

    const t = uid();
    await loginAs(page, request, "usr_salesmgr", "/sales/customers");
    await page.getByRole("button", { name: "Paste from sheet" }).click();
    const b = page.getByRole("dialog");
    await b.getByLabel("Rows").fill(`name\tindustry\nSheet Co ${t} A\tSemiconductors\nSheet Co ${t} B\tAutomotive`);
    await b.getByRole("button", { name: "Check rows" }).click();
    await expect(b.getByText("2 ready to create")).toBeVisible();
    await b.getByRole("button", { name: "Create 2" }).click();
    await expect(page.getByText("2 customers created")).toBeVisible();
    const mgr = await apiAs(request, "usr_salesmgr");
    expect((await mgr.get(`/customers?q=${encodeURIComponent(`Sheet Co ${t}`)}`)).body.items.length).toBe(2);
  });

  test("P13d statutory reports show remittance totals", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/hr/statutory");
    await expect(page.getByRole("heading", { name: "Statutory reports" })).toBeVisible();
    await expect(page.getByText("Total to remit")).toBeVisible();
    await page.getByLabel("Report", { exact: true }).click();
    await page.getByRole("option", { name: /BIR 1601-C/ }).click();
    await expect(page.getByText("Tax withheld", { exact: true })).toBeVisible();
  });
});
