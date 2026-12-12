// Shared helpers. Sign-in uses the DEMO_LOGIN endpoint, so no passwords live in tests.
const { expect } = require("@playwright/test");

const API = (process.env.E2E_API_URL || "http://localhost:8001") + "/api";

async function tokenFor(request, userId) {
  const r = await request.post(`${API}/auth/demo-login`, { data: { user_id: userId } });
  expect(r.ok(), `demo login for ${userId} (is DEMO_LOGIN=true?)`).toBeTruthy();
  return (await r.json()).access_token;
}

/** Signed-in API client for setup and assertions. */
async function apiAs(request, userId) {
  const headers = { Authorization: `Bearer ${await tokenFor(request, userId)}` };
  const call = async (method, path, data) => {
    const r = await request.fetch(`${API}${path}`, { method, headers, data });
    return { status: r.status(), body: r.headers()["content-type"]?.includes("json") ? await r.json() : await r.text() };
  };
  return {
    headers,
    get: (p) => call("GET", p),
    post: (p, d) => call("POST", p, d),
    put: (p, d) => call("PUT", p, d),
    patch: (p, d) => call("PATCH", p, d),
    del: (p) => call("DELETE", p),
  };
}

/** Open the app already signed in as a demo user (token injected before the app boots). */
async function loginAs(page, request, userId, path = "/") {
  const token = await tokenFor(request, userId);
  await page.addInitScript((t) => window.localStorage.setItem("jb_token", t), token);
  await page.goto(path);
  return token;
}

/** Open the CEO dashboard on its Full view (the Simplified view is the default since P14B). */
async function loginFullDashboard(page, request, userId, path = "/dashboard") {
  await page.addInitScript((id) => window.localStorage.setItem(`jb_ceo_view:${id}`, "full"), userId);
  return loginAs(page, request, userId, path);
}

/** Sign in through the real form. */
async function loginWithForm(page, email, password) {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

/**
 * P22 "Confirm it's you": clocking in or out asks for a passkey or the password first. Fills the password and waits for
 * the sheet to close. `password: null` takes the offline way out ("Go on without checking"), which only shows offline.
 */
/** P23: go past "Plan your day first" or "Before you clock out" when it opens (the specs that are not about them). */
async function passDayGate(page) {
  const gate = page.getByTestId("clock-anyway").or(page.getByTestId("eod-clock-out"));
  try {
    await gate.first().waitFor({ state: "visible", timeout: 5000 });
    await gate.first().click();
  } catch { /* no gate this time */ }
}

/** P23: close the "Clocked in / Clocked out" recorded view the clock sheet shows after it saves. */
async function closeClockRecorded(page) {
  const done = page.getByTestId("clock-done");
  await expect(done).toBeVisible();
  await done.click();
  await expect(done).toHaveCount(0);
}

async function confirmItsYou(page, password) {
  const sheet = page.getByTestId("stepup-sheet");
  // P23: the SOP checks come first ("Plan your day first" before a clock-in with no submitted itinerary, "Before you
  // clock out" before a clock-out); specs that are not about them go straight past
  const gate = page.getByTestId("clock-anyway").or(page.getByTestId("eod-clock-out"));
  await expect(sheet.or(gate).first()).toBeVisible();
  if (!(await sheet.isVisible()) && (await gate.first().isVisible())) await gate.first().click();
  await expect(sheet).toBeVisible();
  if (password === null) {
    await sheet.getByTestId("stepup-go-offline").click();
  } else {
    await sheet.getByTestId("stepup-password").fill(password);
    await sheet.getByTestId("stepup-confirm").click();
  }
  await expect(sheet).toHaveCount(0);
}

/**
 * Wait until the page has stopped fetching. The app keeps one live-updates stream (SSE) open for good, so Playwright's
 * "networkidle" never fires on signed-in pages; this waits for load plus a quiet spell with no finished request.
 */
async function settle(page, quietMs = 600) {
  await page.waitForLoadState("load");
  await page.waitForFunction((q) => {
    const last = performance.getEntriesByType("resource").reduce((m, e) => Math.max(m, e.responseEnd), 0);
    return performance.now() - last > q;
  }, quietMs, { timeout: 20_000 });
}

const sidebarTabs = (page) => page.getByRole("navigation", { name: "Modules" }).getByRole("link");

/** A demo user's display name (demo_reset renames people, so specs never hardcode one). */
async function nameOf(request, userId) {
  return (await (await apiAs(request, userId)).get("/auth/me")).body.user.name;
}

/** The employee record linked to a demo user (looked up as HR). */
async function employeeOf(request, userId) {
  const hr = await apiAs(request, "usr_hr");
  return (await hr.get("/hr/employees?company_id=JBE-PH&status=&limit=2000")).body.items.find((e) => e.user_id === userId);
}

/** Text as an exact regular expression. */
const rx = (s) => new RegExp(String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));

const uid = () => Math.random().toString(36).slice(2, 8);

/**
 * Choose an option in a select, native or Glide Select (P21 H1: `NativeSelect` renders a Glide Select menu for short
 * lists on a desktop, the native <select> on phones). `target` is a locator or a label text; `value` is an option value,
 * its label, or `{ label }` / `{ value }` like Playwright's selectOption.
 */
async function pick(page, target, value) {
  const field = typeof target === "string" ? page.getByLabel(target, { exact: true }) : target;
  await field.waitFor();
  const tag = await field.evaluate((el) => el.tagName.toLowerCase());
  if (tag === "select") return field.selectOption(value);
  await field.click();
  const listbox = page.locator("[data-glide-menu]");
  await listbox.waitFor();
  const want = typeof value === "object" ? value : { value };
  const byValue = want.value !== undefined ? listbox.locator(`[role="option"][data-value="${String(want.value).replace(/"/g, '\\"')}"]`) : null;
  const option = byValue && (await byValue.count())
    ? byValue
    : listbox.getByRole("option", { name: String(want.label ?? want.value), exact: true });
  await option.click();
  await listbox.waitFor({ state: "detached" });
  return [String(await field.getAttribute("data-value"))];
}

module.exports = { API, tokenFor, apiAs, loginAs, loginFullDashboard, loginWithForm, sidebarTabs, uid, settle, nameOf, employeeOf, rx, pick, confirmItsYou, passDayGate, closeClockRecorded };
