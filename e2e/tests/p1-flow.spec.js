// P1 exit criterion: RFQ -> quotation -> PO -> delivery end to end, driven through the UI.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const PDF = { name: "proof.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%%EOF") };

test("P1 flow: PUR-01 PUR-02 PUR-03 PUR-05 PUR-06 LOG-02 LOG-04 LOG-06 LOG-07 LOG-08 RFQ to delivery", async ({ page, request, browser }) => {
  test.setTimeout(120_000);
  const sku = `E2E-${uid().toUpperCase()}`;
  const rep = await apiAs(request, "usr_rep_ph");
  const mgr = await apiAs(request, "usr_salesmgr");
  const pur = await apiAs(request, "usr_purmgr");

  // Sales side (covered in detail by sales.spec): quote with no stock, approve, send, customer PO
  const q = (await rep.post("/quotations", { customer_code: "CUS-0003", lines: [{ sku, qty: 2, unit_price_minor: 500000 }] })).body;
  expect(q.lines[0].shortfall).toBe(2);
  await rep.post(`/quotations/${q.id}/request-approval`);
  for (const who of [mgr, await apiAs(request, "usr_ceo")]) {
    const a = (await who.get("/approvals/inbox")).body.items.find((x) => x.doc_id === q.id);
    await who.post(`/approvals/${a.id}/decide`, { approve: true });
  }
  await rep.post(`/quotations/${q.id}/send`);
  const so = (await rep.post(`/quotations/${q.id}/accept`, { customer_po: `E2E-PO-${uid()}` })).body.sales_order;
  expect(so.status).toBe("awaiting_stock");
  const prId = so.purchase_request_ids[0];
  await pur.post(`/purchasing/requests/${prId}/decide`, { approve: true });

  // Buyer: RFQ to two suppliers, enter quotes, compare, award (PUR-02)
  await loginAs(page, request, "usr_purofc", `/purchasing/requests/${prId}`);
  await page.getByRole("button", { name: "Request supplier quotes" }).click();
  await page.getByRole("checkbox", { name: /Metro Industrial Supply/ }).click();
  await page.getByRole("checkbox", { name: /Asia Kitting Solutions/ }).click();
  await page.getByRole("button", { name: "Email RFQ" }).click();
  await expect(page.getByRole("heading", { name: /Supplier RFQ-/ })).toBeVisible();
  for (const [name, cur, price, lead] of [["Metro Industrial Supply", "PHP", "9000", "4"], ["Asia Kitting Solutions", "USD", "200", "20"]]) {
    await page.getByRole("listitem").filter({ hasText: name }).getByRole("button", { name: "Enter quote" }).click();
    const d = page.getByRole("dialog");
    await d.getByLabel("Currency").click();
    await page.getByRole("option", { name: cur, exact: true }).click();
    await d.getByLabel("Unit price").fill(price);
    await d.getByLabel("Lead (days)").fill(lead);
    await d.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Supplier quote saved")).toBeVisible();
  }
  await expect(page.getByText("best total").locator("visible=true").first()).toBeVisible();
  await page.getByRole("listitem").filter({ hasText: "Metro Industrial Supply" }).getByRole("button", { name: "Award" }).click();
  await expect(page.getByRole("heading", { name: /Purchase order PO-/ })).toBeVisible();
  const poNumber = (await page.getByRole("heading", { name: /Purchase order PO-/ }).innerText()).match(/PO-[\w-]+/)[0];
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("pending approval").first()).toBeVisible();
  // the API refuses supplier invoices until the PO is approved, so the action waits too (PUR-06)
  await expect(page.getByRole("button", { name: /Record supplier invoice/ })).toHaveCount(0);  // the action stays hidden until the PO is approved
  const poUrl = page.url();

  // Purchasing manager approves (PUR-05)
  const ctx = await browser.newContext();
  const boss = await ctx.newPage();
  await loginAs(boss, request, "usr_purmgr", "/approvals");
  await boss.getByLabel("Search approvals").fill(poNumber);   // the approvals list piles up with older orders
  await boss.getByText(poNumber).first().click();
  await boss.getByRole("button", { name: "Approve" }).click();
  await expect(boss.getByText(/^Approved: /)).toBeVisible();
  await boss.waitForTimeout(7000);  // the decision is sent when the Approve button's fuse (P21 H2) burns out
  await ctx.close();

  // Buyer: send, log supplier update, receive, invoice with three-way match (PUR-03, PUR-06)
  await page.goto(poUrl);
  await page.getByRole("button", { name: "Send to supplier" }).click();
  await expect(page.getByText("PO emailed to supplier")).toBeVisible();
  await page.getByRole("button", { name: "Log supplier update" }).click();
  await page.getByLabel("What the supplier said").fill("Confirmed by email, ships Monday");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Supplier update logged")).toBeVisible();
  await page.getByRole("button", { name: "Receive goods" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Receive" }).click();
  await expect(page.getByText(/2 reserved for waiting orders/)).toBeVisible();
  await expect(page.getByText("on time").first()).toBeVisible();
  await page.getByRole("button", { name: "Record supplier invoice" }).click();
  await page.getByLabel("Invoice number").fill(`SI-${uid()}`);
  await page.getByRole("dialog").getByRole("button", { name: "Check and save" }).click();
  await expect(page.getByText("Invoice matched PO and receipts")).toBeVisible();

  // Logistics: order is ready, dispatch, shipping status, POD (LOG-02, LOG-06, LOG-08)
  const ctx2 = await browser.newContext();
  const log = await ctx2.newPage();
  await loginAs(log, request, "usr_logmgr", `/logistics/orders/${so.id}`);
  await expect(log.getByText("Ready to ship").first()).toBeVisible();
  await log.getByRole("button", { name: "Dispatch" }).click();
  await log.getByLabel("Carrier / shipping line").fill("2GO Express");
  await log.getByRole("dialog").getByRole("button", { name: "Dispatch" }).click();
  await expect(log.getByText("Dispatched; customer notified")).toBeVisible();
  await log.getByRole("button", { name: "Update status" }).click();
  await log.getByLabel("Note").fill("On the truck");
  await log.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(log.getByText("Status updated; customer notified")).toBeVisible();
  await log.getByRole("button", { name: "Upload proof of delivery" }).click();
  await log.getByLabel("Received by").fill("Guard on duty");
  await log.getByLabel("File (PDF or photo)").setInputFiles(PDF);
  await log.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(log.getByText("Delivered; proof stored with the order")).toBeVisible();
  await expect(log.getByRole("link", { name: "proof.pdf" })).toBeVisible();
  await expect(log.getByText(/Customer update sent/).first()).toBeVisible(); // LOG-04 on status change
  await ctx2.close();

  // Finance: USD wire with proof of transfer (LOG-07)
  const ctx3 = await browser.newContext();
  const fin = await ctx3.newPage();
  await loginAs(fin, request, "usr_fin", `/logistics/orders/${so.id}`);
  await fin.getByRole("button", { name: "Record payment" }).click();
  const pay = fin.getByRole("dialog");
  // defaults to the order's currency; the wording follows currency and method (no "USD wire" on a peso payment)
  await expect(pay.getByText(/^Bank transfer in PHP, with/)).toBeVisible();
  await pay.getByLabel("Currency").click();
  await fin.getByRole("option", { name: "USD", exact: true }).click();
  await expect(pay.getByText(/^USD wire transfer, with/)).toBeVisible();
  await fin.getByLabel("Amount").fill("170.00");
  await fin.getByLabel("Invoice number").fill("INV-E2E");
  await fin.getByLabel("Bank reference").fill(`FT${uid()}`);
  await fin.getByLabel(/Proof of payment/).setInputFiles(PDF);
  await fin.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(fin.getByText("Payment recorded")).toBeVisible();
  await expect(fin.getByText("USD 170.00").first()).toBeVisible();
  await ctx3.close();
});

test("LOG-03 LOG-05 delay check and 5-day updates run", async ({ request }) => {
  const admin = await apiAs(request, "usr_admin");
  for (const job of ["delay_check", "customer_updates"]) {
    expect((await admin.post(`/admin/jobs/${job}/run`)).body.status).toBe("ok");
  }
});

test("PUR-03 lead-time page lists supplier on-time rates", async ({ page, request }) => {
  await loginAs(page, request, "usr_purmgr", "/purchasing/lead-times");
  await expect(page.getByRole("cell", { name: /Kinetic Contactors GmbH/ })).toBeVisible();
});
