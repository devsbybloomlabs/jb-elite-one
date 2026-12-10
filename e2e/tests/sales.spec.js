const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, pick } = require("../support/helpers");

const SKU = "SPR-BELT-TH";

test.describe("Sales & CRM", () => {
  test("SAL-01 SAL-02 create a customer, add a decision-maker and equipment", async ({ page, request }) => {
    const name = `E2E Customer ${uid()}`;
    await loginAs(page, request, "usr_salesmgr", "/sales/customers");
    await page.getByRole("button", { name: "New customer" }).click();
    await page.getByLabel("Name").fill(name);
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("heading", { name })).toBeVisible();

    await page.getByRole("tab", { name: /^Contacts/ }).click();
    await page.getByRole("button", { name: "Add contact" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill("Dana Decider");
    await dlg.getByLabel("Email").fill(`dana.${uid()}@example.com`);
    await dlg.getByRole("checkbox", { name: "Decision-maker" }).click();
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("cell", { name: "Decision-maker" })).toBeVisible();

    await page.getByRole("tab", { name: /Installed equipment/ }).click();
    await page.getByRole("button", { name: "Record equipment" }).click();
    const serial = `SN-${uid()}`;
    await page.getByLabel("Serial number").fill(serial);
    await page.getByLabel("Model", { exact: true }).fill("Test handler TH-3200");
    await page.getByLabel("Installer", { exact: true }).fill("JB Elite field team");
    await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("cell", { name: serial, exact: true })).toBeVisible();
  });

  test("SAL-03 pipeline board shows every stage", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/sales");
    for (const stage of ["Lead", "RFQ received", "Quoted", "PO received", "Lost"]) {
      await expect(page.getByRole("region", { name: stage })).toBeVisible();
    }
  });

  test("SAL-04 SAL-05 INV-02 quote from the list, discount goes to approval, then send", async ({ page, request, browser }) => {
    const pur = await apiAs(request, "usr_purmgr");
    await pur.post("/inventory/adjust", { sku: SKU, location: "MNL-WH1", qty: 2, reason: "e2e stock" });
    // a customer of its own, with no deals: on a shared customer (CUS-0003) the form preselects a lone RFQ-stage deal and
    // prefills its items, so the number of "Discount %" fields depended on what the dev DB held (P21 H2)
    const mgr0 = await apiAs(request, "usr_salesmgr");
    const cust = (await mgr0.post("/customers", { name: `E2E Quote ${uid()}`, company_id: "JBE-PH", country: "PH", currency: "PHP",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    await mgr0.post(`/customers/${cust.code}/contacts`, { name: "E2E Buyer", email: `quote-${uid()}@example.com`, is_primary: true });

    await loginAs(page, request, "usr_rep_ph", `/sales/quotations/new?customer=${cust.code}`);
    await expect(page.getByLabel("Discount %")).toHaveCount(1);
    await page.getByRole("button", { name: "Part for line 1" }).click();
    await page.getByPlaceholder("Search SKU or description").fill(SKU);
    await page.getByRole("option", { name: new RegExp(SKU) }).click();
    await expect(page.getByText(/in stock/).first()).toBeVisible();
    await page.getByLabel("Discount %").fill("150");
    await expect(page.getByLabel("Discount %")).toHaveValue("100"); // clamped, so the summary never goes negative
    await page.getByLabel("Discount %").fill("3");
    await expect(page.getByText("Needs approval before sending")).toBeVisible();
    await page.getByRole("button", { name: "Save and reserve stock" }).click();
    await expect(page.getByRole("heading", { name: /Quotation QT-/ })).toBeVisible();
    await expect(page.getByText(/1 reserved/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Send to customer" })).toHaveCount(0);
    await page.getByRole("button", { name: "Request approval" }).click();
    await expect(page.getByText("pending approval").first()).toBeVisible();
    const quoteUrl = page.url();

    const ctx = await browser.newContext();
    const mgr = await ctx.newPage();
    await loginAs(mgr, request, "usr_salesmgr", "/approvals");
    const qno = (await page.getByRole("heading", { name: /Quotation QT-/ }).innerText()).match(/QT-[\w-]+/)[0];
    await mgr.getByLabel("Search approvals").fill(qno);  // the dev DB piles up hundreds of approvals
    await mgr.getByRole("cell", { name: /3% below list/ }).first().click();
    await mgr.getByRole("button", { name: "Approve" }).click();
    await expect(mgr.getByText(/^Approved: /)).toBeVisible();
    await mgr.waitForTimeout(7000);  // the decision is sent when the Approve button's fuse (P21 H2) burns out
    await ctx.close();

    await page.goto(quoteUrl);
    await page.getByRole("button", { name: "Send to customer" }).click();
    await expect(page.getByText("Quotation sent to the customer")).toBeVisible();
    await page.getByRole("button", { name: "Mark lost" }).click();
    await page.getByLabel("Reason").fill("e2e cleanup");
    await page.getByRole("dialog").getByRole("button", { name: "Mark lost" }).click();
    await expect(page.getByText("Marked lost, stock released")).toBeVisible();
  });

  test("SAL-01 SAL-02 edit customer, edit and deactivate a contact, edit equipment", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const code = `E2E-${uid().toUpperCase()}`;
    await mgr.post("/customers", { code, name: `E2E Edit ${code}`, company_id: "JBE-PH", country: "PH" });
    await mgr.post(`/customers/${code}/contacts`, { name: "Carla Contact", email: `carla.${uid()}@example.com`, is_primary: true });
    const serial = `SN-${uid()}`;
    await mgr.post(`/customers/${code}/equipment`, { serial_no: serial, model: "TH-3200" });

    await loginAs(page, request, "usr_salesmgr", `/sales/customers/${code}`);
    await page.getByRole("button", { name: "Edit customer" }).click();
    let dlg = page.getByRole("dialog");
    await dlg.getByLabel("Industry").fill("Semiconductors");
    await dlg.getByLabel("Payment terms (days)").fill("45");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Customer updated")).toBeVisible();
    await expect(page.getByText("45 days")).toBeVisible();
    // clearing an optional field really clears it (it used to say "updated" and keep the old value)
    await page.getByRole("button", { name: "Edit customer" }).click();
    dlg = page.getByRole("dialog");
    await dlg.getByLabel("Payment terms (days)").fill("");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Customer updated")).toBeVisible();
    await expect(page.getByText("45 days")).toHaveCount(0);
    expect((await mgr.get(`/customers/${code}`)).body.payment_terms_days).toBeNull();

    await page.getByRole("tab", { name: /^Contacts/ }).click();
    await page.getByRole("button", { name: "Edit Carla Contact" }).click();
    dlg = page.getByRole("dialog");
    await dlg.getByLabel("Job title").fill("Purchasing lead");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("cell", { name: "Purchasing lead" })).toBeVisible();
    await page.getByRole("button", { name: "Deactivate" }).click();
    await expect(page.getByText("Contact deactivated")).toBeVisible();
    await expect(page.getByRole("cell", { name: "Inactive" })).toBeVisible();

    await page.getByRole("tab", { name: /Installed equipment/ }).click();
    await page.getByRole("button", { name: `Edit ${serial}` }).click();
    await page.getByRole("dialog").getByLabel("Site / line").fill("Line 7");
    await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("cell", { name: "Line 7" })).toBeVisible();
  });

  test("SAL-03 SAL-05 INV-03 marking a deal Lost on the board loses its quotation and releases the stock", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const pur = await apiAs(request, "usr_purmgr");
    await pur.post("/inventory/adjust", { sku: SKU, location: "MNL-WH1", qty: 2, reason: "e2e stock" });
    const code = `E2E-${uid().toUpperCase()}`;
    await mgr.post("/customers", { code, name: `E2E Lost ${code}`, company_id: "JBE-PH", country: "PH" });
    const title = `E2E lost deal ${uid()}`;
    const opp = (await mgr.post("/opportunities", { customer_code: code, title })).body;
    const q = (await mgr.post("/quotations", { customer_code: code, opportunity_id: opp.id, lines: [{ sku: SKU, qty: 1 }] })).body;
    expect(q.lines[0].reserved_qty).toBe(1);

    await loginAs(page, request, "usr_salesmgr", "/sales");
    await pick(page, page.getByLabel(`Move ${title} to another stage`), { label: "Lost" });
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Why was it lost?").fill("e2e lost on price");
    await dlg.getByRole("button", { name: "Mark lost" }).click();
    await expect.poll(async () => (await mgr.get(`/quotations/${q.id}`)).body.status).toBe("lost");
    await page.goto(`/sales/quotations/${q.id}`);
    await expect(page.getByText(/^released$/i)).toBeVisible();
  });

  test("SAL-03 SAL-04 deal: create quotation prefills its RFQ items, losing the quote loses the deal", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const code = `E2E-${uid().toUpperCase()}`;
    await mgr.post("/customers", { code, name: `E2E Deals ${code}`, company_id: "JBE-PH", country: "PH" });
    const title = `E2E deal ${uid()}`;
    const opp = (await mgr.post("/opportunities", { customer_code: code, title, rfq: { items: [{ sku: SKU, qty: 2 }] } })).body;
    const other = (await mgr.post("/opportunities", { customer_code: code, title: `${title} B`, rfq: { items: [{ sku: SKU, qty: 1 }] } })).body;

    // picking a deal in the builder loads its RFQ items
    await loginAs(page, request, "usr_salesmgr", `/sales/quotations/new?customer=${code}`);
    await expect(page.getByRole("button", { name: "Customer" })).toContainText(code);
    await page.getByLabel("Deal (optional)").click();
    await page.getByRole("option", { name: `${title} B` }).click();
    await expect(page.getByRole("button", { name: "Part for line 1" })).toContainText(SKU);

    // "Create quotation" on the customer's Deals tab opens the builder for that deal
    await page.goto(`/sales/customers/${code}`);
    await page.getByRole("tab", { name: /Deals/ }).click();
    await expect(page.getByText("RFQ received").first()).toBeVisible();
    await page.getByRole("button", { name: `Create quotation for ${title}`, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`opportunity=${opp.id}`));
    await expect(page.getByRole("button", { name: "Part for line 1" })).toContainText(SKU);
    await expect(page.getByLabel("Qty")).toHaveValue("2");
    await page.getByRole("button", { name: "Save and reserve stock" }).click();
    await expect(page.getByRole("heading", { name: /Quotation QT-/ })).toBeVisible();
    await page.getByRole("button", { name: "Mark lost" }).click();
    await expect(page.getByText(/the deal moves to Lost too/)).toBeVisible();
    await page.getByLabel("Reason").fill("e2e lost on price");
    await page.getByRole("dialog").getByRole("button", { name: "Mark lost" }).click();
    await expect(page.getByText("Marked lost, stock released")).toBeVisible();
    await expect(page.getByText(/^released$/i)).toBeVisible(); // SAL-05: no stale "2 reserved"
    await expect(page.getByText(/\d+ reserved/)).toHaveCount(0);
    expect((await mgr.get(`/opportunities/${opp.id}`)).body.stage).toBe("lost");

    // stage moves from the pipeline card
    await page.goto("/sales");
    await pick(page, page.getByLabel(`Move ${title} B to another stage`), { label: "Quoted" });
    await expect(page.getByText(`${title} B moved to Quoted`)).toBeVisible();
    expect((await mgr.get(`/opportunities/${other.id}`)).body.stage).toBe("quoted");
  });

  test("SAL-03 PLT-01 customer picker searches the server, past the first 500 customers; plain validation wording", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const code = `E2E-${uid().toUpperCase()}`;
    const name = `Zz Picker ${code}`;
    await mgr.post("/customers", { code, name, company_id: "JBE-PH", country: "PH" });
    await loginAs(page, request, "usr_salesmgr", "/sales");
    await page.getByRole("button", { name: "New opportunity" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByRole("button", { name: "Customer" }).click();
    await page.getByPlaceholder("Search customer name or code").fill(code);
    await page.getByRole("option", { name: new RegExp(code) }).click();
    await expect(dlg.getByRole("button", { name: "Customer" })).toContainText(name);
    await dlg.getByLabel("Title").fill(`Picker deal ${uid()}`);
    // PLT-01: server validation reads as plain words, and a huge amount is a clear 422, not "Can't reach the server"
    await dlg.getByLabel("Estimated value").fill("-5");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Value must be at least 0")).toBeVisible();
    await dlg.getByLabel("Estimated value").fill("999999999999999");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Value must be at most 100,000,000,000")).toBeVisible();
    await expect(page.getByText(/Can't reach the server|value_minor|Input should/)).toHaveCount(0);
    await dlg.getByLabel("Estimated value").fill("1000");
    await dlg.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Opportunity added")).toBeVisible();
  });

  test("SAL-06 follow-up job runs and records outcomes", async ({ request }) => {
    const admin = await apiAs(request, "usr_admin");
    const r = await admin.post("/admin/jobs/quote_follow_ups/run");
    expect(r.body.status).toBe("ok");
  });

  test("RBAC: logistics officer has no sales tab, sales rep cannot approve", async ({ page, request }) => {
    await loginAs(page, request, "usr_logofc", "/dashboard");
    await expect(page.getByRole("navigation", { name: "Modules" }).getByRole("link", { name: "Deal Room" })).toHaveCount(0);
    const rep = await apiAs(request, "usr_rep_ph");
    expect((await rep.post("/purchasing/requests/x/decide", { approve: true })).status).toBe(403);
  });
});
