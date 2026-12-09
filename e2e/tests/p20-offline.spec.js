// P20 offline first on the web: every field-day write made with no connection shows at once with a "Waiting to send"
// chip, is delivered when the connection is back, and the delivered record keeps the time it was DONE (captured
// offline), not the time it synced. Where the UI shows it, the record says "Sent offline, delivered <time>".
//
// Making the gap observable: the server treats a write older than 120 s as offline (backend/app/core/offline.py
// OFFLINE_AFTER_S). Instead of waiting minutes, each test installs Playwright's clock, winds the browser's clock back
// SKEW before acting offline (so `captured_at` is SKEW in the past) and puts it back to the real time before
// reconnecting. That is exactly "done SKEW ago, sent now".
const { test, expect } = require("@playwright/test");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { API, apiAs, loginAs, uid } = require("../support/helpers");

// The config asks for installed Google Chrome. Where it is missing, use E2E_CHROME_PATH or the newest Chrome for
// Testing / Chromium in Playwright's browser cache, so the spec still runs on that machine.
function fallbackBrowser() {
  if (process.env.E2E_CHROME_PATH) return process.env.E2E_CHROME_PATH;
  if (process.platform !== "darwin" || fs.existsSync("/Applications/Google Chrome.app")) return null;
  const cache = path.join(os.homedir(), "Library/Caches/ms-playwright");
  const dirs = fs.existsSync(cache) ? fs.readdirSync(cache).filter((d) => /^chromium-\d+$/.test(d)).sort((a, b) => b.split("-")[1] - a.split("-")[1]) : [];
  for (const d of dirs) {
    for (const app of ["chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
      "chrome-mac/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing", "chrome-mac/Chromium.app/Contents/MacOS/Chromium"]) {
      const exe = path.join(cache, d, app);
      if (fs.existsSync(exe)) return exe;
    }
  }
  return null;
}
const exe = fallbackBrowser();
if (exe) test.use({ channel: undefined, launchOptions: { executablePath: exe } });

const SKEW = 5 * 60_000;
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
const CUS_0003 = { latitude: 14.413, longitude: 120.864 };            // CUS-0003 site pin (field.spec.js)
const CUS_0002 = { code: "CUS-0002", serial: "TH-5800-0100979", geo: { latitude: 14.1952, longitude: 121.1242 } };
const DELIVERED = /Sent offline, delivered \d{1,2}:\d{2}\s?[ap]\.?m\.?/i;
// the key/value rows on a visit or work order: "Check-in sent offline" | "Delivered 2:15 AM"
const DELIVERED_AT = /^Delivered \d{1,2}:\d{2}\s?[ap]\.?m\.?$/i;

/** Go offline with the browser clock SKEW behind the real one. Returns the (fake) time the next action happens at. */
async function offlineInThePast(page, context) {
  await context.setOffline(true);
  const at = Date.now() - SKEW;
  await page.clock.setSystemTime(at);
  return at;
}

/** Put the browser clock back to the real time and reconnect; the outbox sends itself. */
async function backOnline(page, context) {
  await page.clock.setSystemTime(Date.now());
  await context.setOffline(false);
}

/** The record kept the time it was done offline (within the test's own few seconds), not the delivery time. */
function expectKeptTime(at, capturedFrom, label) {
  const t = new Date(at).getTime();
  expect(t, `${label}: kept the offline time`).toBeGreaterThanOrEqual(capturedFrom - 2000);
  expect(t, `${label}: not the delivery time`).toBeLessThan(capturedFrom + 90_000);
  expect(Date.now() - t, `${label}: older than the 120 s offline mark`).toBeGreaterThan(120_000);
}

function expectStamp(stamp, capturedFrom, label) {
  expect(stamp, `${label}: offline stamp`).toBeTruthy();
  expectKeptTime(stamp.captured_at, capturedFrom, `${label} captured_at`);
  expect(stamp.age_s, `${label}: age_s`).toBeGreaterThan(120);
  expect(new Date(stamp.received_at).getTime() - new Date(stamp.captured_at).getTime()).toBeGreaterThan(120_000);
}

const offlineBar = (page) => page.getByRole("status").filter({ hasText: /You are offline|you saved offline/ });

/** The outbox sheet lists what is waiting, in order, then closes empty once all of it is delivered. */
async function expectOutbox(page, labels, { ordered = true } = {}) {
  await page.getByTestId("outbox-open").click();
  const sheet = page.getByRole("dialog", { name: "Waiting to send" });
  await expect(sheet).toBeVisible();
  const rows = sheet.getByTestId("outbox-list").locator("li");
  await expect(rows).toHaveCount(labels.length);
  for (let i = 0; i < labels.length; i++) {
    const row = ordered ? rows.nth(i) : rows.filter({ hasText: new RegExp(`^${labels[i].replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`) });
    await expect(row).toContainText(labels[i]);
    await expect(row).toContainText("Waiting to send");
  }
  return { sheet, rows };
}

test.describe("P20 offline first on the web", () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.install({ time: new Date() });
  });

  test("P20 MOB-05 feed post: written offline, shown at once, delivered with its own time", async ({ page, context, request }) => {
    const word = `P20post_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/home");
    await expect(page.getByLabel("What's happening?")).toBeVisible();
    await page.getByRole("button", { name: "Location" }).click();
    const from = await offlineInThePast(page, context);
    await expect(offlineBar(page)).toContainText("You are offline");
    await page.getByLabel("What's happening?").fill(`Offline post #${word}`);
    await page.getByRole("button", { name: "Post", exact: true }).click();
    await expect(page.getByText(/Saved offline/)).toBeVisible();
    const pending = page.getByTestId("pending-post").filter({ hasText: word });
    await expect(pending).toBeVisible();
    await expect(pending).toContainText("Waiting to send");
    const { sheet, rows } = await expectOutbox(page, ["Post"]);
    await backOnline(page, context);
    await expect(rows).toHaveCount(0, { timeout: 30_000 });
    await expect(sheet).toBeHidden();
    await expect(offlineBar(page)).toHaveCount(0);
    const rep = await apiAs(request, "usr_rep_ph");
    let post;
    await expect.poll(async () => { [post] = (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).body.items; return !!post; }, { timeout: 30_000 }).toBe(true);
    expectKeptTime(post.at, from, "post.at");
    expectStamp(post.offline, from, "post");
    const card = page.locator(`article[data-post="${post.id}"]`);
    await expect(card).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("pending-post").filter({ hasText: word })).toHaveCount(0);
    await expect(card.getByTestId("offline-note")).toHaveText(DELIVERED);
    await expect(card.locator("time")).toHaveAttribute("datetime", post.at);
  });

  test("P20 MOB-05 comment on a post: queued offline under the post, delivered with its own time", async ({ page, context, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const word = `P20cmt_${uid()}`;
    const made = await request.post(`${API}/activity/stories`, { headers: rep.headers, multipart: { body: `Comment target #${word}`, visibility: "everyone" } });
    expect(made.ok(), await made.text()).toBeTruthy();
    const post = await made.json();
    await loginAs(page, request, "usr_rep_ph", "/home");
    const card = page.locator(`article[data-post="${post.id}"]`);
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "Comment", exact: true }).click();
    const box = card.getByLabel("Write a comment");
    await expect(box).toBeVisible();
    const from = await offlineInThePast(page, context);
    const text = `Offline comment ${word}`;
    await box.fill(text);
    await card.getByRole("button", { name: "Send", exact: true }).click();
    const pending = card.getByTestId("pending-comment");
    await expect(pending).toContainText(text);
    await expect(pending).toContainText("Waiting to send");
    await expect(card.getByRole("button", { name: "1 comment" })).toBeVisible();
    await expectOutbox(page, ["Comment"]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect(pending).toHaveCount(0, { timeout: 30_000 });
    const comments = (await rep.get(`/activity/posts/${post.id}/comments`)).body.items.filter((c) => c.body === text);
    expect(comments).toHaveLength(1);
    expectKeptTime(comments[0].at, from, "comment.at");
    expectStamp(comments[0].offline, from, "comment");
    const shown = card.locator("div.flex.gap-2\\.5", { hasText: text });
    await expect(shown).toContainText(DELIVERED);
    await expect(offlineBar(page)).toHaveCount(0);
  });

  test("P20 MOB-05 Home itinerary: a task ticked done offline shows done at once and keeps its time", async ({ page, context, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const title = `P20 task ${uid()}`;
    const due = new Date(Date.now() + 30 * 60_000).toISOString();
    const t = await rep.post("/comms/tasks", { title, due_at: due });
    expect(t.status, JSON.stringify(t.body)).toBe(200);
    await loginAs(page, request, "usr_rep_ph", "/home");
    const today = page.getByRole("region", { name: "Today", exact: true });
    await expect(today).toBeVisible();
    const more = today.getByRole("button", { name: /^Show all/ });
    if (await more.isVisible()) await more.click();
    const tick = today.getByRole("button", { name: `Mark "${title}" done` });
    await expect(tick).toBeVisible();
    const from = await offlineInThePast(page, context);
    await tick.click();
    await expect(page.getByText(/Saved offline\. It will be marked done/)).toBeVisible();
    const row = today.locator("li", { hasText: title });
    await expect(row).toContainText("Waiting to send");
    await expect(row.getByLabel("Done")).toBeVisible();
    await expect(tick).toHaveCount(0);
    await expectOutbox(page, [`Done: ${title}`]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect(row).not.toContainText("Waiting to send", { timeout: 30_000 });
    await expect(row.getByLabel("Done")).toBeVisible();
    const [done] = (await rep.get(`/comms/tasks?status=done&q=${encodeURIComponent(title)}`)).body.items;
    expect(done?.status).toBe("done");
    expectKeptTime(done.done_at, from, "task.done_at");
    expectStamp(done.offline, from, "task");
  });

  test("P20 SAL-07 visit check-in and check-out made offline are delivered with their own times", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0003);
    const rep = await apiAs(request, "usr_rep_ph");
    const v = (await rep.post("/field/visits", { customer_code: "CUS-0003", purpose: `P20 ${uid()}` })).body;
    expect(v.id, JSON.stringify(v)).toBeTruthy();
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    // check in with no connection
    const fromIn = await offlineInThePast(page, context);
    await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/Your check-in will send with this time/)).toBeVisible();
    await expectOutbox(page, [`Check in: ${v.customer_name}`]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect.poll(async () => (await rep.get(`/field/visits/${v.id}`)).body.status, { timeout: 30_000 }).toBe("checked_in");
    await expect(page.getByRole("button", { name: "Check out", exact: true })).toBeVisible({ timeout: 15_000 });
    // check out with no connection, a little later
    const fromOut = await offlineInThePast(page, context);
    await page.getByRole("button", { name: "Check out", exact: true }).click();
    await expect(page.getByText(/Your check-out will send with this time/)).toBeVisible();
    await expectOutbox(page, [`Check out: ${v.customer_name}`]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect.poll(async () => (await rep.get(`/field/visits/${v.id}`)).body.status, { timeout: 30_000 }).toBe("completed");
    await expect(offlineBar(page)).toHaveCount(0);
    const got = (await rep.get(`/field/visits/${v.id}`)).body;
    expectKeptTime(got.checkin.at, fromIn, "visit check-in");
    expectKeptTime(got.checkout_at, fromOut, "visit check-out");
    expectStamp(got.checkin_offline, fromIn, "visit check-in");
    expectStamp(got.checkout_offline, fromOut, "visit check-out");
    await expect(page.getByText("Checked out", { exact: true })).toBeVisible();
    // the Visit card says both were sent offline and when they arrived
    await expect(page.getByText("Check-in sent offline", { exact: true })).toBeVisible();
    await expect(page.getByText("Check-out sent offline", { exact: true })).toBeVisible();
    await expect(page.getByText(DELIVERED_AT)).toHaveCount(2);
  });

  test("P20 SAL-07 visit page keeps showing the visit with the waiting check-in while offline", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0003);
    const rep = await apiAs(request, "usr_rep_ph");
    const v = (await rep.post("/field/visits", { customer_code: "CUS-0003", purpose: `P20 ${uid()}` })).body;
    await loginAs(page, request, "usr_rep_ph", `/field/visits/${v.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await offlineInThePast(page, context);
    await page.locator("#arrival-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/Your check-in will send with this time/)).toBeVisible();
    try {
      await expect(page.getByText("Saved on this device, waiting to send.")).toBeVisible({ timeout: 5000 });
      await expect(page.getByRole("button", { name: "Check out", exact: true })).toBeVisible({ timeout: 2000 });
    } finally {
      await backOnline(page, context);  // let the queued check-in go, so the outbox is clean for the next test
      await expect.poll(async () => (await rep.get(`/field/visits/${v.id}`)).body.status, { timeout: 30_000 }).toBe("checked_in");
    }
  });

  test("P20 HR-03 clock out offline: the clock flips at once and the day keeps the offline time", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0003);
    const rep = await apiAs(request, "usr_rep_ph");
    const hr = await apiAs(request, "usr_hr");
    // clocked in today (set by HR, so the test repeats), and the clock-in privacy notice accepted (clock-out sends a location)
    const emp = (await rep.get("/hr/me")).body;
    const day = (await rep.get("/hr/me/attendance")).body.date;
    const set = await hr.put("/hr/attendance", { employee_id: emp.id, date: day, time_in: "00:01", time_out: null });
    expect(set.status, JSON.stringify(set.body)).toBe(200);
    const notice = (await rep.get("/hr/me/privacy")).body;
    if (!notice.accepted) expect((await rep.post("/hr/me/privacy/accept", { version: notice.version })).status).toBe(200);
    await loginAs(page, request, "usr_rep_ph", "/home");
    const row = page.getByTestId("feed-clock-row");
    await expect(row).toContainText("Clocked in");
    const from = await offlineInThePast(page, context);
    await page.getByTestId("feed-clock-out").click();
    await expect(page.getByText(/Your clock-out will send with this time/)).toBeVisible();
    const done = page.getByTestId("feed-clock-done");
    await expect(done).toContainText("Done for today");
    await expect(done).toContainText("Waiting to send");
    const { rows } = await expectOutbox(page, ["Clock out"]);
    await backOnline(page, context);
    await expect(rows).toHaveCount(0, { timeout: 30_000 });
    await expect(done).not.toContainText("Waiting to send", { timeout: 15_000 });
    await expect(offlineBar(page)).toHaveCount(0);
    const today = (await rep.get("/hr/me/attendance")).body.today;
    expectKeptTime(today.time_out, from, "attendance.time_out");
    expectStamp(today.clock_out_offline, from, "clock-out");
    // the attendance log should say the clock-out was sent offline
    await page.goto("/account/work/attendance");
    await expect(page.getByRole("row").nth(1)).toBeVisible();  // the month's rows are there
    const dayRow = page.getByRole("row").filter({ has: page.getByTestId("offline-note") });
    await expect(dayRow.first()).toContainText(DELIVERED, { timeout: 8000 });
  });

  test("P20 SVC-05 SVC-06 work order check-in and after-work report made offline are delivered with their own times", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0002.geo);
    const mgr = await apiAs(request, "usr_svcmgr");
    const fse = await apiAs(request, "usr_fse_ph");
    const wo = await bookWorkOrder(mgr);
    await loginAs(page, request, "usr_fse_ph", `/service/work-orders/${wo.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    // check in on site with no connection
    const fromIn = await offlineInThePast(page, context);
    await page.locator("#wo-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/Your check-in will send with this time/)).toBeVisible();
    await expectOutbox(page, [`Check in: ${wo.number}`]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect.poll(async () => (await fse.get(`/service/work-orders/${wo.id}`)).body.status, { timeout: 30_000 }).toBe("on_site");
    await expect(page.getByRole("heading", { name: "After-work report" })).toBeVisible({ timeout: 15_000 });
    // file the after-work report with no connection
    const fromRep = await offlineInThePast(page, context);
    const findings = `P20 findings ${uid()}`;
    await page.getByLabel("Findings").fill(findings);
    await page.getByLabel("Actions taken").fill("Replaced vacuum pad, ran 200 test cycles");
    await page.getByLabel("Customer sign-off name").fill("Ramon Cruz");
    await page.getByRole("button", { name: "File report" }).click();
    await expect(page.getByText(/Your report will send with this time/)).toBeVisible();
    await expectOutbox(page, [`After-work report: ${wo.number}`]);
    await page.keyboard.press("Escape");
    await backOnline(page, context);
    await expect.poll(async () => (await fse.get(`/service/work-orders/${wo.id}`)).body.status, { timeout: 30_000 }).toBe("completed");
    await expect(offlineBar(page)).toHaveCount(0);
    const got = (await fse.get(`/service/work-orders/${wo.id}`)).body;
    expectKeptTime(got.checkin.at, fromIn, "work order check-in");
    expectKeptTime(got.repair_start, fromIn, "repair start");
    expectStamp(got.checkin_offline, fromIn, "work order check-in");
    expect(got.report.findings).toBe(findings);
    expectKeptTime(got.report.created_at, fromRep, "report filed");
    expectKeptTime(got.report.repair_end, fromRep, "repair end");
    expectStamp(got.report.offline, fromRep, "report");
    // the report card shows when it was delivered
    await expect(page.getByRole("heading", { name: /After-work report SR/ })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(findings)).toBeVisible();
    // the report and the Work order card both say they were sent offline and when they arrived
    await expect(page.getByText("Sent offline", { exact: true })).toBeVisible();
    await expect(page.getByText("Check-in sent offline", { exact: true })).toBeVisible();
    await expect(page.getByText(DELIVERED_AT)).toHaveCount(2);
  });

  test("P20 SVC-05 work order page keeps showing the job with the waiting check-in while offline", async ({ page, context, request }) => {
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0002.geo);
    const mgr = await apiAs(request, "usr_svcmgr");
    const wo = await bookWorkOrder(mgr);
    await loginAs(page, request, "usr_fse_ph", `/service/work-orders/${wo.id}`);
    await expect(page.getByText(/Got your position/)).toBeVisible();
    await offlineInThePast(page, context);
    await page.locator("#wo-photo").setInputFiles({ name: "arrival.png", mimeType: "image/png", buffer: PNG });
    await page.getByRole("button", { name: "Check in", exact: true }).click();
    await expect(page.getByText(/Your check-in will send with this time/)).toBeVisible();
    try {
      await expect(page.getByText("Saved on this device, waiting to send.")).toBeVisible({ timeout: 5000 });
      await expect(page.getByRole("heading", { name: "After-work report" })).toBeVisible({ timeout: 2000 });
    } finally {
      await backOnline(page, context);
      await expect.poll(async () => (await mgr.get(`/service/work-orders/${wo.id}`)).body.status, { timeout: 30_000 }).toBe("on_site");
    }
  });

  /** Fill a claim with a receipt photo on /expenses/new with no connection; `submit` picks the button. */
  async function claimOffline(page, context, merchant, submit) {
    const from = await offlineInThePast(page, context);
    await page.getByTestId("receipt-file").setInputFiles({ name: "receipt.png", mimeType: "image/png", buffer: PNG });
    await expect(page.getByTestId("receipt-queued")).toBeVisible();
    await page.getByLabel("Merchant").fill(merchant);
    await page.getByLabel("Amount").fill("845.50");
    const button = submit ? page.getByRole("button", { name: /^Submit for approval/ }) : page.getByRole("button", { name: "Save draft" });
    await button.click();
    await expect(page.getByText(/The claim sends with this time/)).toBeVisible();
    await expect(page).toHaveURL(/\/expenses$/);
    const pending = page.getByTestId("pending-claims").locator("li", { hasText: merchant });
    await expect(pending).toContainText("Waiting to send");
    await expect(pending).toContainText("845.50");
    return from;
  }

  async function deliveredClaim(rep, merchant) {
    const [claim] = (await rep.get(`/expenses/claims?scope=mine&q=${encodeURIComponent(merchant)}`)).body.items;
    expect(claim, "the claim was delivered").toBeTruthy();
    expect(claim.receipt?.id, "the receipt uploaded first and was attached to the claim").toBeTruthy();
    return claim;
  }

  test("P20 EXP-01 expense claim with a receipt photo saved offline: waits in My claims, then the receipt and claim send in order with its own time", async ({ page, context, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const merchant = `P20 Merchant ${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/expenses/new");
    await expect(page.getByLabel("Merchant")).toBeVisible();
    const from = await claimOffline(page, context, merchant, false);
    const { rows } = await expectOutbox(page, ["Receipt: receipt.png", `Claim: ${merchant}`]);
    await backOnline(page, context);
    await expect(rows).toHaveCount(0, { timeout: 30_000 });
    await expect(page.getByTestId("pending-claims")).toHaveCount(0);
    await expect(page.getByText(merchant)).toBeVisible({ timeout: 15_000 });
    const claim = await deliveredClaim(rep, merchant);
    expect(claim.status).toBe("draft");
    expectKeptTime(claim.created_at, from, "claim.created_at");
    expectStamp(claim.offline, from, "claim");
  });

  test("P20 EXP-01 expense claim submitted offline: the claim sends before its submit and arrives submitted", async ({ page, context, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const merchant = `P20 Merchant ${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/expenses/new");
    await expect(page.getByLabel("Merchant")).toBeVisible();
    const from = await claimOffline(page, context, merchant, true);
    const { rows } = await expectOutbox(page, ["Receipt: receipt.png", `Claim: ${merchant}`, `Submit claim: ${merchant}`], { ordered: false });
    await expect(rows.first()).toContainText("Receipt: receipt.png");
    // The claim and its submit are queued in the same click with the same captured_at; the outbox keeps the order
    // they were made in, and flush() holds the submit until its claim is delivered.
    await expect(rows.nth(1)).toContainText(`Claim: ${merchant}`);
    await expect(rows.nth(2)).toContainText(`Submit claim: ${merchant}`);
    await backOnline(page, context);
    await expect(rows).toHaveCount(0, { timeout: 30_000 });
    await expect(page.getByTestId("pending-claims")).toHaveCount(0);
    const claim = await deliveredClaim(rep, merchant);
    expect(claim.status).toBe("submitted");
    expectKeptTime(claim.created_at, from, "claim.created_at");
    expectStamp(claim.offline, from, "claim");
  });

  test("P20 MOB-05 @mobile phone post written offline: waits in the feed and the outbox, delivered with its own time", async ({ page, context, request }) => {
    const word = `P20phone_${uid()}`;
    // the phone composer adds the location by default (its off switch is hidden, see the test below); offline the
    // phone still has a GPS fix
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation(CUS_0003);
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByTestId("phone-composer-open").click();
    const composer = page.getByTestId("phone-composer");
    await expect(composer).toBeVisible();
    const from = await offlineInThePast(page, context);
    await expect(composer.getByRole("status")).toContainText("You are offline, but you can still post");
    await composer.getByLabel("What's happening?").fill(`Phone post offline #${word}`);
    await composer.getByRole("button", { name: "Post", exact: true }).click();
    await expect(composer).toBeHidden();
    const pending = page.getByTestId("pending-post").filter({ hasText: word });
    await expect(pending).toBeVisible();
    await expect(pending).toContainText("Waiting to send");
    const { sheet, rows } = await expectOutbox(page, ["Post"]);
    await backOnline(page, context);
    await expect(rows).toHaveCount(0, { timeout: 30_000 });
    await expect(sheet).toBeHidden();
    const rep = await apiAs(request, "usr_rep_ph");
    let post;
    await expect.poll(async () => { [post] = (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).body.items; return !!post; }, { timeout: 30_000 }).toBe(true);
    expectKeptTime(post.at, from, "post.at");
    expectStamp(post.offline, from, "post");
    expect(post.via).toBe("android");
    expect(post.geo?.lat).toBeCloseTo(CUS_0003.latitude, 3);
    const card = page.locator(`article[data-post="${post.id}"]`);
    await expect(card).toBeVisible({ timeout: 15_000 });
    await expect(pending).toHaveCount(0);
    await expect(card.getByTestId("offline-note")).toHaveText(DELIVERED);
    await expect(card.locator("time").first()).toHaveAttribute("datetime", post.at);
  });

  test("P20 MOB-05 @mobile phone composer: Post settings opens above the composer so location can be switched off", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByTestId("phone-composer-open").click();
    await page.getByTestId("phone-composer").getByRole("button", { name: "Post settings" }).click();
    await page.getByRole("switch", { name: /Add my location/ }).click({ timeout: 4000 });
    await expect(page.getByRole("switch", { name: /Add my location/ })).toHaveAttribute("aria-checked", "false");
  });
});

async function bookWorkOrder(mgr) {
  const t = await mgr.post("/service/tickets", { customer_code: CUS_0002.code, serial_no: CUS_0002.serial, subject: `P20 ${uid()} handler vacuum error`,
    description: "Vacuum error after warm up", priority: "normal", source: "staff" });
  expect(t.status, JSON.stringify(t.body)).toBe(200);
  const start = new Date(Date.now() - 30 * 60_000), end = new Date(start.getTime() + 3 * 3600_000);
  const wo = await mgr.post("/service/work-orders", { ticket_id: t.body.id, type: "repair", engineer_id: "usr_fse_ph",
    scheduled_start: start.toISOString(), scheduled_end: end.toISOString() });
  expect(wo.status, JSON.stringify(wo.body)).toBe(200);
  return wo.body;
}
