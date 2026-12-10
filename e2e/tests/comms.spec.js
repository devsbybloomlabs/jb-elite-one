const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, nameOf, employeeOf, rx } = require("../support/helpers");

async function contactOf(request, code = "CUS-0003") {
  const admin = await apiAs(request, "usr_admin");
  return (await admin.get(`/customers/${code}`)).body.contacts[0];
}

async function inbound(request, data, as = "usr_salesmgr") {
  const api = await apiAs(request, as);
  const r = await api.post("/comms/mock/inbound", data);
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

test.describe("AI comms inbox", () => {
  test("COM-02 COM-03 COM-04 an RFQ email becomes a draft quotation and a reply someone sends", async ({ page, request }) => {
    const con = await contactOf(request);
    const subject = `RFQ E2E ${uid()}`;
    await loginAs(page, request, "usr_salesmgr", "/comms");
    await page.getByRole("button", { name: "Simulate inbound" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("From (email)").fill(con.email);
    await dlg.getByLabel("Sender name").fill(con.name);
    await dlg.getByLabel("Subject").fill(subject);
    await dlg.getByLabel("Message").fill("Hello, please quote 6 pcs SPR-BELT-TH and PIN-POGO-38 qty 2. Thanks");
    await dlg.getByRole("button", { name: "Send to inbox" }).click();

    await expect(page.getByRole("heading", { name: subject })).toBeVisible();
    await expect(page.getByText("Sorted as RFQ")).toBeVisible();
    const quoteLink = page.getByRole("link", { name: /^QT-/ });
    await expect(quoteLink).toBeVisible();
    const number = (await quoteLink.textContent()).trim();
    await expect(page.getByLabel("Reply")).toHaveValue(new RegExp(number));
    await page.getByRole("button", { name: "Send reply" }).click();
    await expect(page.getByText("Reply sent", { exact: true }).first()).toBeVisible();
    const who = await nameOf(request, "usr_salesmgr");
    await expect(page.getByText(new RegExp(`^Sent .* by ${rx(who).source}`))).toBeVisible();

    await quoteLink.click();
    await expect(page.getByRole("heading", { name: new RegExp(number) })).toBeVisible();
  });

  test("COM-05 COM-06 a low-confidence email waits for a person, who re-sorts it", async ({ page, request }) => {
    const subject = `Hello ${uid()}`;
    const msg = await inbound(request, { from_email: `someone.${uid()}@unknown.example`, subject, body: "Quick question for you." });
    expect(msg.status).toBe("in_review");
    await loginAs(page, request, "usr_salesmgr", `/comms/${msg.id}`);
    await expect(page.getByText(/Escalated: Confidence/)).toBeVisible();
    await page.getByLabel("Correct the category").click();
    await page.getByRole("option", { name: "Invoice" }).click();
    await page.getByRole("button", { name: "Apply" }).click();
    await expect(page.getByText("Re-sorted and routed")).toBeVisible();
    await expect(page.getByText("Finance", { exact: true })).toBeVisible();   // SALES-27: department shows as a word
  });

  test("COM-04 a complaint reply needs a manager before it is sent", async ({ page, request, browser }) => {
    const con = await contactOf(request);
    const msg = await inbound(request, { from_email: con.email, subject: `Damaged ${uid()}`,
      body: "The contactor arrived damaged and our line is down." });
    expect(msg.draft_reply.status).toBe("needs_review");

    await loginAs(page, request, "usr_rep_ph", `/comms/${msg.id}`);
    await expect(page.getByText(/Replies to complaints are checked by a person/)).toBeVisible();
    await expect(page.getByLabel("Reply")).toBeDisabled();
    await expect(page.getByRole("button", { name: "Send reply" })).toBeDisabled();

    const ctx = await browser.newContext();
    const mgr = await ctx.newPage();
    await loginAs(mgr, request, "usr_svcmgr", `/comms/${msg.id}`);
    await mgr.getByRole("button", { name: "Send reply" }).click();
    await expect(mgr.getByText("Reply sent", { exact: true }).first()).toBeVisible();
    await ctx.close();
  });

  test("COM-05 the assignee sees the task and marks it done", async ({ page, request }) => {
    const con = await contactOf(request);
    const subject = `Order status ${uid()}`;
    await inbound(request, { from_email: con.email, subject, body: "What is the status of our order? Delivery date please." });
    await loginAs(page, request, "usr_logofc", "/comms/tasks");
    await page.getByLabel("Search tasks").fill(subject);  // test rows pile up in the dev DB
    const row = page.getByRole("row", { name: new RegExp(subject) });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Done" }).click();
    // P21 H2: Done is a Fuse Button: the task is marked done when the ~6 s fuse ends
    await expect(page.getByText("Marked done")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("row", { name: new RegExp(subject) })).toHaveCount(0);
  });

  test("COM-08 CSX-06 a supplier email moves the purchase order date", async ({ page, request }) => {
    const buyer = await apiAs(request, "usr_purofc");
    const mgr = await apiAs(request, "usr_purmgr");
    const sku = `E2E-${uid().toUpperCase()}`;
    const pr = (await buyer.post("/purchasing/requests", { company_id: "JBE-PH", lines: [{ sku, qty: 3 }] })).body;
    await mgr.post(`/purchasing/requests/${pr.id}/decide`, { approve: true });
    let po = (await buyer.post("/purchasing/orders", { supplier_code: "SUP-0006", company_id: "JBE-PH", currency: "PHP",
      purchase_request_id: pr.id, lines: [{ sku, qty: 3, unit_price_minor: 100000 }] })).body;
    po = (await buyer.post(`/purchasing/orders/${po.id}/submit`)).body;
    if (po.status === "pending_approval") {
      const apr = (await mgr.get("/approvals/inbox")).body.items.find((a) => a.doc_id === po.id);
      await mgr.post(`/approvals/${apr.id}/decide`, { approve: true });
    }
    await buyer.post(`/purchasing/orders/${po.id}/send`);

    const msg = await inbound(request, { from_email: "sales@metroindustrial.example", from_name: "Metro Industrial",
      subject: `Revised date ${po.number}`, body: `Hello, ${po.number} will ship on 2027-02-12 instead.` }, "usr_purofc");
    await loginAs(page, request, "usr_purofc", `/comms/${msg.id}`);
    await expect(page.getByText(/^supplier update$/i).first()).toBeVisible();
    await page.getByRole("link", { name: po.number }).click();
    await expect(page.getByText("2027-02-12").first()).toBeVisible();
  });

  test("COM-07 a WhatsApp message lands in the same inbox", async ({ page, request }) => {
    const con = await contactOf(request);
    const msg = await inbound(request, { channel: "whatsapp", from_email: con.email, body: `Where is my order? ${uid()}` });
    await loginAs(page, request, "usr_salesmgr", `/comms/${msg.id}`);
    await expect(page.getByText(/via whatsapp/)).toBeVisible();
  });

  test("COM-02 staff without comms access don't see the inbox", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/dashboard");
    await expect(page.getByRole("navigation", { name: "Modules" }).getByRole("link", { name: "The Desk" })).toHaveCount(0);
  });
});
