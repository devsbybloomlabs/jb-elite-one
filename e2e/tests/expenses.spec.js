const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, nameOf, employeeOf, rx } = require("../support/helpers");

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

const ROLE_USER = { sales_manager: "usr_salesmgr", finance_manager: "usr_fin", ceo: "usr_ceo", accountant: "usr_acct",
  purchasing_manager: "usr_purmgr", logistics_manager: "usr_logmgr", service_manager: "usr_svcmgr" };

/** Approve every step of a claim's or advance's approval with the user holding that step's role. */
async function approveAll(request, path) {
  const fin = await apiAs(request, "usr_fin");
  for (let i = 0; i < 6; i += 1) {
    const doc = (await fin.get(path)).body;
    const apr = doc.approval;
    if (!apr || apr.status !== "pending") return doc;
    const who = await apiAs(request, ROLE_USER[apr.steps[apr.current].role]);
    expect((await who.post(`/approvals/${apr.id}/decide`, { approve: true })).status).toBe(200);
  }
  return (await fin.get(path)).body;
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
    await expect(page.getByRole("heading", { name: /Budget check/ })).toHaveCount(0); // the filer does not see budget positions (FIN-14)
    await expect(page.getByText("Sales Manager")).toBeVisible();
    await expect(page.getByText("President")).toBeVisible();
  });

  test("EXP-04 EXP-05 the sales manager approves from the Approvals tab and sees the budget", async ({ page, request }) => {
    const c = await submittedClaim(request, "usr_qa", `Office Warehouse ${uid()}`);
    await loginAs(page, request, "usr_salesmgr", "/expenses/approvals");
    const item = page.getByTestId("approval-item").filter({ hasText: c.number });
    await expect(item).toContainText(/budget/);
    await item.getByRole("button", { name: "Approve" }).click();
    // P21 H2: Approve is a Fuse Button: the item leaves once the ~6 s fuse ends and the decision is sent
    await expect(page.getByTestId("approval-item").filter({ hasText: c.number }).getByRole("button", { name: "Approve" })).toHaveCount(0, { timeout: 15_000 });
    const fin = await apiAs(request, "usr_fin");
    // approving runs behind a ~6 s Undo toast, so the server hears about it a moment later
    await expect.poll(async () => (await fin.get(`/expenses/claims/${c.id}`)).body.approval.steps[0].status, { timeout: 20000 }).toBe("approved");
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
    // its own overdue advance (the seeded one may have been settled by payroll in earlier runs)
    const me = await apiAs(request, "usr_logofc");
    const req = await me.post("/expenses/advances", { purpose: `Port fees ${uid()}`, amount_minor: 20000 });
    expect(req.status, JSON.stringify(req.body)).toBe(200);
    await approveAll(request, `/expenses/advances/${req.body.id}`);
    const d = new Date(); d.setDate(1); d.setDate(d.getDate() - 40); d.setDate(10);
    const acct = await apiAs(request, "usr_acct");
    expect((await acct.post(`/expenses/advances/${req.body.id}/release`, { source: "bank", released_on: d.toISOString().slice(0, 10) })).status).toBe(200);
    const admin = await apiAs(request, "usr_admin");
    expect((await admin.post("/admin/jobs/expense_liquidation/run")).status).toBe(200);
    await loginAs(page, request, "usr_fin", "/expenses/liquidation");
    await expect(page.getByText("Past the cutoff")).toBeVisible();
    await expect(page.getByText(/past cutoff/).first()).toBeVisible();
    // hand the cash back so the officer isn't left blocked
    expect((await acct.post(`/expenses/advances/${req.body.id}/return`, { amount_minor: 20000 })).status).toBe(200);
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

  test("EXP-06 an approved claim shows its ledger entry (linked for Finance, number only for staff)", async ({ page, request }) => {
    const c = await submittedClaim(request, "usr_qa", `Office Warehouse ${uid()}`, 64000);
    const d = await approveAll(request, `/expenses/claims/${c.id}`);
    expect(d.status).toBe("approved");
    await loginAs(page, request, "usr_fin", `/expenses/claims/${c.id}`);
    await expect(page.getByTestId("claim-journal")).toContainText(d.journal.number);
    await expect(page.getByRole("link", { name: d.journal.number })).toHaveAttribute("href", new RegExp("/finance/journal-entries"));
    await expect(page.getByRole("link", { name: "Open the ledger" })).toBeVisible();
    await loginAs(page, request, "usr_qa", `/expenses/claims/${c.id}`);
    await expect(page.getByTestId("claim-journal")).toContainText(d.journal.number);
    await expect(page.getByRole("link", { name: d.journal.number })).toHaveCount(0);
  });

  test("EXP-01 new claim on a phone offers the camera @mobile", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/expenses/new");
    await expect(page.getByRole("button", { name: "Take photo" })).toBeVisible();
    await expect(page.getByLabel("Take receipt photo")).toHaveAttribute("capture", "environment");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
  });

  test("EXP-03 Finance opens a petty cash fund with a person picker; only the custodian or Finance can count it", async ({ page, request }) => {
    const name = `E2E fund ${uid()}`;
    await loginAs(page, request, "usr_fin", "/expenses/advances");
    await page.getByRole("button", { name: "Open a fund" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill(name);
    await dlg.getByRole("button", { name: "Custodian" }).click();
    const qa = await nameOf(request, "usr_qa");
    await page.getByPlaceholder("Search staff by name, email or department").fill(qa);
    await page.getByRole("option", { name: rx(qa) }).first().click();
    await expect(dlg.getByRole("button", { name: "Custodian" })).toContainText(qa);
    await dlg.getByLabel("Amount").fill("1000");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Fund opened")).toBeVisible();
    const fin = await apiAs(request, "usr_fin");
    const fund = (await fin.get("/expenses/funds")).body.items.find((f) => f.name === name);
    expect(fund.custodian.id).toBe("usr_qa");
    // the custodian sees Count cash on their fund
    await loginAs(page, request, "usr_qa", "/expenses/advances");
    const card = page.locator("div.rounded-xl", { hasText: name }).last();
    await expect(card.getByRole("button", { name: "Count cash" })).toBeVisible();
    // the CEO sees every fund but can't count one (the API refuses), so no button
    await loginAs(page, request, "usr_ceo", "/expenses/advances");
    const ceoCard = page.locator("div.rounded-xl", { hasText: name }).last();
    await expect(ceoCard.getByText(name)).toBeVisible();
    await expect(ceoCard.getByRole("button", { name: "Count cash" })).toHaveCount(0);
    expect((await (await apiAs(request, "usr_ceo")).post(`/expenses/funds/${fund.id}/count`, { counted_minor: 1 })).status).toBe(403);
    expect((await (await apiAs(request, "usr_qa")).get("/expenses/people?q=qa")).status).toBe(403);
  });
});
