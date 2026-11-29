const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";
const PNG = (text) => Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.from(` ${text} `)]);

/** Most recent weekday before today (weekend receipts are flagged). */
function weekday() {
  const d = new Date(Date.now() - 86400000);
  while ([0, 6].includes(d.getDay())) d.setDate(d.getDate() - 1);
  return d.toISOString().slice(0, 10);
}

/** Claim with a receipt, submitted, through the API. */
async function submittedClaim(request, userId, merchant, amount = 72000, text) {
  const api = await apiAs(request, userId);
  const day = weekday();
  const r = await request.post(`${API}/expenses/receipts`, {
    headers: api.headers,
    multipart: { file: { name: "receipt.png", mimeType: "image/png", buffer: PNG(text || `${merchant} PHP ${(amount / 100).toFixed(2)} ${day}`) } },
  });
  expect(r.ok()).toBeTruthy();
  const rec = await r.json();
  const c = await api.post("/expenses/claims", { receipt_id: rec.id, merchant, date: day, amount_minor: amount, currency: "PHP", category: "office" });
  expect(c.status, JSON.stringify(c.body)).toBe(200);
  const s = await api.post(`/expenses/claims/${c.body.id}/submit`);
  expect(s.status).toBe(200);
  return s.body;
}

test.describe("Expenses", () => {
  test("EXP-01 EXP-02 EXP-05 a receipt is read, prefilled, checked and sent up the approval chain", async ({ page, request }) => {
    const t = Array.from({ length: 5 }, () => "ABCDEFGHJKLMNPQRSTUVWXYZ"[Math.floor(Math.random() * 24)]).join(""); // letters: the mock OCR stops a merchant name at a digit
    const day = weekday();
    await loginAs(page, request, "usr_qa", "/expenses/new");
    await page.getByTestId("receipt-file").setInputFiles({ name: "receipt.png", mimeType: "image/png", buffer: PNG(`Jollibee ${t} PHP 1,180.00 ${day}`) });
    await expect(page.getByTestId("ocr-result")).toContainText("PHP 1,180.00");
    await expect(page.getByLabel("Amount")).toHaveValue("1180.00");
    await expect(page.getByLabel("Merchant")).toHaveValue(`Jollibee ${t}`);
    await page.getByLabel("What was it for").fill("Client lunch");
    await page.getByRole("button", { name: "Submit for approval" }).click();
    await expect(page.getByRole("heading", { name: new RegExp(`Jollibee ${t}`) })).toBeVisible();
    await expect(page.getByText("Meals and representation").first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "AI receipt check" })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Budget check/ })).toBeVisible();
    await expect(page.getByText("Sales Manager")).toBeVisible();
    await expect(page.getByText("President")).toBeVisible();
  });

  test("EXP-04 EXP-05 the sales manager approves from the Approvals tab and sees the budget", async ({ page, request }) => {
    const c = await submittedClaim(request, "usr_qa", `Office Warehouse ${uid()}`);
    await loginAs(page, request, "usr_salesmgr", "/expenses/approvals");
    const item = page.getByTestId("approval-item").filter({ hasText: c.number });
    await expect(item).toContainText(/budget/);
    await item.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByTestId("approval-item").filter({ hasText: c.number }).getByRole("button", { name: "Approve" })).toHaveCount(0);
    const fin = await apiAs(request, "usr_fin");
    const d = await fin.get(`/expenses/claims/${c.id}`);
    expect(d.body.approval.steps[0].status).toBe("approved");
  });

  test("EXP-02 EXP-05 a receipt the AI is unsure of lands in Finance's review queue", async ({ page, request }) => {
    const m = `Carinderia ${uid()}`;
    const c = await submittedClaim(request, "usr_fse_ph", m, 41000, `handwritten ${m} 410.00 ${weekday()}`);
    expect(c.ai.status).toBe("unsure");
    await loginAs(page, request, "usr_acct", "/expenses/review");
    await page.getByRole("link", { name: new RegExp(m) }).click();
    await expect(page.getByText("Unsure: Finance will check this receipt")).toBeVisible();
    await page.getByRole("button", { name: "Mark receipt checked" }).click();
    await page.getByRole("button", { name: "Confirm" }).click();
    await expect(page.getByText(/Checked by Lea Reyes/)).toBeVisible();
  });

  test("EXP-07 the liquidation board shows the overdue advance past the cutoff", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/expenses/liquidation");
    await expect(page.getByText("Past the cutoff")).toBeVisible();
    await expect(page.getByText(/past cutoff/).first()).toBeVisible();
  });

  test("EXP-03 request a cash advance and Finance releases it @mobile", async ({ page, request }) => {
    const purpose = `Plant visit ${uid()}`;
    await loginAs(page, request, "usr_fse_ph", "/expenses/advances");
    await page.getByRole("button", { name: "Request advance" }).click();
    await page.getByLabel("Purpose").fill(purpose);
    await page.getByLabel("Amount").fill("2500");
    await page.getByRole("button", { name: "Send for approval" }).click();
    await expect(page.getByText(purpose)).toBeVisible();
    // approve (service manager) and release (accountant) through the API, then the engineer sees it released
    const me = await apiAs(request, "usr_fse_ph");
    const adv = (await me.get("/expenses/advances?scope=mine")).body.items.find((a) => a.purpose === purpose);
    const svc = await apiAs(request, "usr_svcmgr");
    const apr = (await svc.get("/approvals/inbox")).body.items.find((a) => a.doc_id === adv.id);
    expect((await svc.post(`/approvals/${apr.id}/decide`, { approve: true })).status).toBe(200);
    const acct = await apiAs(request, "usr_acct");
    expect((await acct.post(`/expenses/advances/${adv.id}/release`, { source: "bank" })).status).toBe(200);
    await page.goto(`/expenses/advances/${adv.id}`);
    await expect(page.getByText("Still to liquidate")).toBeVisible();
    await expect(page.getByText("Hard cutoff")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
  });

  test("EXP-01 new claim on a phone offers the camera @mobile", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/expenses/new");
    await expect(page.getByRole("button", { name: "Take photo" })).toBeVisible();
    await expect(page.getByLabel("Take receipt photo")).toHaveAttribute("capture", "environment");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
  });
});
