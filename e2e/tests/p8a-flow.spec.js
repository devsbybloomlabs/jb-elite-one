// P8a end to end across modules: one new customer gets portal access, its people raise an RFQ and a ticket in the
// portal, JB Elite staff see both in Sales and Service, a Bloom Engage lead and a website inquiry from the same company
// domain land on that customer, and removing the domain cuts the portal users off.
const { test, expect } = require("@playwright/test");
const { API, apiAs, loginAs, uid } = require("../support/helpers");

const PASSWORD = "Portal!Flow-2026";

/** Portal user on `cust` through the real access path: request, staff approval, invite link, set password. */
async function portalUser(request, staff, cust, domain, role) {
  const email = `${role}.${uid()}@${domain}`;
  const name = `Flow ${role} ${uid()}`;
  expect((await request.post(`${API}/portal/request-access`, { data: { email, name, title: role } })).status()).toBe(202);
  const req = (await staff.get(`/portal/admin/customers/${cust.code}`)).body.requests.find((r) => r.email === email);
  expect(req, `pending access request for ${email}`).toBeTruthy();
  expect((await staff.post(`/portal/admin/requests/${req.id}/approve`, { portal_role: role })).status).toBe(200);
  const mail = (await staff.get(`/portal/admin/mock/invite-mail?email=${encodeURIComponent(email)}`)).body;
  const token = new URL(mail.link).searchParams.get("token");
  const set = await request.post(`${API}/portal/set-password`, { data: { token, password: PASSWORD } });
  expect(set.ok(), await set.text()).toBeTruthy();
  const login = await request.post(`${API}/portal/login`, { data: { email, password: PASSWORD } });
  expect(login.ok(), await login.text()).toBeTruthy();
  return { email, name, token: (await login.json()).access_token };
}

async function asPortal(page, token, path) {
  await page.addInitScript((t) => window.localStorage.setItem("jb_portal_token", t), token);
  await page.goto(path);
}

test.describe("P8a flow", () => {
  test("CSX-01..05 MKT-04 WEB-05 portal RFQ and ticket reach staff, Bloom lead and website inquiry match the customer, domain removal revokes", async ({ browser, request }) => {
    test.setTimeout(180_000);
    const staff = await apiAs(request, "usr_salesmgr");
    const cust = (await staff.post("/customers", { name: `P8a Flow ${uid()}`, company_id: "JBE-PH", country: "PH",
      account_owner_email: "rep.ph@jbelite.demo" })).body;
    const domain = `p8a-flow-${uid()}.example`;
    expect((await staff.put(`/portal/admin/customers/${cust.code}/domains`, { domains: [domain] })).status).toBe(200);
    const buyer = await portalUser(request, staff, cust, domain, "management");
    const engineer = await portalUser(request, staff, cust, domain, "engineer");

    // CSX-01 CSX-03: management raises an RFQ in the portal UI
    const customerCtx = await browser.newContext();
    const portal = await customerCtx.newPage();
    await asPortal(portal, buyer.token, "/portal/quotes");
    const rfqTitle = `Flow RFQ kits ${uid()}`;
    await portal.getByRole("button", { name: "New RFQ" }).click();
    await portal.getByLabel("What do you need?").fill(rfqTitle);
    await portal.getByLabel("Item 1 description").fill("Change kit for QFN 5x5");
    await portal.getByLabel("Quantity").fill("2");
    await portal.getByRole("button", { name: "Send RFQ" }).click();
    await expect(portal.getByRole("list", { name: "Requests for quotation" }).getByText(rfqTitle)).toBeVisible();
    await customerCtx.close();

    // CSX-05: the engineer raises a ticket in the portal UI
    const engCtx = await browser.newContext();
    const eng = await engCtx.newPage();
    await asPortal(eng, engineer.token, "/portal/tickets");
    await eng.getByRole("button", { name: "New ticket" }).click();
    const subject = `Flow vacuum fault ${uid()}`;
    await eng.getByLabel("Subject").fill(subject);
    await eng.getByLabel("Details").fill("Vacuum pick-up fails on station 3");
    await eng.getByRole("button", { name: "Raise ticket" }).click();
    await expect(eng.getByRole("heading", { name: subject })).toBeVisible();
    const ticketId = eng.url().split("/").pop();
    await engCtx.close();

    // staff: the RFQ is a deal on the customer page; the ticket opens in Service
    const staffCtx = await browser.newContext();
    const sp = await staffCtx.newPage();
    await loginAs(sp, request, "usr_salesmgr", `/sales/customers/${cust.code}`);
    await sp.getByRole("tab", { name: /^Deals/ }).click();
    await expect(sp.getByText(rfqTitle)).toBeVisible();
    await staffCtx.close();
    const svcCtx = await browser.newContext();
    const sv = await svcCtx.newPage();
    await loginAs(sv, request, "usr_svcmgr", `/service/tickets/${ticketId}`);
    await expect(sv.getByText(subject).first()).toBeVisible();
    await svcCtx.close();
    const t = (await (await apiAs(request, "usr_svcmgr")).get(`/service/tickets/${ticketId}`)).body;
    expect(t.source).toBe("portal");
    expect(t.customer_code).toBe(cust.code);

    // MKT-04: a Bloom Engage lead from the same company domain matches the customer
    const sim = (await staff.post("/marketing/mock/event", { type: "lead.created", data: {
      source: "bloomengage", lead_id: `flow-${uid()}`, name: "Flow Prospect", email: `new.person.${uid()}@${domain}`,
      company: cust.name, country: "PH", channel: "linkedin", message: "Interested in your handlers" } })).body;
    expect(sim.matched, JSON.stringify(sim)).toBe(cust.code);
    expect(sim.matched_by).toBe("domain");

    // WEB-05: a website inquiry from the domain is not trusted on its own: it waits in Leads with the customer as a
    // possible match, and a person attaches it
    const webEmail = `web.${uid()}@${domain}`;
    const web = await request.post(`${API}/public/inquiry`, {
      headers: { "X-Forwarded-For": `10.88.${Math.floor(Math.random() * 250)}.${Math.floor(Math.random() * 250) + 1}` },
      data: { kind: "contact", name: `Web Visitor ${uid()}`, email: webEmail, message: "Please call me about spares" } });
    expect(web.status()).toBe(202);
    const queued = (await staff.get(`/marketing/leads?source=website&q=${encodeURIComponent(webEmail)}`)).body.items;
    expect(queued.length, JSON.stringify(queued)).toBe(1);
    expect(queued[0].suggested_customer_code).toBe(cust.code);
    const leadsCtx = await browser.newContext();
    const lp = await leadsCtx.newPage();
    await loginAs(lp, request, "usr_salesmgr", "/marketing/leads");
    await lp.getByLabel("Search leads").fill(webEmail);
    // the search narrows after a short debounce; wait for this inquiry's own row
    await expect(lp.getByRole("button", { name: `Attach ${queued[0].name} to ${cust.name}` })).toBeVisible();
    await expect(lp.getByText(`Possible match (domain): ${cust.name}`)).toBeVisible();
    await lp.getByRole("button", { name: `Attach ${queued[0].name} to ${cust.name}` }).click();
    await expect(lp.getByText(`${queued[0].name} attached to ${cust.name}`)).toBeVisible();
    await leadsCtx.close();
    const attached = (await staff.get(`/marketing/leads/${queued[0].id}`)).body;
    expect(attached.status).toBe("matched");
    expect(attached.customer_code).toBe(cust.code);

    // CSX-02: removing the domain cuts the customer's portal users off on their next request
    expect((await staff.put(`/portal/admin/customers/${cust.code}/domains`, { domains: [] })).status).toBe(200);
    const me = await request.get(`${API}/portal/me`, { headers: { Authorization: `Bearer ${buyer.token}` } });
    expect(me.status()).toBe(401);
  });
});
