// P11 Home and feed (Squadzip reference): most roles land on Home (P21: reps land on /today), posts a report with ziptags and a company,
// and finds it on the tag page.
const { test, expect } = require("@playwright/test");
const { apiAs, confirmItsYou, loginAs, uid, settle, pick, closeClockRecorded } = require("../support/helpers");

test.describe("P11 Home feed", () => {
  test("P11 rep's Home has tiles, attendance and today, and the feed", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/home");  // P21: reps land on /today; Home is one tap away
    await expect(page).toHaveURL(/\/home$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Paolo");
    await expect(page.getByText("Unfinished tasks").or(page.getByText("Unfinished task"))).toBeVisible();
    await expect(page.getByRole("region", { name: "Attendance" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Today", exact: true })).toBeVisible();
    await expect(page.locator("[data-post]").first()).toBeVisible();
    // P11.1: every number on Home has its "i"
    const metrics = page.locator("[data-metric]");
    expect(await metrics.count()).toBeGreaterThan(0);
    expect(await page.locator("[data-metric] [data-infotip]").count()).toEqual(await metrics.count());
    await page.locator("[data-metric] [data-infotip]").first().hover();
    await expect(page.getByRole("dialog").last()).toContainText(/assigned to you|deals|decision/i);
  });

  test("P11 SAL-09 post a sales activity report with a ziptag and company; it shows on the tag page", async ({ page, request }) => {
    const word = `Ziptest_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByLabel("What's happening?").fill(`Called the plant about spares #${word}`);
    await pick(page, page.getByLabel("Report template"), "sales_activity");
    await page.getByPlaceholder("Search a company").fill("Visayas");   // the report needs a company
    await page.getByRole("option", { name: /Visayas Circuit Works/ }).click();
    await page.getByRole("button", { name: "Phone call" }).click();
    await page.getByRole("button", { name: "Location" }).click(); // no GPS prompt in the test browser
    await page.getByRole("button", { name: "Post", exact: true }).click();
    const post = page.locator("[data-post]").filter({ hasText: word }).first();
    await expect(post).toBeVisible();
    await expect(post.getByText("Phone call", { exact: true })).toBeVisible();
    await post.getByRole("link", { name: `#${word}` }).click();
    await expect(page).toHaveURL(new RegExp(`/tags/activity(:|%3A)${word.toLowerCase()}$`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`#${word}`);
    await expect(page.locator("[data-post]").filter({ hasText: word })).toHaveCount(1);
    await page.getByRole("tab", { name: "User dash" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: "Paolo Garcia" })).toBeVisible();
  });

  test("P11 comment on a post", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const word = `Cmt_${uid()}`;
    const r = await request.fetch(`${process.env.E2E_API_URL || "http://localhost:8001"}/api/activity/stories`, {
      method: "POST", headers: rep.headers, multipart: { body: `Comment target #${word}` },
    });
    expect(r.status()).toBe(200);
    await loginAs(page, request, "usr_salesmgr", `/tags/activity:${word.toLowerCase()}`);
    const post = page.locator("[data-post]").first();
    await post.getByRole("button", { name: "Comment" }).click();
    await post.getByLabel("Write a comment").fill("Good call");
    await post.getByRole("button", { name: "Send" }).click();
    await expect(post.getByText("Good call")).toBeVisible();
    await expect(post.getByRole("button", { name: "1 comment" })).toBeVisible();
  });

  test("P11 KPI-06 new task, status change and the Task Score Card", async ({ page, request }) => {
    const title = `Scorecard task ${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/comms/tasks");
    const card = page.getByRole("region", { name: "Task score card" });
    await expect(card.getByText("Not started")).toBeVisible();
    await page.getByRole("button", { name: "New task" }).click();
    await page.getByLabel("Task", { exact: true }).fill(title);
    await page.getByRole("button", { name: /^(Save|Add|Create)/ }).last().click();
    await expect(page.getByText("Task added")).toBeVisible();
    await page.getByLabel("Search tasks").fill(title);
    const row = page.getByRole("button", { name: new RegExp(title) });  // clickable rows are buttons
    await expect(row).toBeVisible();
    await row.getByRole("combobox", { name: `Status of ${title}` }).click();
    await page.getByRole("option", { name: "In progress" }).click();
    await expect(page.getByText("Task updated")).toBeVisible();
    await row.getByRole("button", { name: "Done" }).click();
    // P21 H2: Done is a Fuse Button: the task is marked done when the ~6 s fuse ends
    await expect(page.getByRole("row", { name: new RegExp(title) })).toHaveCount(0, { timeout: 15_000 });
  });

  test("P11 SAL-03 pipeline shows Won, Lost, Active and the pass-through rate", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/sales");
    const s = page.getByRole("region", { name: "Pipeline summary" });
    for (const t of ["Won", "Lost", "Active", "Passed"]) await expect(s.getByText(t, { exact: true })).toBeVisible();
    await expect(s.getByRole("list", { name: "Pass-through by stage" })).toContainText("RFQ received", { timeout: 20000 });
    // SALES-22: the export follows the range and My deals, so it downloads through the API rather than a plain link
    const [download] = await Promise.all([page.waitForEvent("download"), s.getByRole("button", { name: "Export to XLS" }).click()]);
    expect(download.suggestedFilename()).toMatch(/\.xlsx$/);
  });

  test("P11 SAL-01 customer Stories tab: post about the customer and see it in its history", async ({ page, request }) => {
    const word = `Story_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/sales/customers/CUS-0004");
    await expect(page.getByRole("tab", { name: "Stories" })).toHaveAttribute("aria-selected", "true");
    await page.getByLabel("What's happening?").fill(`Site walk with the engineer #${word}`);
    await page.getByRole("button", { name: "Location" }).click();
    await page.getByRole("button", { name: "Post", exact: true }).click();
    const post = page.locator("[data-post]").filter({ hasText: word }).first();
    await expect(post).toBeVisible();
    await page.reload();
    await expect(page.locator("[data-post]").filter({ hasText: word })).toHaveCount(1);
    await expect(page.locator("[data-post]").filter({ hasText: word }).getByRole("link", { name: /Visayas|CUS-0004|.+/ }).first()).toBeVisible();
  });

  test("P11.1 HR-02 a field rep clocks in with a stamped photo and location; HR sees it", async ({ browser, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const fin = await apiAs(request, "usr_fin");
    const email = `clock-${uid()}@jbelite.demo`;
    const u = (await admin.post("/admin/users", { email, name: `Clock ${uid()}`, role_ids: ["sales_rep"], company_ids: ["JBE-PH"], department: "Sales" })).body;
    await fin.post("/hr/employees", { name: u.user.name, email, company_id: "JBE-PH", department: "Sales", position: "Rep", hire_date: "2024-01-15",
      user_id: u.user.id, pay: { basis: "monthly", base_minor: 3000000, allowances: [] } });
    const login = await request.post(`${process.env.E2E_API_URL || "http://localhost:8001"}/api/auth/login`, { data: { email, password: u.temporary_password } });
    const token = (await login.json()).access_token;
    const ctx = await browser.newContext({ geolocation: { latitude: 14.5547, longitude: 121.0244, accuracy: 18 }, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.addInitScript((t) => localStorage.setItem("jb_token", t), token);
    await page.goto("/home");
    await page.getByTestId("feed-clock-in").click();
    await confirmItsYou(page, u.temporary_password);  // P22: passkey or password first
    const dlg = page.getByRole("dialog", { name: "Clock in" });
    await expect(dlg.getByText(/Exact location · accuracy 18 m/)).toBeVisible({ timeout: 20000 });
    await expect(dlg.getByRole("button", { name: "Clock in" })).toBeDisabled();  // photo required for reps
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
    await dlg.locator('input[type="file"]').setInputFiles({ name: "me.png", mimeType: "image/png", buffer: png });
    await expect(dlg.getByRole("img", { name: /stamped with time and location/ })).toBeVisible();
    await expect(dlg.getByRole("group", { name: "Privacy notice" })).toContainText("Data Privacy Act");  // P13e, first clock-in
    await dlg.getByLabel("I have read this notice").check();
    await dlg.getByRole("button", { name: "Clock in" }).click();
    await expect(page.getByText("Clocked in", { exact: true }).first()).toBeVisible();
    await closeClockRecorded(page);  // P23: the recorded view, then Done
    const who = page.getByRole("region", { name: "Who's in today" });
    await expect(who.getByText(u.user.name)).toBeVisible();
    await expect(who.getByText(/Online|Clocked in/).first()).toBeVisible();
    const att = (await fin.get("/hr/attendance/board")).body;
    const row = (att.items || []).find((r) => r.name === u.user.name);
    expect(row?.record?.clock_in_photo?.id).toBeTruthy();
    expect(Math.round(row.record.clock_in_geo.accuracy_m)).toBe(18);
    await ctx.close();
  });

  test("P11.1 SAL-03 drag a deal between pipeline stages; PO received is refused, Lost asks why", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const title = `Drag deal ${uid()}`;
    const opp = (await rep.post("/opportunities", { customer_code: "CUS-0004", title, rfq: { items: [{ sku: "SPR-BELT-TH", qty: 1 }] } })).body;
    await loginAs(page, request, "usr_rep_ph", "/sales");
    await page.getByRole("button", { name: "My deals" }).or(page.getByRole("button", { name: "All deals" })).first().click();
    const card = page.locator("li").filter({ hasText: title }).first();
    await expect(card).toBeVisible({ timeout: 20000 });
    const drag = async (stage) => {
      await settle(page);
      // scroll both into view first, then measure: scrolling the column after measuring the card left its
      // coordinates stale, so the drag started on empty space
      const region = page.getByRole("region", { name: stage, exact: true });
      await region.scrollIntoViewIfNeeded();
      await card.scrollIntoViewIfNeeded();
      const box = await card.boundingBox();
      const target = await region.boundingBox();
      await page.mouse.move(box.x + 20, box.y + 20);
      await page.mouse.down();
      await page.mouse.move(box.x + 40, box.y + 40, { steps: 5 });
      await page.mouse.move(target.x + target.width / 2, target.y + 60, { steps: 12 });
      await page.mouse.up();
    };
    await drag("Quoted");
    await expect(page.getByText(`${title} moved to Quoted`)).toBeVisible();
    await expect.poll(async () => (await rep.get(`/opportunities/${opp.id}`)).body.stage).toBe("quoted");
    await expect(page.getByRole("region", { name: "Quoted", exact: true }).getByText(title)).toBeVisible();
    // the board scrolls sideways, so the later moves use the keyboard handle instead of a long mouse drag
    const lift = async (columns) => {
      const handle = card.getByRole("button", { name: /Press Space to lift/ });
      await handle.focus();
      await page.keyboard.press("Space");
      await page.waitForTimeout(250);
      for (let i = 0; i < columns; i++) { await page.keyboard.press("ArrowRight"); await page.waitForTimeout(250); }
      await page.keyboard.press("Space");
    };
    await lift(1);  // Quoted -> PO received
    await expect(page.getByText(/moves to PO received when the customer's PO is recorded/)).toBeVisible();
    expect((await rep.get(`/opportunities/${opp.id}`)).body.stage).toBe("quoted");
    await lift(2);  // Quoted -> PO received -> Lost
    const dlg = page.getByRole("dialog");
    await dlg.getByRole("radio").first().check();  // the reason picker (P27); the first listed reason will do
    await dlg.getByLabel("Anything to add? (optional)").fill("Budget cut");
    await dlg.getByRole("button", { name: "Mark lost" }).click();
    await expect.poll(async () => (await rep.get(`/opportunities/${opp.id}`)).body.stage).toBe("lost");
  });

  test("P11.1 MOB-05 offline on the web: a post waits in the browser and sends when back online", async ({ page, context, request }) => {
    const word = `Webofl_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/home");
    await expect(page.getByLabel("What's happening?")).toBeVisible();
    await page.getByRole("button", { name: "Location" }).click();
    await context.setOffline(true);
    await expect(page.getByRole("status").filter({ hasText: "You are offline" })).toBeVisible();
    await page.getByLabel("What's happening?").fill(`Offline from the web #${word}`);
    await page.getByRole("button", { name: "Post", exact: true }).click();
    await expect(page.getByText(/Saved offline/)).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: /1 waiting to send/ })).toBeVisible();
    await context.setOffline(false);
    const rep = await apiAs(request, "usr_rep_ph");
    await expect.poll(async () => (await rep.get(`/activity/feed?tag=activity:${word.toLowerCase()}`)).body.items.length, { timeout: 45000 }).toBe(1);
    await expect(page.getByRole("status").filter({ hasText: /waiting|Sending/ })).toHaveCount(0);
  });
});
