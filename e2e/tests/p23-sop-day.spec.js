// P23: the SOP day (JBE-ADM-008) through the UI: plan and submit the itinerary, clock in with a live photo and the place
// in words, the recorded view, a task completed only once its requirements and photo are in, a template that says what
// is missing, the end-of-day check and a clock-out selfie, then the person on the managers' Day check.
const { test, expect } = require("@playwright/test");
const { API, apiAs, confirmItsYou, uid } = require("../support/helpers");

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");

async function newRep(request) {
  const admin = await apiAs(request, "usr_admin");
  const fin = await apiAs(request, "usr_fin");
  const email = `p23-${uid()}@jbelite.demo`;
  const u = (await admin.post("/admin/users", { email, name: `Sop ${uid()}`, role_ids: ["sales_rep"], company_ids: ["JBE-PH"], department: "Sales" })).body;
  await fin.post("/hr/employees", { name: u.user.name, email, company_id: "JBE-PH", department: "Sales", position: "Rep", hire_date: "2024-01-15",
    user_id: u.user.id, pay: { basis: "monthly", base_minor: 3000000, allowances: [] } });
  const login = await request.post(`${API}/auth/login`, { data: { email, password: u.temporary_password } });
  const token = (await login.json()).access_token;
  return { token, password: u.temporary_password, name: u.user.name, id: u.user.id, headers: { Authorization: `Bearer ${token}` } };
}

test.describe.serial("P23 the SOP day", () => {
  let rep, ctx, page;

  test.beforeAll(async ({ browser, request }) => {
    rep = await newRep(request);
    ctx = await browser.newContext({ geolocation: { latitude: 14.5547, longitude: 121.0244, accuracy: 18 }, permissions: ["geolocation"] });
    page = await ctx.newPage();
    await page.addInitScript((t) => { localStorage.setItem("jb_token", t); localStorage.setItem("jb_welcome_done", "1"); }, rep.token);
  });
  test.afterAll(async () => { await ctx?.close(); });

  test("P23 SOP-1 plan the day: add a meeting, review and submit", async () => {
    await page.goto("/itinerary");
    await page.getByTestId("itinerary-add").click();
    const form = page.getByRole("dialog", { name: "Add to itinerary" });
    // switch the kind from Customer visit to Meeting
    await form.getByRole("combobox", { name: "What" }).click();
    await page.getByRole("option", { name: "Meeting" }).click();
    await form.getByLabel("Title").fill("Weekly sales huddle");
    await form.getByLabel("Where").fill("JB Elite Makati office");
    await form.getByLabel("From").fill("08:30");
    await form.getByRole("button", { name: "Add" }).click();
    await expect(page.getByTestId("itinerary-row").filter({ hasText: "Weekly sales huddle" })).toBeVisible();
    await page.getByTestId("itinerary-review").click();
    await page.getByTestId("itinerary-submit-confirm").click();
    await expect(page.getByTestId("itinerary-state")).toContainText("Submitted at");
  });

  test("P23 SOP-2 clock in: the place shows before submitting and the recorded view after", async () => {
    await page.goto("/home");
    await page.getByTestId("feed-clock-in").click();
    await confirmItsYou(page, rep.password);
    const dlg = page.getByRole("dialog", { name: "Clock in" });
    await expect(dlg.getByTestId("clock-place")).toBeVisible({ timeout: 20000 });
    await dlg.locator('input[type="file"]').setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
    await dlg.getByLabel("I have read this notice").check();
    await dlg.getByRole("button", { name: "Clock in" }).click();
    const done = page.getByRole("dialog", { name: "Clocked in" });
    await expect(done.getByTestId("clock-recorded")).toBeVisible();
    await done.getByTestId("clock-done").click();
  });

  test("P23 SOP-3 a task completes only once its requirements and photo are in", async ({ request }) => {
    const r = await request.post(`${API}/comms/tasks`, { headers: rep.headers, data: { title: `Install kit ${uid()}`, requirements: ["Check the socket", "Run the test"], needs_photo: true } });
    const task = await r.json();
    await page.goto(`/comms/tasks?task=${task.id}`);
    const sheet = page.getByRole("dialog", { name: task.title });
    await expect(sheet.getByTestId("task-complete")).toBeDisabled();
    await expect(sheet.getByTestId("task-missing")).toContainText("2 requirements");
    // each tick saves first and then shows checked, so click and wait rather than check()
    for (const label of ["Check the socket", "Run the test"]) {
      await sheet.getByLabel(label).click();
      await expect(sheet.getByLabel(label)).toBeChecked();
    }
    await expect(sheet.getByTestId("task-missing")).toContainText("photo");
    await sheet.getByTestId("task-file").setInputFiles({ name: "after.png", mimeType: "image/png", buffer: PNG });
    await expect(sheet.getByTestId("task-missing")).toHaveCount(0);
    await sheet.getByLabel("Remarks").fill("Installed, yields normal");
    await sheet.getByTestId("task-complete").click();
    await expect(page.getByText("Task completed")).toBeVisible();
  });

  test("P23 SOP-4 a template says what it still needs before it can be posted", async () => {
    await page.goto("/templates");
    await page.getByTestId("template-daily_activity").click();
    await expect(page.getByTestId("template-missing")).toContainText("What happened today");
  });

  test("P23 SOP-7 clock out: the end-of-day list first, then a selfie", async () => {
    await page.goto("/home");
    await page.getByTestId("feed-clock-out").click();
    await expect(page.getByTestId("eod-list")).toBeVisible();
    await expect(page.getByTestId("eod-list").locator('[data-ok="false"]').first()).toBeVisible();  // no report filed yet
    await page.getByTestId("eod-clock-out").click();
    await confirmItsYou(page, rep.password);
    const dlg = page.getByRole("dialog", { name: "Clock out" });
    await expect(dlg.getByRole("button", { name: "Clock out" })).toBeDisabled();  // the role clocks out with a photo
    await dlg.locator('input[type="file"]').setInputFiles({ name: "out.png", mimeType: "image/png", buffer: PNG });
    await dlg.getByRole("button", { name: "Clock out" }).click();
    await expect(page.getByRole("dialog", { name: "Clocked out" }).getByTestId("clock-recorded")).toBeVisible();
  });

  test("P23 SOP Day check shows the person with the plan, both clocks and what was open", async ({ browser, request }) => {
    const hr = await apiAs(request, "usr_hr");
    const ctx2 = await browser.newContext();
    const p2 = await ctx2.newPage();
    await p2.addInitScript((t) => { localStorage.setItem("jb_token", t); localStorage.setItem("jb_welcome_done", "1"); }, hr.headers.Authorization.slice(7));
    await p2.goto("/day-check");
    await p2.getByLabel("Find a person").fill(rep.name);
    const row = p2.getByTestId("day-check-row").filter({ hasText: rep.name });
    await expect(row).toContainText("Plan: submitted");
    await expect(row).toContainText("photo");
    await expect(row).toContainText("Clocked out with open items");
    await row.click();
    await expect(p2.getByRole("dialog", { name: rep.name })).toContainText("Submitted the itinerary");
    await ctx2.close();
  });
});
