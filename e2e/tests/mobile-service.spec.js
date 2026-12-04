// Mobile field-service app (Expo web build, 390 px wide): MOB-03 engineer work orders, MOB-05 offline replay,
// MOB-06 location consent (web shows background location as unavailable), MOB-04 push status and device registration.
// Needs the backend (E2E_API_URL, default :8011 here) and the mobile web build served on E2E_MOBILE_SERVICE_URL
// (default http://localhost:3015). Build: cd mobile && EXPO_PUBLIC_API_URL=http://localhost:8011 npx expo export -p web
// --output-dir dist-service, then npx -y serve dist-service -l 3015 -s.
const { test, expect } = require("@playwright/test");
const { apiAs, tokenFor, uid } = require("../support/helpers");

const APP = process.env.E2E_MOBILE_SERVICE_URL || "http://localhost:3015";
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
const CUSTOMER = { code: "CUS-0002", name: "Laguna Microdevices", serial: "TH-5800-0100979" };
const ENGINEER = "usr_fse_ph"; // Arnel Torres, Philippines service engineer (covers CUS-0002)
const MANAGER = "usr_svcmgr";

test.use({
  viewport: { width: 390, height: 844 },
  geolocation: { latitude: 14.1952, longitude: 121.1242 }, // the customer's site pin, inside the check-in radius
  permissions: ["geolocation"],
});

/** The camera falls back to a file chooser on web; give it the test photo. Native capture: device checklist. */
async function attachPhoto(page, trigger) {
  const [chooser] = await Promise.all([page.waitForEvent("filechooser", { timeout: 20000 }), trigger()]);
  await chooser.setFiles({ name: "photo.png", mimeType: "image/png", buffer: PNG });
}

/** Opens the mobile app signed in as a demo user: the session token lives in sessionStorage (secure.web.ts). */
async function openAs(page, request, userId, path) {
  const token = await tokenFor(request, userId);
  await page.addInitScript((t) => window.sessionStorage.setItem("jb_mobile_token", t), token);
  await page.goto(`${APP}${path}`);
}

/** A ticket for the customer's machine, booked as a repair work order for the engineer, starting now. */
async function bookJob(request) {
  const mgr = await apiAs(request, MANAGER);
  const t = await mgr.post("/service/tickets", {
    customer_code: CUSTOMER.code, serial_no: CUSTOMER.serial, subject: `Mobile ${uid()} vacuum error`,
    description: "Vacuum error on pick and place after warm up", priority: "normal", source: "staff",
  });
  expect(t.status, JSON.stringify(t.body)).toBe(200);
  const wo = await mgr.post("/service/work-orders", {
    ticket_id: t.body.id, engineer_id: ENGINEER, type: "repair", scheduled_start: new Date().toISOString(),
  });
  expect(wo.status, JSON.stringify(wo.body)).toBe(200);
  return { ticketId: t.body.id, id: wo.body.id, number: wo.body.number };
}

const getJob = async (request, id) => (await (await apiAs(request, ENGINEER)).get(`/service/work-orders/${id}`)).body;

test("MOB-03 engineer sees the assigned job, goes en route, checks in with a photo and files the report", async ({ page, request }) => {
  test.setTimeout(120_000);
  const job = await bookJob(request);
  const sku = (await (await apiAs(request, ENGINEER)).get("/inventory/items?limit=1")).body.items[0].sku;

  await openAs(page, request, ENGINEER, "/jobs");
  await expect(page.getByRole("heading", { name: "My jobs" })).toBeVisible();
  await page.getByRole("button", { name: new RegExp(`Open job ${job.number}`) }).click();
  await expect(page.getByRole("heading", { name: CUSTOMER.name })).toBeVisible();
  await expect(page.getByText(`Serial ${CUSTOMER.serial}`)).toBeVisible();

  await page.getByRole("button", { name: "Mark en route to this job" }).click();
  await expect.poll(async () => (await getJob(request, job.id)).status).toBe("en_route");

  await attachPhoto(page, () => page.getByRole("button", { name: "Check in at the site with a photo and location" }).click());
  await expect.poll(async () => (await getJob(request, job.id)).status).toBe("on_site");
  expect((await getJob(request, job.id)).checkin?.photo).toBeTruthy();

  await page.getByRole("button", { name: "File after-work report" }).click();
  await expect(page).toHaveURL(new RegExp(`/jobs/report/${job.id}`));
  await page.getByLabel("What you found").fill("Vacuum pump seal worn, error E-114 after warm up");
  await page.getByLabel("What you did").fill("Replaced the seal kit and ran 50 cycles to confirm");
  await page.getByLabel("Find a part").fill(sku);
  await page.getByRole("button", { name: new RegExp(`Add part ${sku}`) }).click();
  await page.getByLabel("Customer sign-off name").fill("Maria Santos");
  await page.getByRole("button", { name: "File the after-work report" }).click();
  await expect(page).toHaveURL(new RegExp(`/jobs/${job.id}$`));
  await expect.poll(async () => !!(await getJob(request, job.id)).report).toBe(true);
  const filed = (await getJob(request, job.id)).report;
  expect(filed.parts_used.map((p) => p.sku)).toEqual([sku]);
  expect(filed.customer_signoff_name).toBe("Maria Santos");

  await attachPhoto(page, () => page.getByRole("button", { name: "Add a photo to the report" }).click());
  await expect.poll(async () => ((await getJob(request, job.id)).report?.photos || []).length).toBe(1);
});

test("MOB-05 offline: en route, check-in and the report wait on the phone and replay once when back online", async ({ page, context, request }) => {
  test.setTimeout(150_000);
  const job = await bookJob(request);
  const sku = (await (await apiAs(request, ENGINEER)).get("/inventory/items?limit=1")).body.items[0].sku;

  // online first, so the job is cached on the phone
  await openAs(page, request, ENGINEER, `/jobs/${job.id}`);
  await expect(page.getByRole("heading", { name: CUSTOMER.name })).toBeVisible();

  await context.setOffline(true);
  await page.getByRole("button", { name: "Mark en route to this job" }).click();
  await expect(page.locator("text=Saved offline, will sync >> visible=true").first()).toBeVisible();

  await attachPhoto(page, () => page.getByRole("button", { name: "Check in at the site with a photo and location" }).click());
  await expect(page.locator("text=Check in: Saved offline, will sync >> visible=true").first()).toBeVisible();

  await page.getByRole("button", { name: "File after-work report" }).click();
  await expect(page).toHaveURL(new RegExp(`/jobs/report/${job.id}`));
  await page.getByLabel("What you found").fill("Vacuum pump seal worn, error E-114 after warm up");
  await page.getByLabel("What you did").fill("Replaced the seal kit and ran 50 cycles to confirm");
  await page.getByLabel("Customer sign-off name").fill("Maria Santos");
  await page.getByRole("button", { name: "File the after-work report" }).click();
  await expect(page).toHaveURL(new RegExp(`/jobs/${job.id}$`));
  await expect(page.getByRole("heading", { name: "Waiting to sync" })).toBeVisible({ timeout: 30_000 });

  // nothing reached the server while offline
  expect((await getJob(request, job.id)).status).toBe("scheduled");

  // back online in the same page (the photo's blob URL lives as long as the page does); the queue sends in order
  await context.setOffline(false);
  await expect.poll(async () => (await getJob(request, job.id)).report?.id ?? null,
    { timeout: 90_000, intervals: [2000] }).toBeTruthy();
  const after = await getJob(request, job.id);
  expect(after.status).toBe("completed");
  expect(after.checkin).toBeTruthy();
  const reports = (await (await apiAs(request, MANAGER)).get(`/service/reports?ticket_id=${job.ticketId}`)).body;
  expect(reports.items.length).toBe(1);
  expect(sku).toBeTruthy();
});

test("MOB-06 consent: Settings shows the consent text, Agree records it, and web says background location is unavailable", async ({ page, request }) => {
  // start from "not agreed" on the server: an earlier run (or QA) may have left the engineer's consent granted
  await (await apiAs(request, ENGINEER)).post("/location/consent", { granted: false });
  await openAs(page, request, ENGINEER, "/settings");
  await expect(page.getByRole("heading", { name: "Share location at work" })).toBeVisible();
  await expect(page.getByText(/JB Elite records your phone's location/)).toBeVisible();
  await expect(page.getByText(/Background location is not available in the browser/)).toBeVisible();

  await page.getByRole("button", { name: "Read the location consent and agree" }).click();
  await page.getByRole("button", { name: "Agree to share location at work" }).click();
  await expect(page.getByText(/Background location only runs in the JB Elite phone app/)).toBeVisible();
  expect((await (await apiAs(request, ENGINEER)).get("/location/consent")).body.granted).toBe(true);

  await page.getByRole("button", { name: "Stop sharing my location" }).click();
  await expect.poll(async () => (await (await apiAs(request, ENGINEER)).get("/location/consent")).body.granted).toBe(false);
});

test("MOB-04 push: Settings says push is not set up on web, and a device token registers and removes", async ({ page, request }) => {
  await openAs(page, request, ENGINEER, "/settings");
  await expect(page.getByRole("heading", { name: "Notifications" })).toBeVisible();
  await expect(page.getByText("Push not set up on this build")).toBeVisible();

  const eng = await apiAs(request, ENGINEER);
  const token = `ExponentPushToken[e2e${uid()}abcdef]`;
  const reg = await eng.post("/devices", { token, platform: "web", app_version: "0.9.0" });
  expect(reg.status, JSON.stringify(reg.body)).toBe(200);
  expect((await eng.get("/devices/mine")).body.items.map((d) => d.id)).toContain(reg.body.id);
  await eng.post("/devices/unregister", { token });
  expect((await eng.get("/devices/mine")).body.items.map((d) => d.id)).not.toContain(reg.body.id);
});

test("MOB-06 the phone decides sharing on this phone; a withdrawal made offline is queued and reaches the server", async ({ page, context, request }) => {
  test.setTimeout(120_000);
  const eng = await apiAs(request, ENGINEER);
  const info = (await eng.get("/location/consent")).body;
  expect((await eng.post("/location/consent", { granted: true, version: info.version })).status).toBe(200);

  // agreed on the server, but this phone has never been set up
  await openAs(page, request, ENGINEER, "/settings");
  await expect(page.getByText("Sharing on this phone: off. Nothing is recorded from this phone.")).toBeVisible();
  await expect(page.getByText(/^Your agreement: given/)).toBeVisible();
  await page.getByRole("button", { name: "Turn on location sharing on this phone" }).click();
  await expect(page.getByText(/^Sharing on this phone: on/)).toBeVisible();

  await context.setOffline(true);
  await page.getByRole("button", { name: "Stop sharing my location" }).click();
  await expect(page.getByText("Stopped on this phone. The server is told when you are back online.")).toBeVisible({ timeout: 20000 });
  await expect(page.getByText(/^Sharing on this phone: off/)).toBeVisible();
  expect((await eng.get("/location/consent")).body.granted).toBe(true); // not sent yet
  await context.setOffline(false);
  await expect.poll(async () => (await eng.get("/location/consent")).body.granted, { timeout: 60000, intervals: [2000] }).toBe(false);
});
