const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, pick } = require("../support/helpers");

const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF");
// local calendar day (the app and server run on Manila time); toISOString would give yesterday before 8 am
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/** Quote -> customer PO -> sales order, all through the API. */
async function acceptedOrder(request, sku = "SPR-SUCTION", qty = 1) {
  const pur = await apiAs(request, "usr_purmgr");
  await pur.post("/inventory/adjust", { sku, location: "MNL-WH1", qty: qty + 1, reason: "e2e stock" });
  const rep = await apiAs(request, "usr_rep_ph");
  const q = await rep.post("/quotations", { customer_code: "CUS-0003", lines: [{ sku, qty }] });
  expect(q.status, JSON.stringify(q.body)).toBe(200);
  await rep.post(`/quotations/${q.body.id}/send`);
  const a = await rep.post(`/quotations/${q.body.id}/accept`, { customer_po: uid("PO") });
  return a.body.sales_order;
}

async function deliver(request, soId) {
  const log = await apiAs(request, "usr_logmgr");
  const ship = await log.post(`/logistics/orders/${soId}/shipments`, { carrier: "LBC" });
  const r = await request.post(`${process.env.E2E_API_URL || "http://localhost:8001"}/api/logistics/shipments/${ship.body.id}/pod`, {
    headers: log.headers, multipart: { file: { name: "pod.pdf", mimeType: "application/pdf", buffer: PDF }, received_by: "Clerk" },
  });
  expect(r.ok()).toBeTruthy();
}

async function issuedInvoice(request, amountMinor = 500000, daysAgo = 0) {
  const acct = await apiAs(request, "usr_acct");
  const inv = await acct.post("/finance/invoices", { company_id: "JBE-PH", customer_code: "CUS-0003", currency: "PHP",
    lines: [{ description: `E2E service ${uid()}`, qty: 1, unit_price_minor: amountMinor }] });
  const d = new Date(Date.now() - daysAgo * 86400000).toISOString().slice(0, 10);
  const r = await acct.post(`/finance/invoices/${inv.body.id}/issue`, daysAgo ? { issue_date: d } : {});
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

async function approve(request, docId, who = "usr_fin") {
  const api = await apiAs(request, who);
  const inbox = await api.get("/approvals/inbox");
  const apr = inbox.body.items.find((a) => a.doc_id === docId);
  expect(apr, `approval for ${docId}`).toBeTruthy();
  const r = await api.post(`/approvals/${apr.id}/decide`, { approve: true });
  expect(r.status).toBe(200);
}

test.describe("Finance: receivables and payables", () => {
  test("FIN-01 a project order bills its down payment on acceptance, shown with the milestone", async ({ page, request }) => {
    const so = await acceptedOrder(request, "KIT-CHG-QFN55", 1);
    await loginAs(page, request, "usr_acct", "/finance/sales-invoices?status=draft");
    await page.getByPlaceholder("Invoice, customer or order").fill(so.number);
    await page.getByRole("row").filter({ hasText: "Draft" }).first().click();  // the list shows the invoice; the order and milestone are in its header
    await expect(page.getByText(new RegExp(`${so.number} · .*30%`))).toBeVisible();
  });

  test("FIN-01 FIN-02 FIN-05 delivery invoice is issued and posts a balanced entry", async ({ page, request }) => {
    const so = await acceptedOrder(request);
    await deliver(request, so.id);
    const fin = await apiAs(request, "usr_acct");
    const billing = await fin.get(`/finance/orders/${so.id}/billing`);
    const inv = billing.body.milestones[0].invoice;
    await loginAs(page, request, "usr_acct", `/finance/sales-invoices/${inv.id}`);
    await expect(page.getByRole("heading", { name: "Draft invoice" })).toBeVisible();
    await page.getByRole("button", { name: "Issue invoice" }).click();
    await expect(page.getByRole("heading", { name: /Invoice INV-PH-/ })).toBeVisible();
    await expect(page.getByText("1100 Accounts receivable")).toBeVisible();
    await expect(page.getByText("2100 Output VAT")).toBeVisible();
    await expect(page.getByText(/Cost of goods delivered/)).toHaveCount(0); // COGS is its own entry, not on the invoice
  });

  test("FIN-02 Record receipt opens a prefilled receipt that pays the invoice in full", async ({ page, request }) => {
    // (the part-payment path is in p4-flow: this customer has too many open invoices to pick a row on one page)
    const inv = await issuedInvoice(request, 1000000);
    await loginAs(page, request, "usr_acct", `/finance/sales-invoices/${inv.id}`);
    await page.getByRole("button", { name: "Record receipt" }).click();
    await expect(page).toHaveURL(/\/finance\/receipts\/new/);
    await page.getByLabel("Reference", { exact: true }).fill("CHK-1001");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page.getByRole("heading", { name: /^Receipt / })).toBeVisible();
    await page.goto(`/finance/sales-invoices/${inv.id}`);
    await expect(page.getByText("Paid in full")).toBeVisible();
    await expect(page.getByRole("button", { name: "Record receipt" })).toHaveCount(0);
  });

  test("FIN-02 supplier payment needs approval, then is marked paid", async ({ page, request }) => {
    const buyer = await apiAs(request, "usr_purofc");
    const sku = uid("E2EAP");
    const po = await buyer.post("/purchasing/orders", { supplier_code: "SUP-0006", company_id: "JBE-PH", currency: "PHP",
      lines: [{ sku, qty: 2, unit_price_minor: 300000 }] });
    await buyer.post(`/purchasing/orders/${po.body.id}/submit`);
    await approve(request, po.body.id, "usr_purmgr");
    await buyer.post(`/purchasing/orders/${po.body.id}/send`);
    await buyer.post(`/purchasing/orders/${po.body.id}/receipts`, { lines: [{ sku, qty: 2 }] });
    const si = await buyer.post(`/purchasing/orders/${po.body.id}/invoices`, { invoice_no: uid("SI"), currency: "PHP",
      lines: [{ sku, qty: 2, unit_price_minor: 300000 }] });
    await loginAs(page, request, "usr_acct", `/finance/purchase-invoices/${si.body.id}`);
    await page.getByRole("button", { name: "Schedule payment" }).click();
    await page.getByRole("button", { name: "Send for approval" }).click();
    await expect(page.getByText("pending approval")).toBeVisible();
    const p = await (await apiAs(request, "usr_acct")).get(`/finance/payables/${si.body.id}`);
    await approve(request, p.body.payments[0].id);
    await page.reload();
    await page.getByRole("button", { name: "Mark paid" }).click();
    // P21 H2: releasing an approved payment is a Slide Commit in a short confirm; Enter on it pays (a click only nudges)
    await page.getByRole("dialog", { name: "Release this payment" }).getByRole("button", { name: "Mark paid" }).press("Enter");
    await expect(page.getByText(/^paid$/i).first()).toBeVisible();
    await expect(page.getByText(/Still to pay of PHP\s6,000\.00/)).toBeVisible();
    await expect(page.getByText(/^PHP\s0\.00$/).first()).toBeVisible();
  });

  test("FIN-02 receivables aging shows every bucket and exports", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/finance/sales-invoices");
    const aging = page.getByRole("region", { name: "Receivables by age" });
    for (const b of ["Not yet due", "1-30 days", "31-60 days", "61-90 days", "Over 90 days"]) await expect(aging.getByText(b)).toBeVisible();
    await expect(page.getByRole("link", { name: "CSV" })).toBeVisible();
  });
});

test.describe("Finance: collections and bank", () => {
  test("FIN-03 reminders go out on schedule and can be paused for a dispute", async ({ page, request }) => {
    const inv = await issuedInvoice(request, 300000, 40); // 10 days overdue
    const admin = await apiAs(request, "usr_admin");
    await admin.post("/admin/jobs/collection_reminders/run");
    await loginAs(page, request, "usr_acct", `/finance/sales-invoices/${inv.id}`);
    await expect(page.getByText(`Payment reminder: invoice ${inv.number}`).first()).toBeVisible();
    await page.getByRole("button", { name: "Pause reminders" }).click();
    await page.getByLabel("Reason").fill("Customer disputes the quantity");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText(/Reminders paused: Customer disputes/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Resume reminders" })).toBeVisible();
  });

  test("FIN-04 INT-05 bank statement import: match to an invoice, post a charge, set aside the rest", async ({ page, request }) => {
    const inv = await issuedInvoice(request, 220000);
    const ref = uid("FT");
    const csv = `date,description,reference,amount\n${today()},INWARD TT CAVITE,${ref} ${inv.number},${(inv.total_minor / 100).toFixed(2)}\n`
      + `${today()},SERVICE CHARGE,${uid("SC")},-75.00\n${today()},UNKNOWN CREDIT,${uid("U")},9.99\n`;
    await loginAs(page, request, "usr_acct", "/finance/bank-reconciliations");
    await page.getByLabel("Account", { exact: true }).click();
    await page.getByRole("option", { name: /BDO Peso current/ }).click();
    await page.locator('input[type="file"]').setInputFiles({ name: "statement.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await expect(page.getByText(/3 lines imported/)).toBeVisible();
    const row = page.getByRole("row").filter({ hasText: ref });
    await expect(row.getByText(`Invoice ${inv.number}`)).toBeVisible();
    await row.getByRole("button", { name: new RegExp(`Match to Invoice ${inv.number}`) }).click();
    await expect(page.getByText(/^Matched to /).last()).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: ref })).toHaveCount(0);
    await page.getByRole("row").filter({ hasText: "SERVICE CHARGE" }).getByRole("button", { name: "Create payment" }).first().click();
    // FIN-04 the account comes from the company's chart of accounts, searchable (not a fixed short list)
    const dlg = page.getByRole("dialog");
    await expect(dlg.getByRole("button", { name: "Account" })).toContainText("6600 Bank charges");
    await dlg.getByRole("button", { name: "Account" }).click();
    await page.getByPlaceholder("Search account code or name").fill("office");
    await page.getByRole("option", { name: /6700 Office, communication and supplies/ }).click();
    await expect(dlg.getByRole("button", { name: "Account" })).toContainText("6700 Office");
    await page.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page.getByText("Posted to the books")).toBeVisible();
    await page.getByRole("row").filter({ hasText: "UNKNOWN CREDIT" }).getByRole("button", { name: "Ignore" }).first().click();
    await page.getByLabel("Reason").fill("Asked the bank to trace it");
    await page.getByRole("button", { name: "Ignore", exact: true }).last().click();
    await expect(page.getByText("Line ignored")).toBeVisible();
    const acct = await apiAs(request, "usr_acct");
    expect((await acct.get(`/finance/invoices/${inv.id}`)).body.status).toBe("paid");
  });
});

test.describe("Finance: ledger, statements, budgets", () => {
  test("FIN-05 a manual journal waits for approval, posts, and is corrected by reversal", async ({ page, request }) => {
    const memo = `E2E accrual ${uid()}`;
    await loginAs(page, request, "usr_acct", "/finance/journal-entries");
    await page.getByRole("tab", { name: "Manual journals" }).click();
    await page.getByRole("button", { name: "New journal" }).click();
    await page.getByLabel("Memo", { exact: true }).fill(memo);
    const accounts = page.getByRole("dialog").getByLabel("Account", { exact: true });
    await accounts.nth(0).click();
    await page.getByRole("option", { name: "6200 Rent and utilities" }).click();
    await page.getByLabel("Debit").nth(0).fill("1500");
    await accounts.nth(1).click();
    await page.getByRole("option", { name: "2200 Accrued expenses" }).click();
    await page.getByLabel("Credit").nth(1).fill("1000");
    await expect(page.getByText(/not balanced/)).toBeVisible();
    await page.getByLabel("Credit").nth(1).fill("1500");
    await page.getByLabel("Why is this needed?").fill("Month-end rent accrual");
    await page.getByRole("button", { name: "Send for approval" }).click();
    await expect(page.getByRole("row").filter({ hasText: memo }).getByText("pending approval")).toBeVisible();
    const reqs = await (await apiAs(request, "usr_acct")).get("/finance/journal-requests");
    await approve(request, reqs.body.items.find((r) => r.memo === memo).id);
    // finance manager reverses it from the journal
    await loginAs(page, request, "usr_fin", "/finance/journal-entries");
    await page.getByRole("textbox", { name: "Search" }).fill(memo);
    await page.getByRole("row").filter({ hasText: memo }).first().click();
    await expect(page.getByText(/can't be edited or deleted/)).toBeVisible();
    await page.getByLabel("Reason for reversing").fill("Accrued twice");
    await page.getByRole("button", { name: "Post reversal" }).click();
    await expect(page.getByText("Reversal posted")).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: memo }).getByText("reversed")).toBeVisible();
  });

  test("FIN-05 trial balance balances and the chart of accounts is per company", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/finance/journal-entries");
    await page.getByRole("tab", { name: "Trial balance" }).click();
    await expect(page.getByText("Debits equal credits.")).toBeVisible();
    // the business in focus is chosen once, in the Finance side list (P12)
    await pick(page, page.getByLabel("Business"), "JBE-TH");
    await page.getByRole("link", { name: "Settings" }).click();
    await page.getByRole("tab", { name: "Chart of accounts" }).click();
    await expect(page.getByRole("cell", { name: "Accounts receivable" })).toBeVisible();
    await expect(page.getByText(/THB/).first()).toBeVisible();
    await pick(page, page.getByLabel("Business"), "JBE-PH");
  });

  test("FIN-06 FIN-09 PLT-04 statements per company and consolidated in PHP", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/finance/statements");
    // FIN-13: statements open on the business picked in Treasury; the group is one pick away
    await page.getByLabel("Company").click();
    await page.getByRole("option", { name: "Consolidated (PHP)" }).click();
    await expect(page.getByText("JB Elite group · PHP")).toBeVisible();
    await expect(page.getByText("Net income")).toBeVisible();
    await expect(page.getByText(/Intercompany income and expenses eliminated/)).toBeVisible();
    await page.getByRole("tab", { name: "Balance sheet" }).click();
    await expect(page.getByText("Assets equal liabilities plus equity.")).toBeVisible();
    await expect(page.getByText("Translation reserve")).toBeVisible();
    await page.getByRole("tab", { name: "Cash flow" }).click();
    await expect(page.getByText("Cash from operations")).toBeVisible();
    await expect(page.getByText("Exchange rate effect on cash")).toBeVisible();
    await page.getByLabel("Company").click();
    await page.getByRole("option", { name: /\(SGD\)/ }).click();
    await expect(page.getByText(/· SGD ·/)).toBeVisible();
    await expect(page.getByText("Ties to the cash accounts in the ledger.")).toBeVisible();
  });

  test("FIN-07 FIN-08 budget against actual flags overspending; patterns and segments", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/finance/budget");
    // which department's travel line is over budget moves as the seeded months age; one of them is
    await expect(page.getByRole("row").filter({ hasText: "6300 Travel and representation" }).getByText("watch").first()).toBeVisible();
    await page.getByLabel("Company").click();
    await page.getByRole("option", { name: "JB Elite Philippines (PHP)" }).click();
    await expect(page.getByRole("heading", { name: "Spending patterns" })).toBeVisible();
    await expect(page.getByText(/Suggested for \d{4}:/)).toBeVisible();
    await page.getByLabel("By").click();
    await page.getByRole("option", { name: "Department" }).click();
    await expect(page.getByRole("region", { name: "Segments" }).getByRole("cell", { name: "Sales", exact: true })).toBeVisible();
  });

  test("AI-05 the financial analyst summarises overdue, budget and cash risks", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/finance/insights");
    await expect(page.getByText("Owed to us")).toBeVisible();
    await expect(page.getByRole("heading", { name: /^Financial analyst/ })).toBeVisible();
    await page.getByRole("button", { name: "Run again" }).click();
    await expect(page.getByText("Analysis updated")).toBeVisible();
    await expect(page.getByText(/invoices are past the overdue threshold|No invoices are seriously overdue/)).toBeVisible();
    await expect(page.getByRole("heading", { name: /Overdue collections/ })).toBeVisible();
    await expect(page.getByRole("img", { name: "13-week cash in and out" })).toBeVisible();
  });

  test("PLT-04 an accountant only sees their own company; reps have no Finance tab", async ({ page, request }) => {
    await loginAs(page, request, "usr_acct", "/finance/statements");
    await page.getByLabel("Company").click();
    await expect(page.getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Escape");
    const rep = await apiAs(request, "usr_rep_ph");
    expect((await rep.get("/finance/overview")).status).toBe(403);
  });
});

test("@mobile FIN-02 AI-05 finance overview and receivables on a phone", async ({ page, request }) => {
  await loginAs(page, request, "usr_fin", "/finance/insights");
  await expect(page.getByText("Owed to us")).toBeVisible({ timeout: 20_000 });  // cold overview call under load
  await expect(page.getByText("Cash in the books")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflow).toBeFalsy();
  await page.getByRole("link", { name: "Sales invoices", exact: true }).click();
  // on a phone the age split is one tap away so the list stays in view
  await page.getByRole("button", { name: "Receivables by age" }).click();
  await expect(page.getByRole("region", { name: "Receivables by age" })).toBeVisible();
});
