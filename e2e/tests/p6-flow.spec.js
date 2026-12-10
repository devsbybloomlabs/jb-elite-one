// P6 exit flow through the UI: ticket -> AI suggestions -> dispatch -> work order -> GPS check-in -> after-work
// report -> ticket resolved, next PM date set, CEO dashboard digest and repair KPIs.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, loginFullDashboard, uid } = require("../support/helpers");

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
const CUSTOMER = { code: "CUS-0002", name: "Laguna Microdevices", serial: "TH-5800-0100979" };
const ENGINEER = { id: "usr_fse_ph", name: "Arnel Torres" };

test.use({ geolocation: { latitude: 14.1952, longitude: 121.1242 }, permissions: ["geolocation"] });

test("P6 flow SVC-01 SVC-02 SVC-03 SVC-05 SVC-06 SVC-07 SVC-09: ticket to dispatch to report to digest", async ({ page, request }) => {
  test.setTimeout(180_000);
  const subject = `Flow ${uid()} handler stops on vacuum error`;
  const mgr = await apiAs(request, "usr_svcmgr");

  // 1. the service manager opens the ticket for the customer's machine
  await loginAs(page, request, "usr_svcmgr", "/service");
  await page.getByRole("button", { name: "New ticket" }).click();
  const dlg = page.getByRole("dialog");
  await dlg.getByRole("button", { name: "Customer", exact: true }).click();
  await page.getByPlaceholder("Search customer name or code").last().fill("Laguna");
  await page.getByRole("option", { name: new RegExp(CUSTOMER.name) }).click();
  await dlg.getByLabel("Machine", { exact: true }).click();
  await page.getByRole("option", { name: new RegExp(CUSTOMER.serial) }).click();
  await dlg.getByLabel("Subject").fill(subject);
  await dlg.getByLabel("Description").fill("Vacuum error E-114 after warm up, lots stuck at the input");
  await dlg.getByRole("button", { name: "Open ticket" }).click();
  await expect(page).toHaveURL(/\/service\/tickets\/tkt_/);
  const ticketId = page.url().split("/").pop();

  // 2. AI troubleshooting from machine history and past tickets
  await expect(page.getByRole("heading", { name: "AI troubleshooting" })).toBeVisible();
  await expect(page.getByText("Suggested steps")).toBeVisible();

  // 3. dispatch: ranked engineers, assign the PH engineer (reason when not the top available pick)
  const ranked = (await mgr.get(`/service/tickets/${ticketId}/dispatch`)).body;
  const top = ranked.candidates.find((c) => c.available);
  await page.getByRole("button", { name: `Assign ${ENGINEER.name}` }).click();
  if (!top || top.user_id !== ENGINEER.id) {
    const d = page.getByRole("dialog");
    await d.getByLabel("Reason").fill("Engineer who knows this site");
    await d.getByRole("button", { name: "Assign anyway" }).click();
  }
  await expect(page.getByText(`Assigned to ${ENGINEER.name}`).first()).toBeVisible();

  // 4. work order scheduled (assigning opens the Schedule dialog by itself)
  await page.getByRole("dialog").getByRole("button", { name: "Schedule", exact: true }).click();
  await expect(page.getByText(/Work order .* scheduled/)).toBeVisible();
  const wo = (await mgr.get(`/service/tickets/${ticketId}`)).body.work_orders[0];

  // 5. the engineer checks in on site with GPS and a photo, then files the after-work report
  await loginAs(page, request, ENGINEER.id, "/service/my");
  await expect(page.getByRole("heading", { name: "My jobs" })).toBeVisible();
  // the dev DB holds hundreds of open test jobs for this engineer, so open this one directly
  await page.goto(`/service/work-orders/${wo.id}`);
  await expect(page.getByText(/Got your position/)).toBeVisible();
  await page.locator("#wo-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
  await page.getByRole("button", { name: "Check in", exact: true }).click();
  await expect(page.getByText("Checked in, repair clock started")).toBeVisible();
  await page.getByLabel("Findings").fill("Vacuum pad worn on head 2");
  await page.getByLabel("Actions taken").fill("Replaced the vacuum pad and ran 200 test cycles");
  await page.getByLabel("Root cause").fill("Worn vacuum pad");
  await page.getByLabel("Customer sign-off name").fill("Line supervisor");
  await page.getByRole("button", { name: "File report" }).click();
  await expect(page.getByRole("heading", { name: /After-work report SR/ })).toBeVisible();

  // 6. ticket resolved first time, next PM date set for the machine
  const t = (await mgr.get(`/service/tickets/${ticketId}`)).body;
  expect(t.status).toBe("resolved");
  expect(t.first_time_fix).toBe(true);
  const report = t.reports[0];
  const pm = (await mgr.get(`/service/pm?q=${CUSTOMER.serial}`)).body.items.find((p) => p.serial_no === CUSTOMER.serial);
  expect(pm, "PM schedule for the machine").toBeTruthy();
  expect(pm.last_done).toBe(new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Manila" }));
  expect(pm.next_due > pm.last_done).toBeTruthy();

  // 7. the CEO dashboard lists the report, and the engineer's KPIs count the repair
  // P21 D folded the separate "After-work reports" block into the daily digest's engineer reports (newest first)
  await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
  const digest = page.getByRole("region", { name: "Daily digest" });
  await expect(digest.getByText(report.number)).toBeVisible();
  const m = (await mgr.get("/service/metrics")).body;
  expect(m.by_engineer.find((e) => e.user_id === ENGINEER.id)?.resolved).toBeGreaterThan(0);
});
