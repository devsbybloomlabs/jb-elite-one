// P21 F: quotation PDF and print view (SALES-4).
const fs = require("fs");
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const SKU = "SPR-BELT-TH";

async function draftQuote(request, extra = {}) {
  const pur = await apiAs(request, "usr_purmgr");
  await pur.post("/inventory/adjust", { sku: SKU, location: "MNL-WH1", qty: 2, reason: "e2e stock" });
  const rep = await apiAs(request, "usr_rep_ph");
  const r = await rep.post("/quotations", { customer_code: "CUS-0003", lines: [{ sku: SKU, qty: 1 }], ...extra });
  expect(r.status).toBe(200);
  return { rep, q: r.body };
}

test.describe("P21 F quotation PDF and print", () => {
  test("SALES-4 download the quotation PDF from the quotation", async ({ page, request }) => {
    const { rep, q } = await draftQuote(request);
    await loginAs(page, request, "usr_rep_ph", `/sales/quotations/${q.id}`);
    await expect(page.getByRole("heading", { name: `Quotation ${q.number}` })).toBeVisible();
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "PDF" }).click()]);
    expect(download.suggestedFilename()).toBe(`quotation-${q.number}.pdf`);
    const file = await download.path();
    expect(fs.readFileSync(file).subarray(0, 4).toString()).toBe("%PDF");
    await rep.post(`/quotations/${q.id}/lost`, { reason: "e2e cleanup" });
  });

  test("SALES-4 print view shows the line items, totals and terms", async ({ page, request }) => {
    const { rep, q } = await draftQuote(request, { notes: `E2E print note ${uid()}` });
    await loginAs(page, request, "usr_rep_ph", `/sales/quotations/${q.id}`);
    await page.getByRole("button", { name: "Print" }).click();
    await expect(page).toHaveURL(new RegExp(`/sales/quotations/${q.id}/print$`));
    const paper = page.getByRole("article", { name: "Quotation document" });
    await expect(paper).toBeVisible();
    await expect(paper.getByTestId("quote-print-line")).toHaveCount(q.lines.length);
    await expect(paper.getByTestId("quote-print-line").first()).toContainText(SKU);
    await expect(paper.getByText(q.number)).toBeVisible();
    await expect(paper.getByText("Terms and conditions")).toBeVisible();
    await expect(paper.getByText(/^VAT /)).toBeVisible();
    await expect(paper.getByText(`Total ${q.currency}`)).toBeVisible();
    await expect(paper.getByText("days from issue").first()).toBeVisible();  // a draft has no send date yet
    await rep.post(`/quotations/${q.id}/lost`, { reason: "e2e cleanup" });
  });

  test("SALES-4 terms edited on a draft print on the quotation", async ({ page, request }) => {
    const { rep, q } = await draftQuote(request);
    const pay = `50% down, balance on delivery ${uid()}`;
    await loginAs(page, request, "usr_rep_ph", `/sales/quotations/${q.id}`);
    await page.getByRole("button", { name: "Edit terms" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Payment terms").fill(pay);
    await dlg.getByLabel("Valid for (days)").fill("45");
    await dlg.getByRole("button", { name: "Save terms" }).click();
    await expect(page.getByText("This quotation has its own terms.")).toBeVisible();
    await expect(page.getByText(pay)).toBeVisible();
    await page.getByRole("button", { name: "Print" }).click();
    const paper = page.getByRole("article", { name: "Quotation document" });
    await expect(paper.getByText(pay).first()).toBeVisible();
    await expect(paper.getByText("45 days from issue").first()).toBeVisible();
    await rep.post(`/quotations/${q.id}/lost`, { reason: "e2e cleanup" });
  });
});
