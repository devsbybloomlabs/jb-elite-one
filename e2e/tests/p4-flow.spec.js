const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF");
const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";

// P4 exit: invoice -> ledger -> statements, through the UI: an order is delivered, finance issues the
// delivery invoice, a part payment is recorded, a reminder goes out, the bank statement clears the rest,
// and the entries show in the journal and the statements still balance.
test("P4 FIN-01 FIN-02 FIN-03 FIN-04 FIN-05 FIN-06 FIN-09 INT-05 invoice to ledger to statements", async ({ page, request }) => {
  test.setTimeout(120_000);
  // operations: quote -> PO -> delivered (P1 path, via the API)
  const pur = await apiAs(request, "usr_purmgr");
  await pur.post("/inventory/adjust", { sku: "SPR-SUCTION", location: "MNL-WH1", qty: 3, reason: "p4 flow" });
  const rep = await apiAs(request, "usr_rep_ph");
  const q = await rep.post("/quotations", { customer_code: "CUS-0003", lines: [{ sku: "SPR-SUCTION", qty: 2 }] });
  await rep.post(`/quotations/${q.body.id}/send`);
  const so = (await rep.post(`/quotations/${q.body.id}/accept`, { customer_po: uid("PO") })).body.sales_order;
  const log = await apiAs(request, "usr_logmgr");
  const ship = await log.post(`/logistics/orders/${so.id}/shipments`, { carrier: "LBC" });
  const pod = await request.post(`${API}/logistics/shipments/${ship.body.id}/pod`, {
    headers: log.headers, multipart: { file: { name: "pod.pdf", mimeType: "application/pdf", buffer: PDF }, received_by: "Clerk" } });
  expect(pod.ok()).toBeTruthy();

  // FIN-01: the delivery milestone raised a draft; the accountant finds and issues it
  await loginAs(page, request, "usr_acct", "/finance");
  await page.getByRole("link", { name: /invoices to issue/ }).click();
  await page.getByRole("textbox", { name: "Search" }).fill(so.number);
  await page.getByRole("row").filter({ hasText: "Draft" }).first().click();  // the search narrowed the list to this order
  await page.getByRole("button", { name: "Issue invoice" }).click();
  const heading = page.getByRole("heading", { name: /Invoice INV-PH-\d{4}-\d{4}/ });
  await expect(heading).toBeVisible();
  const number = (await heading.textContent()).replace("Invoice ", "").trim();

  // FIN-02: part payment by check
  // (Record receipt opens the prefilled receipt form; the invoice's full balance is allocated until changed)
  const invUrl = page.url();
  await page.getByRole("button", { name: "Record receipt" }).click();
  await page.getByLabel(`Amount for ${number}`).fill("1000");
  await page.getByLabel("Reference", { exact: true }).fill(uid("CHK"));
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.getByRole("heading", { name: /^Receipt / })).toBeVisible();
  await page.goto(invUrl);
  await expect(page.getByText("partially paid")).toBeVisible();

  // FIN-03: a reminder for the balance
  await page.getByRole("button", { name: "Send reminder" }).click();
  // P21 H2: Send reminder is a Fuse Button: it goes out when the ~6 s fuse ends
  await expect(page.getByText(`Payment reminder: invoice ${number}`)).toBeVisible({ timeout: 15_000 });

  // FIN-04 / INT-05: the bank statement shows the customer paying the rest
  const acct = await apiAs(request, "usr_acct");
  const invId = page.url().split("/").pop();
  const inv = (await acct.get(`/finance/invoices/${invId}`)).body;
  const ref = uid("FT");
  const csv = `date,description,reference,amount\n${new Date().toISOString().slice(0, 10)},INWARD TT CAVITE TEST,${ref} ${number},${(inv.balance_minor / 100).toFixed(2)}\n`;
  await page.getByRole("link", { name: "Bank reconciliations", exact: true }).click();
  await page.getByLabel("Account", { exact: true }).click();
  await page.getByRole("option", { name: /BDO Peso current/ }).click();
  await page.locator('input[type="file"]').setInputFiles({ name: "bdo.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await expect(page.getByText(/1 lines imported/)).toBeVisible();
  const line = page.getByRole("row").filter({ hasText: ref });
  await line.getByRole("button", { name: new RegExp(`Match to Invoice ${number}`) }).click();
  await expect(page.getByRole("row").filter({ hasText: ref })).toHaveCount(0);

  // the invoice is paid, with both receipts
  await page.goto(`/finance/sales-invoices/${invId}`);
  await expect(page.getByText("Paid in full")).toBeVisible();
  await expect(page.getByText(/reconciled/)).toBeVisible();

  // FIN-05: the journal holds the invoice, cost of sales and both receipts, all from documents
  await page.getByRole("link", { name: "Journal entries", exact: true }).click();
  await page.getByRole("textbox", { name: "Search" }).fill(number);
  await expect(page.getByRole("row").filter({ hasText: `Invoice ${number}` })).toBeVisible();
  await expect(page.getByRole("cell", { name: `receipt ${number}`, exact: true })).toHaveCount(2);
  await page.getByRole("tab", { name: "Trial balance" }).click();
  await expect(page.getByText("Debits equal credits.")).toBeVisible();

  // FIN-06 / FIN-09: statements still tie out, per company and consolidated
  await loginAs(page, request, "usr_fin", "/finance/statements");
  await page.getByRole("tab", { name: "Balance sheet" }).click();
  await expect(page.getByText("Assets equal liabilities plus equity.")).toBeVisible({ timeout: 20_000 });
  await page.getByLabel("Company").click();
  await page.getByRole("option", { name: "JB Elite Philippines (PHP)" }).click();
  await expect(page.getByText("Assets equal liabilities plus equity.")).toBeVisible({ timeout: 20_000 });
});
