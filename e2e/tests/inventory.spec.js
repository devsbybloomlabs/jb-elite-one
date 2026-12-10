const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("Inventory", () => {
  test("INV-01 INV-04 adjust stock in the UI, preset from the part panel, and see the movement", async ({ page, request }) => {
    const sku = `E2E-${uid().toUpperCase()}`;
    await loginAs(page, request, "usr_purmgr", "/inventory");
    await page.getByRole("button", { name: "Adjust" }).click();
    await page.getByLabel("SKU", { exact: true }).fill(sku);
    await page.getByLabel("Change in quantity").fill("6");
    await page.getByLabel("Reason").fill("e2e count");
    await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Stock updated")).toBeVisible();
    await page.getByLabel("Search stock").fill(sku);
    await page.getByRole("cell", { name: sku }).first().click();
    await expect(page.getByRole("dialog").getByText(/adjustment at MNL-WH1/i)).toBeVisible();
    // Adjust from the part's panel comes preset with that part and warehouse
    await page.getByRole("button", { name: `Adjust ${sku} at MNL-WH1` }).click();
    await expect(page.getByRole("dialog", { name: "Adjust stock" }).getByLabel("SKU", { exact: true })).toHaveValue(sku);
    await expect(page.getByRole("dialog", { name: "Adjust stock" }).getByLabel("Location")).toContainText("MNL-WH1");
    await page.keyboard.press("Escape");
    await page.getByRole("cell", { name: sku }).first().click();
    await page.getByRole("button", { name: `Transfer ${sku} from MNL-WH1` }).click();
    await expect(page.getByRole("dialog", { name: "Transfer stock" }).getByLabel("SKU", { exact: true })).toHaveValue(sku);
    await expect(page.getByRole("dialog", { name: "Transfer stock" }).getByLabel("From")).toContainText("MNL-WH1");
    await page.keyboard.press("Escape");
    await page.getByRole("link", { name: "Movements" }).click();
    await page.getByLabel("SKU", { exact: true }).fill(sku);
    await expect(page.getByRole("row").filter({ hasText: sku }).filter({ hasText: "+6" })).toBeVisible();
  });

  test("INV-03 two quotations cannot promise the same units", async ({ request }) => {
    const sku = `E2E-${uid().toUpperCase()}`;
    const pur = await apiAs(request, "usr_purmgr");
    await pur.post("/inventory/adjust", { sku, location: "MNL-WH1", qty: 3, reason: "e2e" });
    const rep = await apiAs(request, "usr_rep_ph");
    const body = { customer_code: "CUS-0003", lines: [{ sku, qty: 3, unit_price_minor: 1000 }] };
    const [a, b] = await Promise.all([rep.post("/quotations", body), rep.post("/quotations", body)]);
    expect(a.body.lines[0].reserved_qty + b.body.lines[0].reserved_qty).toBe(3);
    for (const q of [a, b]) await rep.post(`/quotations/${q.body.id}/lost`, { reason: "e2e cleanup" });
  });

  test("INV-05 INV-07 low-stock filter and alerts by location", async ({ page, request }) => {
    await loginAs(page, request, "usr_purmgr", "/inventory");
    await expect(page.getByRole("button", { name: /BKK-WH1/ })).toBeVisible();
    await page.getByRole("button", { name: "Low stock only" }).click();
    await expect(page.getByText(/urgent|standard/i).first()).toBeVisible();
    await page.getByRole("link", { name: "Reorder alerts" }).click();
    await expect(page.getByRole("heading", { name: "Reorder alerts" })).toBeVisible();
  });

  test("INV-06 reorder sweep raises a purchase request", async ({ request }) => {
    const admin = await apiAs(request, "usr_admin");
    expect((await admin.post("/admin/jobs/reorder_sweep/run")).body.status).toBe("ok");
    const prs = (await admin.get("/purchasing/requests?status=submitted,approved,rfq,ordered&limit=1000")).body.items;
    expect(prs.some((p) => p.source === "reorder")).toBeTruthy();
  });
});
