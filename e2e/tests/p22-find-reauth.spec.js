// P22: Find in feed on Home Base (a sentence such as "anything about /Customer from %last 7 days" fills the filters)
// and "Confirm it's you" before every clock in and out (passkey or password, rule clock_reauth).
const { test, expect } = require("@playwright/test");
const { API, apiAs, confirmItsYou, loginAs, passDayGate, uid } = require("../support/helpers");

/** A fresh user with an employee record; returns the token and password. */
async function newPerson(request, roles = ["staff"]) {
  const admin = await apiAs(request, "usr_admin");
  const fin = await apiAs(request, "usr_fin");
  const email = `p22-${uid()}@jbelite.demo`;
  const u = (await admin.post("/admin/users", { email, name: `Confirm ${uid()}`, role_ids: roles, company_ids: ["JBE-PH"], department: "Sales" })).body;
  await fin.post("/hr/employees", { name: u.user.name, email, company_id: "JBE-PH", department: "Sales", position: "Tester", hire_date: "2024-01-15",
    user_id: u.user.id, pay: { basis: "monthly", base_minor: 3000000, allowances: [] } });
  const login = await request.post(`${API}/auth/login`, { data: { email, password: u.temporary_password } });
  return { token: (await login.json()).access_token, password: u.temporary_password, name: u.user.name };
}

async function pageFor(browser, token) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.addInitScript((t) => localStorage.setItem("jb_token", t), token);
  return { ctx, page };
}

test.describe("P22 Find in feed", () => {
  test("P22 HOME-FIND a sentence fills customer and dates, and the feed shows only matching posts", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const cust = (await rep.get("/customers?company_id=JBE-PH&limit=1")).body.items[0];
    const word = `Find${uid()}`;
    const made = await request.post(`${API}/activity/stories`, { headers: rep.headers, multipart: { body: `Site walk ${word}`, customer_code: cust.code } });
    expect(made.status()).toBe(200);
    const other = await request.post(`${API}/activity/stories`, { headers: rep.headers, multipart: { body: `Unrelated ${word}` } });
    expect(other.status()).toBe(200);

    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByTestId("feed-find-toggle").click();
    const finder = page.getByTestId("feed-finder");
    await finder.getByTestId("feed-find-input").fill(`find me anything about /${cust.code} from %last 7 days`);
    await finder.getByTestId("feed-find-go").click();
    await expect(finder.getByTestId("feed-find-summary")).toContainText(cust.name);
    await expect(finder.getByTestId("find-customer")).toContainText(cust.name);
    await expect(finder.getByTestId("find-from")).not.toHaveValue("");
    await expect(finder.getByTestId("find-to")).not.toHaveValue("");
    // narrow to this test's posts with the words box: the customer one stays, the other is filtered out
    await finder.getByTestId("find-words").fill(word);
    await expect(page.locator("[data-post]").filter({ hasText: `Site walk ${word}` })).toHaveCount(1);
    await expect(page.locator("[data-post]").filter({ hasText: `Unrelated ${word}` })).toHaveCount(0);
    await expect(page.getByTestId("feed-find-toggle")).toHaveAttribute("aria-expanded", "true");

    await finder.getByTestId("feed-find-clear").click();
    await expect(finder.getByTestId("find-customer")).toContainText("Any");
    await expect(page.locator("[data-post]").filter({ hasText: `Unrelated ${word}` })).toHaveCount(1);
  });

  test("P22 HOME-FIND an unknown /name is reported, not searched", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByTestId("feed-find-toggle").click();
    const finder = page.getByTestId("feed-finder");
    await finder.getByTestId("feed-find-input").fill(`/Nosuch${uid()} yesterday`);
    await finder.getByTestId("feed-find-go").click();
    await expect(finder.getByTestId("feed-find-summary")).toContainText(/Nosuch/);
    await expect(finder.getByTestId("find-customer")).toContainText("Any");
    await expect(finder.getByTestId("find-words")).toHaveValue("");
    await expect(finder.getByTestId("find-from")).not.toHaveValue("");
  });
});

test.describe("P22 Confirm it's you to clock in and out", () => {
  test("P22 HR-02 a wrong password is refused without signing out; the right one clocks in and out", async ({ browser, request }) => {
    const me = await newPerson(request);
    const { ctx, page } = await pageFor(browser, me.token);
    await page.goto("/help");
    await page.locator(`[data-testid="topbar-clock"]:visible`).click();
    await passDayGate(page);  // P23: no itinerary yet, so "Plan your day first" comes first
    const sheet = page.getByTestId("stepup-sheet");
    await expect(page.getByRole("dialog", { name: "Confirm it's you to clock in" })).toBeVisible();
    await sheet.getByTestId("stepup-password").fill("not-my-password");
    await sheet.getByTestId("stepup-confirm").click();
    await expect(sheet.getByTestId("stepup-error")).toContainText("password is not right");
    await expect(page).toHaveURL(/\/help/);  // still signed in
    await confirmItsYou(page, me.password);
    const clockSheet = page.getByRole("dialog", { name: "Clock in" });
    await expect(clockSheet).toBeVisible();  // a fresh browser: the location question comes after the check
    await clockSheet.getByRole("button", { name: "Clock in without location" }).click();
    await clockSheet.getByLabel("I have read this notice").check();  // first clock-in: the privacy notice
    await clockSheet.getByRole("button", { name: "Clock in", exact: true }).click();
    await expect(page.locator(`[data-testid="topbar-clock-timer"]:visible`)).toBeVisible();

    // cancelling the check leaves the clock as it was
    await page.locator(`[data-testid="topbar-clock"]:visible`).click();
    await expect(page.getByRole("dialog", { name: "Confirm it's you to clock out" })).toBeVisible();
    await expect(sheet.getByTestId("stepup-password")).toBeFocused();  // no passkey: the password field takes focus
    await page.keyboard.press("Escape");
    await expect(sheet).toHaveCount(0);
    await expect(page.locator(`[data-testid="topbar-clock-timer"]:visible`)).toBeVisible();

    await page.locator(`[data-testid="topbar-clock"]:visible`).click();
    await confirmItsYou(page, me.password);
    await expect(page.locator(`[data-testid="topbar-clock"]:visible`)).toContainText("Done today");
    const att = await request.get(`${API}/hr/me/attendance`, { headers: { Authorization: `Bearer ${me.token}` } });
    const today = (await att.json()).today;
    expect(today.clock_in_verified).toBe("password");
    expect(today.clock_out_verified).toBe("password");
    await ctx.close();
  });

  test("P22 HR-02 add a passkey in Settings, then clock in with it", async ({ browser, request }) => {
    const me = await newPerson(request);
    const { ctx, page } = await pageFor(browser, me.token);
    const cdp = await ctx.newCDPSession(page);
    await cdp.send("WebAuthn.enable");
    await cdp.send("WebAuthn.addVirtualAuthenticator", { options: {
      protocol: "ctap2", transport: "internal", hasResidentKey: true, hasUserVerification: true, isUserVerified: true,
      automaticPresenceSimulation: true } });

    await page.goto("/account/settings");
    await page.getByRole("button", { name: /^Passkeys/ }).click();
    const box = page.getByTestId("passkeys");
    await expect(box).toContainText("No passkeys yet");
    await box.getByTestId("passkey-add").click();
    await confirmItsYou(page, me.password);  // adding one needs the password first
    await box.getByTestId("passkey-create").click();
    await expect(box.getByTestId("passkey-row")).toHaveCount(1);
    await expect(box.getByTestId("passkey-row")).toContainText("not used yet");

    await page.goto("/help");
    await page.locator(`[data-testid="topbar-clock"]:visible`).click();
    await passDayGate(page);
    const sheet = page.getByTestId("stepup-sheet");
    await expect(sheet.getByTestId("stepup-passkey")).toBeEnabled();
    await sheet.getByTestId("stepup-passkey").click();
    await expect(sheet).toHaveCount(0);
    const clockSheet = page.getByRole("dialog", { name: "Clock in" });
    await expect(clockSheet).toBeVisible();  // a fresh browser: the location question comes after the check
    await clockSheet.getByRole("button", { name: "Clock in without location" }).click();
    await clockSheet.getByLabel("I have read this notice").check();  // first clock-in: the privacy notice
    await clockSheet.getByRole("button", { name: "Clock in", exact: true }).click();
    await expect(page.locator(`[data-testid="topbar-clock-timer"]:visible`)).toBeVisible();
    const att = await request.get(`${API}/hr/me/attendance`, { headers: { Authorization: `Bearer ${me.token}` } });
    expect((await att.json()).today.clock_in_verified).toBe("passkey");
    await ctx.close();
  });
});
