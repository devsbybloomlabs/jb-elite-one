// P14B: clock in/out from the top bar, locations that open in the app, and the CEO Simplified / Full toggle.
const { test, expect } = require("@playwright/test");
const { apiAs, confirmItsYou, loginAs, uid, closeClockRecorded } = require("../support/helpers");

const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

/** A fresh user with an employee record; returns the token and the display name. */
async function newPerson(request, roles) {
  const admin = await apiAs(request, "usr_admin");
  const fin = await apiAs(request, "usr_fin");
  const email = `p14-${uid()}@jbelite.demo`;
  const u = (await admin.post("/admin/users", { email, name: `Clock ${uid()}`, role_ids: roles, company_ids: ["JBE-PH"], department: "Sales" })).body;
  await fin.post("/hr/employees", { name: u.user.name, email, company_id: "JBE-PH", department: "Sales", position: "Tester", hire_date: "2024-01-15",
    user_id: u.user.id, pay: { basis: "monthly", base_minor: 3000000, allowances: [] } });
  const login = await request.post(`${API}/auth/login`, { data: { email, password: u.temporary_password } });
  return { token: (await login.json()).access_token, name: u.user.name, id: u.user.id, password: u.temporary_password };
}

async function pageFor(browser, token, geo) {
  const ctx = await browser.newContext(geo ? { geolocation: geo, permissions: ["geolocation"] } : {});
  const page = await ctx.newPage();
  await page.addInitScript((t) => localStorage.setItem("jb_token", t), token);
  return { ctx, page };
}

test.describe("P14B clock and maps", () => {
  test("P14B clock in from top bar is one tap and shows a running timer, then clock out", async ({ browser, request }) => {
    const me = await newPerson(request, ["staff"]);
    const { ctx, page } = await pageFor(browser, me.token); // no location permission: nothing to wait for
    await page.goto("/help");                          // any page, not Home
    const bar = page.locator(`[data-testid="topbar-clock"]:visible`);
    await expect(bar).toHaveText(/Clock in/);
    await bar.click();
    await confirmItsYou(page, me.password);                    // P22: passkey or password first
                                                               // then a short sheet asks about location
    const sheet = page.getByRole("dialog", { name: "Clock in" });
    await sheet.getByRole("button", { name: "Clock in without location" }).click();
    await sheet.locator('input[type="file"]').setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
    await sheet.getByLabel("I have read this notice").check();
    await sheet.getByRole("button", { name: "Clock in", exact: true }).click();
    await closeClockRecorded(page);  // P23: the sheet shows what was recorded, then Done
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.locator(`[data-testid="topbar-clock-timer"]:visible`)).toContainText(/Clocked in (under a minute|\d+m|\d+h)/);
    await page.goto("/home");                                  // the Home card shows the same state
    await expect(page.getByTestId("feed-clock-row")).toContainText("Clocked in");
    await page.locator(`[data-testid="topbar-clock"]:visible`).click();            // one tap out, after "Confirm it's you"
    await confirmItsYou(page, me.password);
    await expect(page.locator(`[data-testid="topbar-clock"]:visible`)).toContainText("Done today");
    await expect(page.getByTestId("feed-clock-done")).toContainText("Done");
    await ctx.close();
  });

  test.describe.serial("field rep with a geofence", () => {
    const state = {};
    test("P14B field rep clocks in from top bar through the capture sheet; outside the area asks a reason", async ({ browser, request }) => {
      const fin = await apiAs(request, "usr_fin");
      state.fenceName = `Makati office ${uid()}`;
      const f = await fin.post("/geofences", { name: state.fenceName, type: "office", company_id: "JBE-PH", lat: 14.5547, lng: 121.0244, radius_m: 200, roles: ["sales_rep"] });
      state.fenceId = f.body.id;
      state.me = await newPerson(request, ["sales_rep"]);
      const { ctx, page } = await pageFor(browser, state.me.token, { latitude: 14.5590, longitude: 121.0244, accuracy: 12 }); // about 480 m off
      state.ctx = ctx;
      await page.goto("/help");
      await page.locator(`[data-testid="topbar-clock"]:visible`).click();
      await confirmItsYou(page, state.me.password);
      const dlg = page.getByRole("dialog", { name: "Clock in" });
      await expect(dlg.getByText(/Exact location/)).toBeVisible({ timeout: 20000 });
      await expect(dlg.getByTestId("fence-status")).toContainText("outside your office or site area");
      await dlg.locator('input[type="file"]').setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
      await dlg.getByLabel("I have read this notice").check();
      await expect(dlg.getByRole("button", { name: "Clock in" })).toBeDisabled(); // reason still missing
      await dlg.getByLabel("Why are you clocking in here?").fill("Customer visit nearby");
      await dlg.getByRole("button", { name: "Clock in" }).click();
      await expect(page.locator(`[data-testid="topbar-clock-timer"]:visible`)).toBeVisible();
      state.token = state.me.token;
      await page.close();
    });

    test("P14B the clock-in post shows a place line that opens an in-app map with the photo", async ({ browser }) => {
      const { ctx, page } = await pageFor(browser, state.token);
      await page.goto("/home");
      const post = page.locator("[data-post]").filter({ hasText: "Clocked in" }).first();
      await expect(post.getByRole("button", { name: /Show on map: / })).toBeVisible();
      await expect(page.locator('a[href*="openstreetmap.org"]')).toHaveCount(0); // no links out
      await post.getByRole("button", { name: /Show on map/ }).click();
      const dlg = page.getByRole("dialog", { name: "Where this clock-in happened" });
      await expect(dlg.getByRole("region", { name: "Location map" })).toBeVisible();
      await expect(dlg.locator(".leaflet-container")).toBeVisible();
      await expect(dlg.getByRole("img", { name: "Taken at this location" })).toBeVisible();
      await ctx.close();
    });

    test("P14B HR attendance row shows the place and opens the same map with the clock-in photo", async ({ page, request }) => {
      await loginAs(page, request, "usr_fin", "/hr/attendance");
      const row = page.getByRole("row", { name: new RegExp(state.me.name) });
      await expect(row.getByRole("button", { name: /Show on map: / })).toBeVisible();
      await row.getByRole("button", { name: /Show on map/ }).click();
      const dlg = page.getByRole("dialog", { name: "Where they clocked in" });
      await expect(dlg.locator(".leaflet-container")).toBeVisible();
      await expect(dlg.getByRole("img", { name: "Taken at this location" })).toBeVisible();
    });

    test("P14B cleanup the geofence", async ({ request }) => {
      const fin = await apiAs(request, "usr_fin");
      await fin.del(`/geofences/${state.fenceId}`);
      await state.ctx?.close();
    });
  });

  test("P14B CEO dashboard Simplified and Full toggle is remembered", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/dashboard");
    await page.getByTestId("ceo-view-full").click();
    await expect(page.getByRole("region", { name: "Command Deck slides" })).toBeVisible();
    await page.getByTestId("ceo-view-simplified").click();
    const simple = page.getByTestId("ceo-simple");
    await expect(simple.getByRole("heading", { name: "What is going on" })).toBeVisible();
    await expect(simple.getByRole("heading", { name: "What needs you" })).toBeVisible();
    expect(await simple.locator("ol > li").count()).toBeLessThanOrEqual(3);
    await expect(page.getByRole("region", { name: "Command Deck slides" })).toHaveCount(0);
    await page.reload();                                       // remembered
    await expect(page.getByTestId("ceo-simple")).toBeVisible();
    await expect(page.getByTestId("ceo-view-simplified")).toHaveAttribute("aria-pressed", "true");
    await page.getByTestId("ceo-view-full").click();
    await expect(page.getByRole("region", { name: "Command Deck slides" })).toBeVisible();
    await page.reload();
    await expect(page.getByTestId("ceo-view-full")).toHaveAttribute("aria-pressed", "true");
  });
});
