// P21 H2: the action and status components on real pages. Fuse Button (Approve and Reject on the Sign-off Desk, task
// Done, Send reminder), Hold Button on irreversible deletes (here: removing a portal domain on a phone), Slide Commit on
// payouts (here: releasing a cash advance, by drag and by keyboard), Status Mark (task list, itinerary, approval steps,
// outbox) and Animated List (Alerts page and the bell). Effects levels are saved on the person, so tests restore them.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe.configure({ mode: "serial" });

const FUSE_WAIT = 7000;  // the fuse burns for the deferWithUndo time (6 s)

async function expenseApproval(request, title) {
  const qa = await apiAs(request, "usr_qa");
  const r = await qa.post("/approvals", { doc_type: "expense", title, amount_minor: 2_500_000, reason: "client visit" });
  expect(r.status, JSON.stringify(r.body)).toBe(200);
  return { qa, id: r.body.id };
}

async function effects(request, userId, level) {
  const api = await apiAs(request, userId);
  expect((await api.patch("/auth/me/prefs", { effects: level })).status).toBe(200);
}

test.afterAll(async ({ request }) => {
  for (const id of ["usr_salesmgr", "usr_acct", "usr_qa", "usr_rep_ph"]) await effects(request, id, "auto");
});

test("P21 H2 APR-01 Sign-off Desk: Approve burns a fuse, Undo keeps it pending, the next Approve goes out when the fuse ends", async ({ page, request }) => {
  const title = `H2 fuse ${uid()}`;
  const { qa, id } = await expenseApproval(request, title);
  await loginAs(page, request, "usr_salesmgr", `/approvals/${id}`);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  // approval steps are Status Marks: the waiting step turns, the next one is a dashed ring
  await expect(page.getByRole("img", { name: /Sales Manager: waiting/ })).toHaveAttribute("data-status", "running");
  await expect(page.getByRole("img", { name: /Finance Manager: (pending|to come)/i })).toHaveAttribute("data-status", "pending");

  const approve = page.getByTestId("approve-fuse");
  await approve.click();
  await expect(approve).toHaveAttribute("data-phase", "fused");
  await expect(approve).toHaveAccessibleName(/^Undo/);
  await expect(approve.locator(".jb-fuse")).toHaveCount(1);         // the fuse burns inside the button at Full
  await expect(page.getByTestId("reject-fuse")).toBeDisabled();
  await expect(page.getByText(`Approved: ${title}`)).toBeVisible();
  await approve.click();                                               // Undo
  await expect(approve).toHaveAttribute("data-phase", "idle");
  await expect(approve).toHaveAccessibleName("Approve");
  await page.waitForTimeout(FUSE_WAIT);
  expect((await qa.get(`/approvals/${id}`)).body.steps[0].status).toBe("pending");

  await approve.click();
  await expect.poll(async () => (await qa.get(`/approvals/${id}`)).body.steps[0].status, { timeout: 20_000 }).toBe("approved");
  // the check shows, then the page moves on from the decided item
  await expect(page).not.toHaveURL(new RegExp(`/approvals/${id}$`), { timeout: 10_000 });
});

test("P21 H2 APR-02 at Motion and effects Off the fuse is a plain Undo with the seconds left", async ({ page, request }) => {
  await effects(request, "usr_salesmgr", "off");
  const title = `H2 fuse off ${uid()}`;
  const { qa, id } = await expenseApproval(request, title);
  await loginAs(page, request, "usr_salesmgr", `/approvals/${id}`);
  await expect(page.locator("html")).toHaveAttribute("data-effects", "off");
  const approve = page.getByTestId("approve-fuse");
  await approve.click();
  await expect(approve).toHaveText(/Undo \([1-6]\)/);
  await expect(approve.locator(".jb-fuse")).toHaveCount(0);
  await page.waitForTimeout(1200);
  await expect(approve).toHaveText(/Undo \([1-5]\)/);                 // it counts down
  await approve.click();
  await expect(approve).toHaveAttribute("data-phase", "idle");
  expect((await qa.get(`/approvals/${id}`)).body.steps[0].status).toBe("pending");
  await effects(request, "usr_salesmgr", "auto");
});

test("P21 H2 TSK-01 tasks: a Status Mark per status, and Done burns a fuse before the task is marked done", async ({ page, request }) => {
  const rep = await apiAs(request, "usr_rep_ph");
  const title = `H2 task ${uid()}`;
  const t = (await rep.post("/comms/tasks", { title, status: "in_progress" })).body;
  await loginAs(page, request, "usr_rep_ph", "/comms/tasks");
  await page.getByLabel("Search tasks").fill(title);
  const row = page.getByRole("row", { name: new RegExp(title) });
  await expect(row.getByRole("img", { name: "In progress" })).toHaveAttribute("data-status", "running");
  const done = row.getByRole("button", { name: "Done" });
  await done.click();
  await expect(row.getByRole("button", { name: /^Undo/ })).toBeVisible();
  expect((await rep.get(`/comms/tasks?status=done&q=${encodeURIComponent(title)}`)).body.items).toHaveLength(0);
  await expect(page.getByText("Marked done")).toBeVisible({ timeout: 12_000 });
  const [d] = (await rep.get(`/comms/tasks?status=done&q=${encodeURIComponent(title)}`)).body.items;
  expect(d?.id).toBe(t.id);
});

test("P21 H2 TSK-02 Home itinerary: the tick is a Status Mark that closes into a check; the outbox marks a queued item", async ({ page, context, request }) => {
  const rep = await apiAs(request, "usr_rep_ph");
  const title = `H2 tick ${uid()}`;
  const due = new Date(Date.now() + 30 * 60_000).toISOString();
  expect((await rep.post("/comms/tasks", { title, due_at: due })).status).toBe(200);
  await loginAs(page, request, "usr_rep_ph", "/home");
  const today = page.getByRole("region", { name: "Today", exact: true });
  await expect(today).toBeVisible();
  const more = today.getByRole("button", { name: /^Show all/ });
  if (await more.isVisible()) await more.click();
  const tick = today.getByRole("button", { name: `Mark "${title}" done` });
  await expect(tick.locator("[data-status=pending]")).toHaveCount(1);
  await context.setOffline(true);
  await tick.click();
  const row = today.locator("li", { hasText: title });
  await expect(row.getByRole("img", { name: "Done" })).toHaveAttribute("data-status", "done");
  // the outbox sheet leads each row with a Status Mark: queued is a dashed ring
  await page.getByTestId("outbox-open").click();
  const sheet = page.getByRole("dialog", { name: "Waiting to send" });
  const item = sheet.getByTestId("outbox-list").locator("li", { hasText: `Done: ${title}` });
  await expect(item.getByRole("img", { name: "Waiting to send" })).toHaveAttribute("data-status", "pending");
  await page.keyboard.press("Escape");
  await context.setOffline(false);
  await expect.poll(async () => (await rep.get(`/comms/tasks?status=done&q=${encodeURIComponent(title)}`)).body.items.length, { timeout: 45_000 }).toBe(1);
});

test("P21 H2 HLD-01 on a phone, removing a portal domain is held to confirm; a tap does nothing", async ({ browser, request }) => {
  const staff = await apiAs(request, "usr_salesmgr");
  const code = "CUS-0005";
  const domain = `h2-hold-${uid()}.example`;
  const before = (await staff.get(`/portal/admin/customers/${code}`)).body.domains || [];
  expect((await staff.put(`/portal/admin/customers/${code}/domains`, { domains: [...before, domain] })).status).toBe(200);
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  try {
    await loginAs(page, request, "usr_salesmgr", `/sales/customers/${code}`);
    await page.getByRole("tab", { name: "Portal access" }).click();
    await page.getByRole("button", { name: `Remove ${domain}` }).click();
    const dlg = page.getByRole("dialog", { name: `Remove ${domain}?` });
    const hold = dlg.getByRole("button", { name: /Remove domain/ });
    await expect(hold).toHaveAttribute("title", "Hold to confirm");
    await hold.click();                                                 // a tap is not enough
    await page.waitForTimeout(600);
    expect((await staff.get(`/portal/admin/customers/${code}`)).body.domains).toContain(domain);
    await hold.focus();                                                 // hold Enter (or a finger) for the fill
    await page.keyboard.down("Enter");
    await page.waitForTimeout(1200);
    await page.keyboard.up("Enter");
    await expect.poll(async () => (await staff.get(`/portal/admin/customers/${code}`)).body.domains, { timeout: 10_000 }).not.toContain(domain);
  } finally {
    await ctx.close();
  }
});

async function approvedAdvance(request, purpose) {
  const me = await apiAs(request, "usr_fse_ph");
  const made = await me.post("/expenses/advances", { purpose, amount_minor: 150_000 });
  expect(made.status, JSON.stringify(made.body)).toBe(200);
  const svc = await apiAs(request, "usr_svcmgr");
  const apr = (await svc.get("/approvals/inbox")).body.items.find((a) => a.doc_id === made.body.id);
  expect(apr, "approval for the advance").toBeTruthy();
  expect((await svc.post(`/approvals/${apr.id}/decide`, { approve: true })).status).toBe(200);
  return made.body.id;
}

test("P21 H2 SLD-01 releasing a cash advance is slid: a click only nudges, a mouse drag pays, Enter pays", async ({ page, request }) => {
  const acct = await apiAs(request, "usr_acct");
  const first = await approvedAdvance(request, `H2 slide drag ${uid()}`);
  const second = await approvedAdvance(request, `H2 slide key ${uid()}`);

  await loginAs(page, request, "usr_acct", `/expenses/advances/${first}`);
  await page.getByRole("button", { name: "Release cash" }).click();
  const dlg = page.getByRole("dialog", { name: "Release cash advance" });
  const slide = dlg.getByTestId("slide-commit");
  await expect(slide).toHaveAttribute("data-slide", "required");
  await expect(slide).toHaveAccessibleDescription(/Slide to release/);
  await slide.click();                                                // a click is not a payout
  await page.waitForTimeout(500);
  expect((await acct.get(`/expenses/advances/${first}`)).body.status).toBe("approved");
  // drag the knob to the end with the mouse
  const knob = slide.locator("span.cursor-grab");
  const k = await knob.boundingBox();
  const b = await slide.boundingBox();
  await page.mouse.move(k.x + k.width / 2, k.y + k.height / 2);
  await page.mouse.down();
  for (let i = 1; i <= 10; i++) await page.mouse.move(k.x + k.width / 2 + ((b.width - k.width) * i) / 10, k.y + k.height / 2);
  await page.mouse.up();
  await expect(page.getByText("Released and posted")).toBeVisible();
  await expect.poll(async () => (await acct.get(`/expenses/advances/${first}`)).body.status).not.toBe("approved");

  await page.goto(`/expenses/advances/${second}`);
  await page.getByRole("button", { name: "Release cash" }).click();
  await page.getByRole("dialog", { name: "Release cash advance" }).getByTestId("slide-commit").press("Enter");
  await expect.poll(async () => (await acct.get(`/expenses/advances/${second}`)).body.status, { timeout: 10_000 }).not.toBe("approved");
});

test("P21 H2 LST-01 Alerts: rows pop in as an Animated List, a live alert pops in at the top, and the bell's list does too", async ({ page, request }) => {
  const admin = await apiAs(request, "usr_admin");
  const first = `H2 alert ${uid()}`;
  expect((await admin.post("/notifications/broadcast", { title: first, tier: "standard", user_ids: ["usr_qa"] })).status).toBe(200);
  await loginAs(page, request, "usr_qa", "/notifications");
  const list = page.getByRole("list", { name: "Notifications" });
  await expect(list.getByRole("listitem").first()).toBeVisible();
  await expect(list.getByRole("button", { name: new RegExp(first) })).toBeVisible();
  expect(await list.locator(":scope > .jb-list-pop").count()).toBeGreaterThan(0);  // the first rows popped in
  await page.waitForTimeout(1500);
  const live = `H2 live ${uid()}`;
  expect((await admin.post("/notifications/broadcast", { title: live, tier: "standard", user_ids: ["usr_qa"] })).status).toBe(200);
  const fresh = list.getByRole("listitem").filter({ hasText: live });
  await expect(fresh).toBeVisible({ timeout: 15_000 });
  await expect(fresh).toHaveClass(/jb-list-pop/);

  await page.getByRole("button", { name: /^Notifications/ }).click();
  const bell = page.getByRole("list", { name: "Latest notifications" });
  await expect(bell.getByRole("button", { name: new RegExp(live) })).toBeVisible();
  await page.keyboard.press("Escape");
});
