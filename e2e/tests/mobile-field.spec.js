// Mobile field app (P9: MOB-03 visits, approvals, receipts; MOB-05 offline queue), run against the Expo web export.
//   Build: cd mobile && EXPO_PUBLIC_API_URL=http://localhost:8011 npx expo export -p web --output-dir dist-field
//   Serve: npx -y serve dist-field -l 3014 -s
//   E2E_MOBILE_URL (default http://localhost:3014), E2E_API_URL (default http://localhost:8011, DEMO_LOGIN=true),
//   E2E_SHOTS_DIR (optional: save screenshots there).
// Every run creates its own visits, approvals and claims with unique purposes so nothing depends on seed rows.
const { test, expect } = require("@playwright/test");

const APP = process.env.E2E_MOBILE_URL || "http://localhost:3014";
const API = (process.env.E2E_API_URL || "http://localhost:8011") + "/api";
const SITE = { latitude: 14.5547, longitude: 121.0244, accuracy: 12 }; // Makati, close to the demo customers
const PHOTO = Buffer.from("/9j/4AAQSkZJRgABAQAASABIAAD/4QBMRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAA6ABAAMAAAABAAEAAKACAAQAAAABAAAAQKADAAQAAAABAAAAMAAAAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs+EJ+/8AAEQgAMABAAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgICBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQABP/aAAwDAQACEQMRAD8A/IK00Tp8tdNaaJ0+Wu4tNE6fLXTWmidPlr++8Zn3mfE8N8TbanD2midPlrp7TRP9mu3tNE6fLXTWmidPlr5TGZ95n9AcN8TbanEWmidPlrprTRO22u4tNE7ba6a00TodtfJ4zPvM/oDhvibbU4i00Tp8tdNaaJ0+Wu3tNE/2a6e00Tp8tfKYzPvM/oDhvibbU//Q+PrTROny101ponT5a7i00Tp8tdNaaJ0+Wv6RxmfeZ/IXDfEu2pw9ponT5a6e00T/AGa7e00Tp8tdNaaJ0+Wvk8Zn3mf0Bw3xLtqcRaaJ0+WumtNE7ba7i00T/ZrprTROny18rjM+8z+gOG+JdtTh7TROny109ponT5a7e00Tttrp7TROny18njM+8z+gOG+JdtT/0YbTRP8AZrp7TROny13FponT5a6a00Tp8tfT4zPvM/y94b4m21OHtNE6fLXTWmidPlruLTROny101ponT5a+UxmfeZ/QHDfE22pxFponT5a6a00TttruLTRP9mumtNE6fLXyeMz7zP6A4b4m21OHtNE6HbXTWmif7NdxaaJ22101ponT5a+UxmfeZ/QHDfE22p//2Q==", "base64"); // a 64x48 JPEG, generated for this suite
const uid = () => Math.random().toString(36).slice(2, 8);
// Store screenshots only when asked: E2E_SHOTS_DIR=<folder> (e.g. e2e/test-results/mobile-shots).
const SHOTS = process.env.E2E_SHOTS_DIR;
const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true }); };

/** Signed-in API client (demo login), for setup and for checking what the server actually stored. */
async function api(request, userId) {
  const r = await request.post(`${API}/auth/demo-login`, { data: { user_id: userId } });
  expect(r.ok(), `demo login ${userId} (DEMO_LOGIN=true?)`).toBeTruthy();
  const h = { Authorization: `Bearer ${(await r.json()).access_token}` };
  return {
    get: async (p) => (await request.get(API + p, { headers: h })).json(),
    post: async (p, data) => { const res = await request.post(API + p, { headers: h, data }); return { status: res.status(), body: await res.json() }; },
  };
}

async function signInAs(page, name) {
  await page.goto(`${APP}/login`);
  await page.getByRole("button", { name: `Demo sign in as ${name}` }).click();
  await expect(page.getByText(/^Hello, /)).toBeVisible({ timeout: 20000 });
}

/** Opens the native file chooser (camera and photo library both fall back to it on web) and gives it the fixture. */
async function attachPhoto(page, trigger, name = "site.jpg") {
  const [chooser] = await Promise.all([page.waitForEvent("filechooser", { timeout: 20000 }), trigger()]);
  await chooser.setFiles({ name, mimeType: "image/jpeg", buffer: PHOTO });
}

async function newPlannedVisit(rep, tag) {
  const list = await rep.get("/field/visits?mine=true&limit=1");
  const customer = list.items[0].customer_code;
  const r = await rep.post("/field/visits", { customer_code: customer, purpose: `E2E field ${tag} ${uid()}` });
  expect(r.status).toBe(200);
  return r.body; // { id, customer_name, purpose, status, ... }
}

// Tracing is off: Playwright's trace writer failed (ENOENT) while the offline test toggled the network, and hung it.
test.use({ viewport: { width: 390, height: 844 }, trace: "off" });

test.describe("Mobile field app (P9)", () => {
  test("MOB-03 rep signs in, opens a planned visit, checks in with GPS and a photo, adds notes, checks out", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(SITE);
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "online");

    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits/${visit.id}`);
    await expect(page.getByRole("heading", { name: visit.customer_name })).toBeVisible();
    await expect(page.locator('text="Planned" >> visible=true').first()).toBeVisible();

    await attachPhoto(page, () => page.getByRole("button", { name: "Check in at this visit" }).click());
    await expect(page.locator('text="Checked in" >> visible=true').first()).toBeVisible({ timeout: 20000 });
    await shot(page, "field-checked-in");
    // the screen shows the change at once; the server answers a moment later, so poll for it
    await expect.poll(async () => (await rep.get(`/field/visits/${visit.id}`)).status, { timeout: 20000 }).toBe("checked_in");
    const afterCheckIn = await rep.get(`/field/visits/${visit.id}`);
    expect(afterCheckIn.checkin.photo).toBeTruthy();
    expect(afterCheckIn.checkin.lat).toBeCloseTo(SITE.latitude, 3);

    const notes = `Met the buyer, they want a quote ${uid()}`;
    await page.getByLabel("Meeting notes").fill(notes);
    await page.getByRole("button", { name: "Save notes" }).click();
    await expect(page.getByText(`Saved: ${notes}`)).toBeVisible({ timeout: 20000 });
    await expect.poll(async () => (await rep.get(`/field/visits/${visit.id}`)).notes, { timeout: 20000 }).toBe(notes);

    await page.getByRole("button", { name: "Check out" }).click();
    await expect(page.locator('text="Completed" >> visible=true').first()).toBeVisible({ timeout: 20000 });
    await expect.poll(async () => (await rep.get(`/field/visits/${visit.id}`)).status, { timeout: 20000 }).toBe("completed");
    await shot(page, "field-completed");
  });

  test("MOB-03 a planned visit is listed under Planned and opens from the list", async ({ page, request }) => {
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "list");
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits`);
    await expect(page.getByRole("heading", { name: "Planned" })).toBeVisible();
    const card = page.getByRole("button", { name: `Visit to ${visit.customer_name}, Planned` }).filter({ hasText: visit.purpose });
    await expect(card.first()).toBeVisible({ timeout: 20000 });
    await card.first().click();
    await expect(page).toHaveURL(new RegExp(`/visits/${visit.id}`));
  });

  test("MOB-05 offline: check-in and notes are saved on the phone, then sync exactly once when back online", async ({ page, context, request }) => {
    test.setTimeout(150_000); // the outbox retries on a 30s cadence, so the sync can take a minute
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(SITE);
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "offline");

    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits/${visit.id}`);
    await expect(page.getByRole("heading", { name: visit.customer_name })).toBeVisible();

    await context.setOffline(true);
    await attachPhoto(page, () => page.getByRole("button", { name: "Check in at this visit" }).click());
    await expect(page.locator("text=Saved offline, will sync >> visible=true").first()).toBeVisible({ timeout: 20000 });
    await expect(page.locator('text="Checked in" >> visible=true').first()).toBeVisible();

    const notes = `Offline notes ${uid()} for the sync test`;
    await page.getByLabel("Meeting notes").fill(notes);
    await page.getByRole("button", { name: "Save notes" }).click();
    await expect(page.getByText(`Notes for ${visit.customer_name}: Saved offline, will sync`)).toBeVisible({ timeout: 20000 });
    await shot(page, "field-offline");
    expect((await rep.get(`/field/visits/${visit.id}`)).status).toBe("planned"); // nothing reached the server yet

    await context.setOffline(false);
    await expect.poll(async () => (await rep.get(`/field/visits/${visit.id}`)).notes, { timeout: 90000, intervals: [2000] }).toBe(notes);
    const synced = await rep.get(`/field/visits/${visit.id}`);
    expect(synced.status).toBe("checked_in");
    expect(synced.checkin).toBeTruthy();
    await expect(page.getByText("Saved offline, will sync")).toHaveCount(0, { timeout: 60000 });

    // exactly once: the server recorded one notes change and one check-in for this visit
    const admin = await api(request, "usr_admin");
    const audit = await admin.get(`/admin/audit?entity=visit&entity_id=${visit.id}&limit=100`);
    const actions = (audit.items || audit).map((e) => e.action);
    expect(actions.filter((a) => a === "visit.notes")).toHaveLength(1);
    expect(actions.filter((a) => a === "visit.checked_in")).toHaveLength(1);
  });

  test("MOB-03 approvals: a sales manager sees the request, cannot reject without a reason, then approves it", async ({ browser, request }) => {
    const rep = await api(request, "usr_rep_ph");
    const title = `E2E mobile approval ${uid()}`;
    const made = await rep.post("/approvals", { doc_type: "expense", title, amount_minor: 50000, currency: "PHP", reason: "Needs a manager sign-off" });
    expect(made.status).toBe(200);

    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    await signInAs(page, "Sales Manager");
    await page.goto(`${APP}/approvals`);
    await page.getByRole("button", { name: `Review ${title}` }).click();
    await expect(page.getByRole("heading", { name: title })).toBeVisible();

    await page.getByRole("button", { name: `Reject ${title}` }).click();
    await expect(page.getByText("Add a reason so the requester knows why")).toBeVisible();
    await page.getByLabel("Reason (required to reject)").fill("Not this quarter");
    await page.getByRole("button", { name: `Approve ${title}` }).click();
    await expect(page.locator('text="Approved" >> visible=true').first()).toBeVisible({ timeout: 20000 });

    const sm = await api(request, "usr_salesmgr");
    await expect.poll(async () => (await sm.get(`/approvals/${made.body.id}`)).status, { timeout: 20000 }).toBe("approved");
    await shot(page, "field-approval-done");
    await context.close();
  });

  test("MOB-03 receipt: photo is read, details prefilled, claim created and submitted", async ({ page, request }) => {
    const rep = await api(request, "usr_rep_ph");
    const merchant = `E2E Diner ${uid()}`;
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/expenses/new`);
    await attachPhoto(page, () => page.getByRole("button", { name: "Choose a receipt photo" }).click(), "receipt.jpg");
    await expect(page.getByText("Receipt attached. Details were read from it.")).toBeVisible({ timeout: 30000 });

    await page.getByLabel("Merchant").fill(merchant);
    await page.getByLabel("Amount").fill("245.50");
    await shot(page, "field-receipt");
    await page.getByRole("button", { name: "Submit claim for approval" }).click();

    await expect(page).toHaveURL(/\/expenses\/exp_/, { timeout: 30000 });
    await expect(page.getByRole("heading", { name: merchant })).toBeVisible();
    await expect(page.locator('text="submitted" >> visible=true').first()).toBeVisible({ timeout: 20000 });
    const claims = await rep.get("/expenses/claims?scope=mine&limit=20");
    const claim = claims.items.find((c) => c.merchant === merchant);
    expect(claim, "claim saved for this merchant").toBeTruthy();
    expect(claim.status).toBe("submitted");
    expect(claim.original).toEqual({ amount_minor: 24550, currency: "PHP" });
    expect(claim.receipt).toBeTruthy();
    await shot(page, "field-claim-submitted");
  });

  test("MOB-05 an expired session keeps the queue: sign in again as the same user sends it; another user cannot take over", async ({ page, request }) => {
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "expiry");
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits/${visit.id}`);
    await expect(page.getByRole("heading", { name: visit.customer_name })).toBeVisible();

    // the server says the session has expired for this write
    const cancelUrl = `**/api/field/visits/${visit.id}/cancel`;
    await page.route(cancelUrl, (r) => r.fulfill({ status: 401, contentType: "application/json", body: '{"detail":"Session expired"}' }));
    await page.getByLabel("Reason for cancelling").fill("Customer moved the meeting");
    await page.getByRole("button", { name: "Cancel visit" }).click();
    await expect(page).toHaveURL(/\/login/, { timeout: 20000 });
    await expect(page.getByText("Your session ended. Sign in again as Paolo Garcia to send 1 saved change.")).toBeVisible();
    await page.unroute(cancelUrl);
    expect((await rep.get(`/field/visits/${visit.id}`)).status).toBe("planned");

    // a different person is refused while Paolo's change is unsent
    await page.getByRole("button", { name: "Demo sign in as Sales Manager" }).click();
    await expect(page.getByText(/This phone has 1 saved change from Paolo Garcia that was not sent/)).toBeVisible();
    await page.getByRole("button", { name: "Cancel sign-in" }).click();
    expect((await rep.get(`/field/visits/${visit.id}`)).status).toBe("planned");

    // the same user signs in again: the queued cancel goes out once
    await page.getByRole("button", { name: "Demo sign in as Paolo Garcia" }).click();
    await expect(page.getByText(/^Hello, /)).toBeVisible({ timeout: 20000 });
    await expect.poll(async () => (await rep.get(`/field/visits/${visit.id}`)).status, { timeout: 30000 }).toBe("cancelled");
  });

  test("MOB-05 sign-out with unsent changes warns first; cached screens are per user and removed on sign-out", async ({ page, context, request }) => {
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "signout");
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits/${visit.id}`);
    await expect(page.getByRole("heading", { name: visit.customer_name })).toBeVisible();
    const cacheKeys = () => page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith("jb_cache:")));
    expect((await cacheKeys()).length).toBeGreaterThan(0);
    expect((await cacheKeys()).every((k) => k.startsWith("jb_cache:usr_rep_ph:"))).toBe(true);

    await context.setOffline(true);
    await page.getByLabel("Reason for cancelling").fill("Offline cancel that gets discarded");
    await page.getByRole("button", { name: "Cancel visit" }).click();
    await expect(page.locator("text=/Saved offline, will sync/ >> visible=true").first()).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: "Settings" }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByText(/This phone still has 1 unsent change/)).toBeVisible();
    await page.getByRole("button", { name: "Sign out anyway and discard 1 unsent change" }).click();
    await context.setOffline(false);
    await expect(page).toHaveURL(/\/login/, { timeout: 20000 });
    expect(await cacheKeys()).toEqual([]);
    expect(await page.evaluate(() => localStorage.getItem("jb_outbox_v1"))).toBe("[]");
    expect((await rep.get(`/field/visits/${visit.id}`)).status).toBe("planned");
  });

  test("MOB-01 a role with the \"*\" module wildcard sees every tab it may use", async ({ page }) => {
    await page.goto(`${APP}/login`);
    await page.getByRole("button", { name: "Demo sign in as Bloom Super Admin" }).click();
    await expect(page.getByText(/^Hello, /)).toBeVisible({ timeout: 20000 });
    await expect(page.getByLabel("Today", { exact: true })).toBeVisible();  // P11 Home: today's visits and tasks
    await expect(page.getByRole("button", { name: "My jobs" })).toBeVisible();
    for (const tab of ["Visits", "Jobs", "Expenses"]) await expect(page.getByRole("tab", { name: new RegExp(tab) })).toBeVisible();
  });

  test("MOB-03 offline Submit claim is queued as create then submit, and the claim arrives submitted", async ({ page, context, request }) => {
    test.setTimeout(120_000);
    const rep = await api(request, "usr_rep_ph");
    const merchant = `E2E Offline Diner ${uid()}`;
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/expenses/new`);
    await expect(page.getByLabel("Merchant")).toBeVisible();
    await context.setOffline(true);
    await page.getByLabel("Merchant").fill(merchant);
    await page.getByLabel("Amount").fill("1,2,3");
    await page.getByRole("button", { name: "Submit claim for approval" }).click();
    await expect(page.getByText("Use commas only between thousands, for example 1,234.50")).toBeVisible();
    await page.getByLabel("Amount").fill("0");
    await page.getByRole("button", { name: "Submit claim for approval" }).click();
    await expect(page.getByText("Amount must be more than 0")).toBeVisible();
    await page.getByLabel("Amount").fill("1,234.50");
    await page.getByRole("button", { name: "Submit claim for approval" }).click();
    await expect(page.getByText(/It will be created and submitted for approval when you are back online/)).toBeVisible({ timeout: 30000 });
    await context.setOffline(false);
    await expect.poll(async () => ((await rep.get("/expenses/claims?scope=mine&limit=30")).items.find((c) => c.merchant === merchant) || {}).status,
      { timeout: 60000, intervals: [2000] }).toBe("submitted");
  });

  test("MOB-05 a waiting item can be removed, and one whose photo is gone is parked with a clear reason", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(SITE);
    const rep = await api(request, "usr_rep_ph");
    const visit = await newPlannedVisit(rep, "filegone");
    await signInAs(page, "Paolo Garcia");
    await page.goto(`${APP}/visits/${visit.id}`);
    await expect(page.getByRole("heading", { name: visit.customer_name })).toBeVisible();
    const url = `**/api/field/visits/${visit.id}/check-in`;
    await page.route(url, (r) => r.abort("internetdisconnected"));
    await attachPhoto(page, () => page.getByRole("button", { name: "Check in at this visit" }).click());
    await expect(page.locator("text=Saved offline, will sync >> visible=true").first()).toBeVisible({ timeout: 20000 });
    await page.goto(`${APP}/sync`);
    await expect(page.getByRole("button", { name: /^Remove Check in/ })).toBeVisible(); // waiting, yet removable

    // the photo lived in this page's memory (web); after a reload it is gone, so the item can never be sent
    await page.unroute(url);
    await page.reload();
    await page.getByRole("button", { name: "Sync now" }).click();
    await expect(page.getByText("The photo or recording for this is no longer on the phone. Remove it and add it again.")).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: /^Remove Check in/ }).click();
    await expect(page.getByText("Everything is synced.")).toBeVisible();
    expect((await rep.get(`/field/visits/${visit.id}`)).status).toBe("planned");
  });
});

test.describe("P11 mobile Home", () => {
  test("P11 MOB-05 Home shows tiles and attendance, and a story posted offline syncs to the feed", async ({ page, context, request }) => {
    test.setTimeout(120_000);
    const word = `Mobstory_${Math.random().toString(36).slice(2, 8)}`;
    await page.goto(`${APP}/login`);
    await page.getByRole("button", { name: /Demo sign in as Paolo/ }).click();
    await expect(page.getByText(/^Hello, /)).toBeVisible({ timeout: 20000 });
    await expect(page.getByText("Unfinished tasks").or(page.getByText("Unfinished task"))).toBeVisible();
    await expect(page.getByLabel("Today", { exact: true })).toBeVisible();
    await context.setOffline(true);
    await page.getByLabel("What's happening?").fill(`Offline note #${word}`);
    await page.getByRole("button", { name: "Post", exact: true }).click();
    await expect(page.getByText("Saved offline, will sync")).toBeVisible({ timeout: 30000 });
    await context.setOffline(false);
    const rep = await api(request, "usr_rep_ph");
    await expect.poll(async () => (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).items.length, { timeout: 60000 }).toBe(1);
  });

  test("P11 SAL-08 a two-minute Sales activity report from the phone", async ({ page, request }) => {
    const word = `Mobrep_${Math.random().toString(36).slice(2, 8)}`;
    await page.goto(`${APP}/login`);
    await page.getByRole("button", { name: /Demo sign in as Paolo/ }).click();
    await expect(page.getByText(/^Hello, /)).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: "Report: Sales activity" }).click();
    await page.getByRole("checkbox", { name: "Phone call" }).click();
    await page.getByRole("checkbox", { name: "Moved forward" }).click();
    await page.getByLabel("What's happening?").fill(`Spares follow-up #${word}`);
    await page.getByRole("button", { name: "Post", exact: true }).click();
    const rep = await api(request, "usr_rep_ph");
    await expect.poll(async () => (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).items[0]?.report?.fields?.length || 0, { timeout: 30000 }).toBeGreaterThan(0);
    const post = (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).items[0];
    expect(post.tags.map((t) => t.slug)).toEqual(expect.arrayContaining(["activity:sales_activity", "activity:phone_call", "activity:moved_forward"]));
  });
});
