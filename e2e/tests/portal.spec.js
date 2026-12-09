// P8a customer portal (CSX-01..05). Staff add a domain and approve, a customer requests access, sets a password from
// the invite, signs in and works inside their portal sections. Seeded portal users live on CUS-0003.
const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { API, apiAs, loginAs, uid } = require("../support/helpers");

const SEEDED = (role) => `portal.${role}@cus-0003.example`;

/** Portal session for a seeded portal user (DEMO_LOGIN), injected as jb_portal_token before the app boots. */
async function portalToken(request, email) {
  const r = await request.post(`${API}/portal/demo-login`, { data: { email } });
  expect(r.ok(), `portal demo login for ${email} (is DEMO_LOGIN=true?)`).toBeTruthy();
  return (await r.json()).access_token;
}

async function portalAs(page, request, role, path = "/portal") {
  const token = await portalToken(request, SEEDED(role));
  await page.addInitScript((t) => window.localStorage.setItem("jb_portal_token", t), token);
  await page.goto(path);
  return token;
}

async function portalGet(request, token, path) {
  const r = await request.get(`${API}/portal${path}`, { headers: { Authorization: `Bearer ${token}` } });
  expect(r.ok(), `${path} ${r.status()}`).toBeTruthy();
  return r.json();
}

async function pick(page, label, option) {
  await page.getByLabel(label, { exact: true }).click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

const portalNav = (page) => page.getByRole("navigation", { name: "Portal sections" });
const noSideScroll = (page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

/** A seeded CUS-0003 order that has a shipment with a tracking number. */
async function trackedOrder(request, token) {
  for (let skip = 0; skip < 400; skip += 100) {
    const { items } = await portalGet(request, token, `/orders?limit=100&skip=${skip}`);
    const o = items.find((x) => x.latest_shipment?.tracking_no);
    if (o || items.length < 100) return o;
  }
  return null;
}

test.describe("Customer portal (P8a)", () => {
  test("CSX-01 CSX-02 CSX-03 journey: staff add a domain, customer requests access, staff approve, invite sets a password, sign in, RFQ", async ({ page, request }) => {
    test.setTimeout(120_000);
    const staff = await apiAs(request, "usr_salesmgr");
    const cust = (await staff.post("/customers", { name: `Portal E2E ${uid()}`, company_id: "JBE-PH", country: "PH",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    const domain = `e2e-${uid()}.example`;
    const email = `buyer.${uid()}@${domain}`;
    const name = `Pia Buyer ${uid()}`;

    // staff: approve the company's email domain on the customer page
    await loginAs(page, request, "usr_salesmgr", `/sales/customers/${cust.code}`);
    await page.getByRole("tab", { name: "Portal access" }).click();
    await page.getByLabel("Add domain").fill(domain.toUpperCase());
    await page.getByRole("button", { name: "Add domain" }).click();
    await expect(page.getByRole("list", { name: "Approved domains" }).getByText(domain)).toBeVisible();

    // customer: request access (the reply never says whether the domain is known)
    await page.goto("/portal/request-access");
    await page.getByLabel("Company email").fill(email);
    await page.getByLabel("Full name").fill(name);
    await page.getByLabel("Job title").fill("Buyer");
    await page.getByRole("button", { name: "Send request" }).click();
    await expect(page.getByRole("heading", { name: "Request received" })).toBeVisible();

    // staff: approve with a portal role
    await page.goto(`/sales/customers/${cust.code}`);
    await page.getByRole("tab", { name: "Portal access" }).click();
    await expect(page.getByText(email)).toBeVisible();
    await pick(page, `Portal role for ${name}`, "Purchasing");
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByText(`Approved. Invite sent to ${email}`)).toBeVisible();
    await expect(page.getByText("Invited", { exact: true })).toBeVisible();

    // the invite email (mock outbox) carries a single-use link
    const mail = await staff.get(`/portal/admin/mock/invite-mail?email=${encodeURIComponent(email)}`);
    expect(mail.status).toBe(200);
    const link = new URL(mail.body.link);
    await page.goto(link.pathname + link.search);
    await expect(page.getByRole("heading", { name: "Set your password" })).toBeVisible();
    await page.getByLabel("New password").fill("Portal!E2E-2026");
    await page.getByLabel("Repeat password").fill("Portal!E2E-2026");
    await page.getByRole("button", { name: "Set password and sign in" }).click();
    await expect(page).toHaveURL(/\/portal\/orders$/);
    await expect(page.getByRole("heading", { name: "Orders" })).toBeVisible();

    // CSX-03 purchasing sees orders and pricing, never machines or tickets
    await expect(portalNav(page).getByRole("link", { name: "Quotes & RFQs" })).toBeVisible();
    await expect(portalNav(page).getByRole("link", { name: "Machines" })).toHaveCount(0);
    await expect(portalNav(page).getByRole("link", { name: "Tickets" })).toHaveCount(0);

    // the link works once
    await page.goto(link.pathname + link.search);
    await expect(page.getByRole("heading", { name: "Link not valid" })).toBeVisible();

    // sign out and back in with the new password
    await page.goto("/portal/orders");
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/portal\/login/);
    await page.getByLabel("Company email").fill(email);
    await page.getByLabel("Password").fill("Portal!E2E-2026");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Orders" })).toBeVisible();

    // raise an RFQ; it lands in the JB Elite pipeline as a portal opportunity
    const title = `Spare sensors ${uid()}`;
    await portalNav(page).getByRole("link", { name: "Quotes & RFQs" }).click();
    await page.getByRole("button", { name: "New RFQ" }).click();
    await page.getByLabel("What do you need?").fill(title);
    await page.getByLabel("Item 1 description").fill("Optical sensor, jam detect");
    await page.getByLabel("Part number (if known)").fill("SPR-SENS-OPT");
    await page.getByLabel("Quantity").fill("6");
    await page.getByRole("button", { name: "Send RFQ" }).click();
    await expect(page.getByRole("list", { name: "Requests for quotation" }).getByText(title)).toBeVisible();
    const opps = (await staff.get(`/opportunities?customer_code=${cust.code}`)).body.items;
    const opp = opps.find((o) => o.title === title);
    expect(opp.source).toBe("portal");
    expect(opp.stage).toBe("rfq");
  });

  test("CSX-02 staff invite a portal user directly from the customer's Portal access tab", async ({ page, request }) => {
    const staff = await apiAs(request, "usr_salesmgr");
    const cust = (await staff.post("/customers", { name: `Portal invite E2E ${uid()}`, company_id: "JBE-PH", country: "PH",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    const domain = `e2e-${uid()}.example`;
    expect((await staff.put(`/portal/admin/customers/${cust.code}/domains`, { domains: [domain] })).status).toBe(200);
    const email = `eng.${uid()}@${domain}`;
    await loginAs(page, request, "usr_salesmgr", `/sales/customers/${cust.code}`);
    await page.getByRole("tab", { name: "Portal access" }).click();
    await page.getByRole("button", { name: "Invite user" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Name").fill("Ivy Engineer");
    await dlg.getByLabel("Work email").fill(`ivy@not-${domain}`);
    await dlg.getByRole("button", { name: "Send invite" }).click();
    await expect(dlg.getByText("Pick a portal role.")).toBeVisible();
    await pick(page, "Portal role", "Engineer");
    await dlg.getByRole("button", { name: "Send invite" }).click();
    await expect(page.getByText("Use an email on one of this customer's approved domains")).toBeVisible();
    await dlg.getByLabel("Work email").fill(email);
    await dlg.getByRole("button", { name: "Send invite" }).click();
    await expect(page.getByText(`Invite sent to ${email}`)).toBeVisible();
    await expect(page.getByText(email, { exact: true })).toBeVisible();
    await expect(page.getByText("Invited", { exact: true })).toBeVisible();
    const mail = await staff.get(`/portal/admin/mock/invite-mail?email=${encodeURIComponent(email)}`);
    expect(mail.status).toBe(200);
    expect(mail.body.link).toContain("/portal/set-password?token=");
  });

  test("CSX-04 seeded purchasing user sees orders with delivery tracking", async ({ page, request }) => {
    const token = await portalAs(page, request, "purchasing", "/portal/orders");
    await expect(page.getByRole("heading", { name: "Orders" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Orders" }).getByRole("link").first()).toBeVisible();
    const order = await trackedOrder(request, token);
    expect(order, "seed has a CUS-0003 order with a tracked shipment").toBeTruthy();
    await page.goto(`/portal/orders/${order.id}`);
    await expect(page.getByRole("heading", { name: order.number })).toBeVisible();
    await expect(page.getByRole("list", { name: "Order progress" })).toBeVisible();
    await expect(page.getByText(`tracking ${order.latest_shipment.tracking_no}`).first()).toBeVisible();
    await expect(page.getByText("Order total")).toBeVisible(); // pricing role sees money
  });

  test("CSX-03 purchasing cannot reach Machines or Tickets, engineer cannot reach pricing", async ({ page, request }) => {
    await portalAs(page, request, "purchasing", "/portal/orders");
    await expect(portalNav(page).getByRole("link", { name: "Orders" })).toBeVisible();
    await expect(portalNav(page).getByRole("link", { name: "Machines" })).toHaveCount(0);
    await expect(portalNav(page).getByRole("link", { name: "Tickets" })).toHaveCount(0);
    await expect(portalNav(page).getByRole("link", { name: "Users" })).toHaveCount(0);
    const notice = (p) => p.getByRole("status").filter({ hasText: /is not available for your role/ });
    await page.goto("/portal/machines");
    await expect(notice(page)).toBeVisible();  // a hidden section says so in place instead of bouncing
    await page.goto("/portal/tickets/new");
    await expect(notice(page)).toBeVisible();

    const eng = await page.context().newPage();
    await portalAs(eng, request, "engineer", "/portal/quotes");
    await expect(notice(eng)).toBeVisible();
    await expect(portalNav(eng).getByRole("link", { name: "Quotes & RFQs" })).toHaveCount(0);
    await expect(portalNav(eng).getByRole("link", { name: "Machines" })).toBeVisible();
  });

  test("CSX-05 engineer raises a ticket on a machine; it is unassigned with SLA clocks", async ({ page, request }) => {
    const token = await portalAs(page, request, "engineer", "/portal/machines");
    await expect(page.getByRole("heading", { name: "Machines" })).toBeVisible();
    const machine = (await portalGet(request, token, "/machines")).items[0];
    await page.getByRole("list", { name: "Machines" }).getByText(`Serial ${machine.serial_no}`, { exact: false }).click();
    await expect(page.getByText("Parts due for replacement")).toBeVisible();
    await page.getByRole("link", { name: "Report a problem" }).click();
    const subject = `Jam alarm lane 2 ${uid()}`;
    await page.getByLabel("Subject").fill(subject);
    await pick(page, "Urgency", "Urgent: production is affected");
    await page.getByLabel("Details").fill("Stops every hour since this morning");
    await page.getByRole("button", { name: "Raise ticket" }).click();
    await expect(page.getByRole("heading", { name: subject })).toBeVisible();
    await expect(page.getByText("Ticket raised in the portal")).toBeVisible();
    await expect(page.getByText("Not assigned yet")).toBeVisible();
    const id = page.url().split("/").pop();
    const staff = await apiAs(request, "usr_svcmgr");
    const t = (await staff.get(`/service/tickets/${id}`)).body;
    expect(t.source).toBe("portal");
    expect(t.serial_no).toBe(machine.serial_no);
    expect(t.assigned_to).toBeNull();
    expect(t.sla.resolution_due_at).toBeTruthy();
  });

  test("CSX-02 portal admin sees their users and pending requests", async ({ page, request }) => {
    await portalAs(page, request, "admin", "/portal/users");
    await expect(page.getByRole("heading", { name: "Users", exact: true })).toBeVisible();
    await expect(page.getByText(SEEDED("engineer"))).toBeVisible();
    await expect(page.getByText("(you)")).toBeVisible();
    await expect(page.getByRole("heading", { name: /^Access requests/ })).toBeVisible();
  });

  test("CSX-01 staff and portal sessions stay apart", async ({ page, request }) => {
    const token = await portalToken(request, SEEDED("management"));
    const r = await request.get(`${API}/customers`, { headers: { Authorization: `Bearer ${token}` } });
    expect([401, 403]).toContain(r.status());
    await page.goto("/portal/orders");
    await expect(page).toHaveURL(/\/portal\/login/);
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  });

  test("CSX-01 portal pages pass axe (serious and critical)", async ({ page, request }) => {
    const blocking = (r) => r.violations.filter((v) => ["serious", "critical"].includes(v.impact));
    const show = (vs) => vs.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0]?.target}`).join("\n");
    for (const path of ["/portal/login", "/portal/request-access"]) {
      await page.goto(path);
      await expect(page.getByRole("heading").first()).toBeVisible();
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, `${path}\n${show(v)}`).toEqual([]);
    }
    const token = await portalAs(page, request, "management", "/portal/orders");
    const order = await trackedOrder(request, token);
    for (const path of ["/portal/orders", `/portal/orders/${order.id}`, "/portal/quotes", "/portal/quotes/rfq/new", "/portal/users"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, `${path}\n${show(v)}`).toEqual([]);
    }
    const eng = await page.context().newPage();
    await portalAs(eng, request, "engineer", "/portal/tickets");
    for (const path of ["/portal/tickets", "/portal/tickets/new", "/portal/machines"]) {
      await eng.goto(path);
      await eng.waitForLoadState("networkidle");
      const v = blocking(await new AxeBuilder({ page: eng }).analyze());
      expect(v, `${path}\n${show(v)}`).toEqual([]);
    }
  });

  test("CSX-01 CSX-04 portal fits a 390 px phone @mobile", async ({ page, request }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const token = await portalAs(page, request, "purchasing", "/portal/orders");
    await expect(page.getByRole("heading", { name: "Orders" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
    await expect(portalNav(page).getByRole("link", { name: "Quotes & RFQs" })).toBeVisible();
    expect(await noSideScroll(page)).toBe(true);
    const order = await trackedOrder(request, token);
    await page.goto(`/portal/orders/${order.id}`);
    await expect(page.getByRole("heading", { name: order.number })).toBeVisible();
    expect(await noSideScroll(page)).toBe(true);
    await page.goto("/portal/quotes/rfq/new");
    await expect(page.getByRole("heading", { name: "New request for quotation" })).toBeVisible();
    expect(await noSideScroll(page)).toBe(true);
    await page.goto("/portal/request-access");
    await expect(page.getByRole("button", { name: "Send request" })).toBeVisible();
    expect(await noSideScroll(page)).toBe(true);
  });
});
