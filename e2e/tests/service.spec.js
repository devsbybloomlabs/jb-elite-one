// P6 Service & Field Engineering through the UI: tickets, AI troubleshooting, dispatch, map, work orders with GPS
// check-in, after-work reports, KPIs, SLA, PM, contracts, PM parts quotes and the engineers' assistant.
const { test, expect } = require("@playwright/test");
const { API, apiAs, loginAs, tokenFor, uid } = require("../support/helpers");

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
// Laguna Microdevices (CUS-0002, JBE-PH) and its seeded test handler; the fake GPS is on its site pin
const CUSTOMER = { code: "CUS-0002", name: "Laguna Microdevices", serial: "TH-5800-0100979" };
const ENGINEER = { id: "usr_fse_ph", name: "Arnel Torres" };

test.use({ geolocation: { latitude: 14.1952, longitude: 121.1242 }, permissions: ["geolocation"] });

async function newTicket(mgr, extra = {}) {
  const r = await mgr.post("/service/tickets", {
    customer_code: CUSTOMER.code, serial_no: CUSTOMER.serial, subject: `E2E ${uid()} handler vacuum error`,
    description: "Vacuum error on pick and place after warm up", priority: "normal", source: "staff", ...extra,
  });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return r.body;
}

test.describe("P6 service", () => {
  test("SVC-01 manager opens a ticket for a customer's machine and sees the SLA clock", async ({ page, request }) => {
    const subject = `E2E ${uid()} jams on pick and place`;
    await loginAs(page, request, "usr_svcmgr", "/service");
    await expect(page.getByRole("heading", { name: "Service tickets" })).toBeVisible();
    await page.getByRole("button", { name: "New ticket" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByRole("button", { name: "Customer", exact: true }).click();
    await page.getByPlaceholder("Search customer name or code").last().fill("Laguna");
    await page.getByRole("option", { name: new RegExp(CUSTOMER.name) }).click();
    await dlg.getByLabel("Machine", { exact: true }).click();
    await page.getByRole("option", { name: new RegExp(CUSTOMER.serial) }).click();
    await dlg.getByLabel("Subject").fill(subject);
    await dlg.getByLabel("Description").fill("Error E-114 every few cycles");
    await dlg.getByRole("button", { name: "Open ticket" }).click();
    await expect(page).toHaveURL(/\/service\/tickets\/tkt_/);
    await expect(page.getByRole("heading", { name: new RegExp(subject) })).toBeVisible();
    await expect(page.getByText(/SLA .*left/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Machine", exact: true })).toBeVisible();
    await expect(page.getByText(CUSTOMER.serial).first()).toBeVisible();
    // it is in the list and searchable
    await page.goto("/service");
    await page.getByLabel("Search tickets").fill(subject);
    await expect(page.getByRole("cell", { name: new RegExp(subject) })).toBeVisible();
  });

  test("SVC-02 AI troubleshooting suggests steps and flags false urgency", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const t = await newTicket(mgr);
    await loginAs(page, request, "usr_svcmgr", `/service/tickets/${t.id}`);
    await expect(page.getByRole("heading", { name: "AI troubleshooting" })).toBeVisible();
    await page.getByRole("button", { name: /Re-run|Suggest steps/ }).click();
    await expect(page.getByText("Suggestions refreshed")).toBeVisible();
    await expect(page.getByText("Suggested steps")).toBeVisible();
    // a customer whose "urgent" tickets were mostly minor gets the false-urgency check on a high ticket
    const list = (await mgr.get("/service/tickets?limit=300")).body.items;
    let flagged = null;
    for (const x of list.filter((i) => ["high", "critical"].includes(i.priority) || i.ai?.false_urgency).slice(0, 40)) {
      const d = (await mgr.get(`/service/tickets/${x.id}`)).body;
      if (d.ai?.false_urgency?.flag) { flagged = d; break; }
    }
    expect(flagged, "a seeded ticket carries a false-urgency flag").toBeTruthy();
    await page.goto(`/service/tickets/${flagged.id}`);
    await expect(page.getByText("Possible false urgency")).toBeVisible();
  });

  test("SVC-03 dispatch ranks engineers and the manager assigns one", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const t = await newTicket(mgr);
    const ranked = (await mgr.get(`/service/tickets/${t.id}/dispatch`)).body;
    expect(ranked.candidates.length).toBeGreaterThan(0);
    await loginAs(page, request, "usr_svcmgr", `/service/tickets/${t.id}`);
    await expect(page.getByRole("heading", { name: "Dispatch" })).toBeVisible();
    const pick = ranked.candidates.find((c) => c.user_id === ENGINEER.id) || ranked.candidates[0];
    const top = ranked.candidates.find((c) => c.available);
    await page.getByRole("button", { name: `Assign ${pick.name}` }).click();
    if (!top || top.user_id !== pick.user_id) {
      // not the best available match (or nobody is free): a reason is required and kept in the audit log
      const dlg = page.getByRole("dialog");
      await dlg.getByLabel("Reason").fill("Customer asked for this engineer");
      await dlg.getByRole("button", { name: "Assign anyway" }).click();
    }
    await expect(page.getByText(`Assigned to ${pick.name}`)).toBeVisible();
    await expect(page.getByText("assigned", { exact: true }).first()).toBeVisible();
    expect((await mgr.get(`/service/tickets/${t.id}`)).body.assigned_to.id).toBe(pick.user_id);
  });

  test("SVC-04 engineer shares location and the manager sees engineers on the map", async ({ page, request }) => {
    await loginAs(page, request, ENGINEER.id, "/service/my");
    await expect(page.getByRole("heading", { name: "My jobs" })).toBeVisible();
    await page.getByRole("button", { name: "Share my location" }).click();
    await expect(page.getByText("Location shared with dispatch")).toBeVisible();
    await loginAs(page, request, "usr_svcmgr", "/service/map");
    await expect(page.getByRole("heading", { name: "Dispatch and engineer map" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Engineer and ticket map" })).toBeVisible();
    await expect(page.getByText(ENGINEER.name).first()).toBeVisible();
    const map = (await (await apiAs(request, "usr_svcmgr")).get("/service/map")).body;
    expect(map.engineers.some((e) => e.user_id === ENGINEER.id && e.lat != null)).toBeTruthy();
  });

  test.describe.serial("work order to report", () => {
    let ticket;
    let woUrl;

    test("SVC-05 manager schedules a work order and the engineer checks in on site with GPS and a photo", async ({ page, request }) => {
      const mgr = await apiAs(request, "usr_svcmgr");
      ticket = await newTicket(mgr);
      const a = await mgr.post(`/service/tickets/${ticket.id}/assign`, { engineer_id: ENGINEER.id, override_reason: "e2e: engineer for this site" });
      expect(a.status, JSON.stringify(a.body)).toBe(200);
      await loginAs(page, request, "usr_svcmgr", `/service/tickets/${ticket.id}`);
      await page.getByRole("button", { name: "Schedule work order" }).click();
      const dlg = page.getByRole("dialog");
      await expect(dlg.getByLabel("Engineer", { exact: true })).toContainText(ENGINEER.name);
      await dlg.getByRole("button", { name: "Schedule", exact: true }).click();
      await expect(page.getByText(/Work order .* scheduled/)).toBeVisible();
      // week schedule shows it
      await page.goto("/service/work-orders");
      await expect(page.getByRole("region", { name: "Week schedule" })).toBeVisible();
      // the engineer finds it under My jobs and checks in
      const wo = (await mgr.get(`/service/tickets/${ticket.id}`)).body.work_orders[0];
      await loginAs(page, request, ENGINEER.id, "/service/my");
      await expect(page.getByRole("heading", { name: "My jobs" })).toBeVisible();
      // the dev DB holds hundreds of open test jobs for this engineer, so open this one directly
      await page.goto(`/service/work-orders/${wo.id}`);
      await expect(page).toHaveURL(/\/service\/work-orders\/wo_/);
      woUrl = page.url();
      await expect(page.getByText(/Got your position/)).toBeVisible();
      await page.locator("#wo-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
      await page.getByRole("button", { name: "Check in", exact: true }).click();
      await expect(page.getByText("Checked in, repair clock started")).toBeVisible();
      await expect(page.getByText("on site", { exact: true }).first()).toBeVisible();
      await expect(page.getByRole("img", { name: /Arrival at/ })).toBeVisible();
      expect((await mgr.get(`/service/tickets/${ticket.id}`)).body.status).toBe("in_progress");
    });

    test("SVC-06 engineer files the after-work report and the ticket resolves", async ({ page, request }) => {
      test.skip(!woUrl, "needs the SVC-05 work order");
      await loginAs(page, request, ENGINEER.id, woUrl.replace(/^https?:\/\/[^/]+/, ""));
      await expect(page.getByRole("heading", { name: "After-work report" })).toBeVisible();
      await page.getByLabel("Findings").fill("Vacuum pad worn, suction low on head 2");
      await page.getByLabel("Actions taken").fill("Replaced vacuum pad, cleaned suction line, ran 200 test cycles");
      await page.getByLabel("Root cause").fill("Worn vacuum pad");
      await page.getByLabel("Customer sign-off name").fill("Ramon Cruz");
      await page.getByRole("button", { name: "File report" }).click();
      await expect(page.getByRole("heading", { name: /After-work report SR/ })).toBeVisible();
      await expect(page.getByText("completed", { exact: true }).first()).toBeVisible();
      const mgr = await apiAs(request, "usr_svcmgr");
      const t = (await mgr.get(`/service/tickets/${ticket.id}`)).body;
      expect(t.status).toBe("resolved");
      expect(t.reports.length).toBeGreaterThan(0);
      // the CEO dashboard digest lists today's reports
      await loginAs(page, request, "usr_ceo", "/dashboard");
      await expect(page.getByRole("heading", { name: "After-work reports today" })).toBeVisible();
    });
  });

  test("SVC-05 a check-in far from the site is allowed but flagged with a warning", async ({ page, request, context }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const t = await newTicket(mgr);
    const start = new Date(); start.setHours(start.getHours() + 1, 0, 0, 0);
    const end = new Date(start.getTime() + 2 * 3600 * 1000);
    const wo = await mgr.post("/service/work-orders", { ticket_id: t.id, type: "repair", engineer_id: ENGINEER.id,
      scheduled_start: start.toISOString(), scheduled_end: end.toISOString() });
    expect(wo.status, JSON.stringify(wo.body)).toBe(200);
    await context.setGeolocation({ latitude: 14.30, longitude: 121.1242 }); // about 12 km north of the site pin
    await loginAs(page, request, ENGINEER.id, `/service/work-orders/${wo.body.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await page.locator("#wo-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/You checked in \d+(\.\d)? km from the customer's location, outside the [\d,]+ m check-in radius/).first()).toBeVisible();
    await expect(page.getByText(/The check-in was allowed but is flagged/)).toBeVisible();
    // the manager sees the flag on the work order list too
    await loginAs(page, request, "usr_svcmgr", `/service/work-orders/${wo.body.id}`);
    await expect(page.getByText(/Arnel Torres checked in .* outside the .* check-in radius/)).toBeVisible();
  });

  test("SVC-05 SVC-06 PLT-02 a view-only approver (CEO) sees no Cancel, Reschedule or report form on a work order", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const t = await newTicket(mgr);
    const start = new Date(); start.setHours(start.getHours() + 1, 0, 0, 0);
    const end = new Date(start.getTime() + 2 * 3600 * 1000);
    const wo = await mgr.post("/service/work-orders", { ticket_id: t.id, type: "repair", engineer_id: ENGINEER.id,
      scheduled_start: start.toISOString(), scheduled_end: end.toISOString() });
    expect(wo.status, JSON.stringify(wo.body)).toBe(200);
    await loginAs(page, request, "usr_ceo", `/service/work-orders/${wo.body.id}`);
    await expect(page.getByText(wo.body.number).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Cancel", exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Reschedule" })).toHaveCount(0);
    // the engineer arrives; the CEO still gets no report form (the route needs service:edit)
    const token = await tokenFor(request, ENGINEER.id);
    const ci = await request.post(`${API}/service/work-orders/${wo.body.id}/check-in`, {
      headers: { Authorization: `Bearer ${token}` },
      multipart: { lat: "14.1952", lng: "121.1242", photo: { name: "a.png", mimeType: "image/png", buffer: PNG } } });
    expect(ci.status(), await ci.text()).toBe(200);
    await page.reload();
    await expect(page.getByText(/is on site/)).toBeVisible();
    await expect(page.getByRole("button", { name: /File report|Submit report/ })).toHaveCount(0);
  });

  test("SVC-07 repair KPIs by engineer and repeat failures", async ({ page, request }) => {
    await loginAs(page, request, "usr_svcmgr", "/service/metrics");
    await expect(page.getByRole("heading", { name: "Repair KPIs" })).toBeVisible();
    const summary = page.getByRole("region", { name: "Service summary" });
    await expect(summary.getByText("First-time fix")).toBeVisible();
    await expect(summary.getByText("Avg first response")).toBeVisible();
    await expect(page.locator("th", { hasText: "First-time fix" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Repeat failures" })).toBeVisible();
    const m = (await (await apiAs(request, "usr_svcmgr")).get("/service/metrics")).body;
    expect(m.summary).toHaveProperty("first_time_fix_pct");
  });

  test("SVC-08 SLA countdown on tickets and the at-risk and breached watch", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const t = await newTicket(mgr, { priority: "critical" });
    await loginAs(page, request, "usr_svcmgr", `/service/tickets/${t.id}`);
    await expect(page.getByText(/SLA .*left/).first()).toBeVisible();
    await expect(page.getByText("Response due")).toBeVisible();
    await page.goto("/service/map");
    await expect(page.getByRole("heading", { name: "SLA watch" })).toBeVisible();
    await page.getByRole("group", { name: "SLA state" }).getByRole("button", { name: "breached" }).click();
    const breached = (await mgr.get("/service/sla?state=breached")).body.items;
    if (breached.length) await expect(page.getByText(breached[0].number).first()).toBeVisible();
    else await expect(page.getByText("No tickets past their SLA.")).toBeVisible();
  });

  test("SVC-09 preventive maintenance calendar per machine", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const pms = (await mgr.get("/service/pm")).body.items;
    expect(pms.length).toBeGreaterThan(0);
    // ?within=all opens the calendar on every machine (no dropdown far down a long page to fight with)
    await loginAs(page, request, "usr_svcmgr", "/service/pm?within=all");
    await expect(page.getByRole("heading", { name: "Preventive maintenance" })).toBeVisible();
    await expect(page.getByLabel("Due within")).toHaveText(/All machines/);
    const row = page.getByRole("row", { name: new RegExp(pms[0].serial_no) });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Edit" }).click();
    await expect(page.getByRole("dialog").getByLabel("Next due")).toHaveValue(pms[0].next_due);
  });

  test("SVC-10 contracts: create one and renew one that is expiring", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const day = (n) => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
    const soon = await mgr.post("/service/contracts", {
      customer_code: CUSTOMER.code, serials: [], start: day(-340), end: day(20), tier: "standard", value_minor: 9000000, currency: "PHP",
    });
    expect(soon.status, JSON.stringify(soon.body)).toBe(200);
    await loginAs(page, request, "usr_svcmgr", "/service/pm");
    await expect(page.getByRole("heading", { name: "Service contracts" })).toBeVisible();
    // create through the dialog
    await page.getByRole("button", { name: "New contract" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Find customer").fill("Laguna");
    await dlg.getByLabel("Customer", { exact: true }).click();
    await page.getByRole("option", { name: new RegExp(CUSTOMER.name) }).click();
    await dlg.getByLabel(new RegExp(CUSTOMER.serial)).check();
    await dlg.getByLabel("Contract value").fill("150000");
    await dlg.getByRole("button", { name: "Create contract" }).click();
    await expect(page.getByText(/Contract .* created/)).toBeVisible();
    // renew the one ending in 20 days
    await page.getByLabel("Expiring").click();
    await page.getByRole("option", { name: "Ends within 30 days" }).click();
    const row = page.getByRole("row", { name: new RegExp(soon.body.number) });
    await expect(row).toBeVisible();
    await row.getByRole("button", { name: "Renew" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Renew contract" }).click();
    await expect(page.getByText(/Renewed as /)).toBeVisible();
    // renewed early: the old contract keeps covering until its end and points at the renewal
    const old = (await mgr.get(`/service/contracts/${soon.body.id}`)).body;
    expect(old.status).toBe("active");
    expect(old.renewed_to).toBeTruthy();
  });

  test("SVC-11 parts quotation prepared ahead of a PM visit", async ({ page, request }) => {
    const mgr = await apiAs(request, "usr_svcmgr");
    const pms = (await mgr.get("/service/pm")).body.items;
    const quoted = pms.find((p) => p.quote?.number);
    const target = pms.find((p) => !p.quote && p.status !== "paused");
    await loginAs(page, request, "usr_svcmgr", "/service/pm?within=all");
    await expect(page.getByLabel("Due within")).toHaveText(/All machines/);
    if (target) {
      const row = page.getByRole("row", { name: new RegExp(target.serial_no) });
      await row.getByRole("button", { name: "Prepare quote" }).click();
      await expect(page.getByText("Parts quotation prepared")).toBeVisible();
      const after = (await mgr.get(`/service/pm/${target.id}`)).body;
      expect(after.quote?.number).toBeTruthy();
      await expect(row.getByText(after.quote.number)).toBeVisible();
    } else {
      expect(quoted, "a PM schedule with a quote").toBeTruthy();
      await expect(page.getByRole("row", { name: new RegExp(quoted.serial_no) }).getByText(quoted.quote.number)).toBeVisible();
    }
  });

  test("AI-03 engineer asks the technical support assistant", async ({ page, request }) => {
    await loginAs(page, request, ENGINEER.id, "/service/assistant");
    await expect(page.getByRole("heading", { name: "Technical support assistant" })).toBeVisible();
    await page.getByLabel("Describe the problem").fill("Handler shows vacuum error on pick and place");
    await page.getByLabel("Machine serial (optional)").fill(CUSTOMER.serial);
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Answer" })).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: /\w{4,}/ }).first()).toBeVisible();
  });
});
