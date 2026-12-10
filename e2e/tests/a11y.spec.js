const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { apiAs, loginAs, settle } = require("../support/helpers");

const blocking = (r) => r.violations.filter((v) => ["serious", "critical"].includes(v.impact));
const describe = (vs) => vs.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0]?.target}`).join("\n");

test.describe("Accessibility (axe, serious/critical)", () => {
  // contrast is judged on settled text: with motion on, axe can catch a word mid-fade (JB AI and brief text generate in)
  test.beforeEach(async ({ page }) => { await page.emulateMedia({ reducedMotion: "reduce" }); });
  test("login page", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
    const v = blocking(await new AxeBuilder({ page }).analyze());
    expect(v, describe(v)).toEqual([]);
  });

  for (const path of ["/home", "/dashboard", "/approvals", "/admin/users", "/admin/roles", "/admin/rules/authority_matrix",
    "/sales", "/sales/quotations/new", "/inventory", "/purchasing/orders", "/purchasing/lead-times", "/logistics",
    "/comms", "/comms/tasks", "/support", "/support/knowledge", "/admin/ai", "/field", "/field/map", "/field/matching",
    "/field/targets", "/finance", "/finance/sales-invoices", "/finance/purchase-invoices", "/finance/bank-reconciliations", "/finance/journal-entries", "/finance/receipts", "/finance/payments", "/finance/reports", "/finance/settings",
    "/finance/statements", "/finance/budget", "/expenses", "/expenses/new", "/expenses/approvals", "/expenses/advances",
    "/expenses/review", "/expenses/liquidation", "/kpi", "/kpi/people", "/kpi/targets", "/kpi/funnel", "/kpi/commissions",
    "/kpi/performance", "/kpi/incentives", "/hr", "/hr/employees", "/hr/org", "/hr/attendance", "/hr/attendance/flagged", "/hr/leave", "/hr/payroll", "/hr/skills",
    "/hr/recruitment", "/hr/assets", "/hr/parallel", "/service", "/service/map", "/service/work-orders", "/service/pm",
    "/service/metrics", "/service/assistant", "/service/machines", "/intel", "/intel/deals", "/intel/shortfalls",
    "/intel/cross-sell", "/intel/competitors", "/intel/comparison", "/intel/markets", "/intel/targets", "/intel/briefs",
    "/marketing", "/marketing/inbound", "/marketing/leads", "/marketing/credits",
    "/purchasing/scorecards"]) {
    test(`app page ${path}`, async ({ page, request }) => {
      await loginAs(page, request, "usr_admin", path);
      await settle(page);
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, describe(v)).toEqual([]);
    });
  }

  // service engineers get their own default tab and the job pages
  test("service engineer page /service/my and a ticket and work order", async ({ page, request }) => {
    const fse = await apiAs(request, "usr_fse_ph");
    const jobs = (await fse.get("/service/me/jobs")).body;
    const paths = ["/service/my", "/service/assistant"];
    if (jobs.tickets?.[0]) paths.push(`/service/tickets/${jobs.tickets[0].id}`);
    if (jobs.work_orders?.[0]) paths.push(`/service/work-orders/${jobs.work_orders[0].id}`);
    await loginAs(page, request, "usr_fse_ph", paths[0]);
    for (const p of paths) {
      await page.goto(p);
      await settle(page);
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, `${p}\n${describe(v)}`).toEqual([]);
    }
  });

  // My work needs an employee record, which the admin account doesn't have, so these sign in as a staff member
  for (const path of ["/account/work", "/account/work/attendance", "/account/work/leave", "/account/work/overtime", "/account/work/payslips", "/account/work/requests", "/account/work/kpis", "/account/settings"]) {
    test(`self-service page ${path}`, async ({ page, request }) => {
      await loginAs(page, request, "usr_qa", path);
      await expect(page.getByRole("heading", { name: "Account", exact: true })).toBeVisible();
      await settle(page);
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, describe(v)).toEqual([]);
    });
  }
});

// P21 H2: the light theme. The older muted text steps (white/40, /45, /55, sidebar subtitles, page lists) used to fail
// AA contrast on white; index.css fixes them at the token level, and these scans keep them fixed on the main pages.
test.describe("Accessibility in the light theme (axe, serious/critical)", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript(() => window.localStorage.setItem("jb_theme", "light"));
  });
  for (const [user, path] of [["usr_admin", "/home"], ["usr_admin", "/dashboard"], ["usr_admin", "/approvals"], ["usr_admin", "/sales"],
    ["usr_admin", "/sales/quotations"], ["usr_admin", "/inventory"], ["usr_admin", "/purchasing/orders"], ["usr_admin", "/logistics"],
    ["usr_admin", "/comms/tasks"], ["usr_admin", "/service"], ["usr_admin", "/finance"], ["usr_admin", "/finance/sales-invoices"],
    ["usr_admin", "/expenses"], ["usr_admin", "/hr"], ["usr_admin", "/hr/employees"], ["usr_admin", "/kpi"], ["usr_admin", "/intel"],
    ["usr_admin", "/marketing"], ["usr_admin", "/admin/users"], ["usr_admin", "/notifications"], ["usr_admin", "/help"],
    ["usr_rep_ph", "/today"], ["usr_qa", "/account/work"], ["usr_qa", "/account/settings"]]) {
    test(`light ${path} as ${user}`, async ({ page, request }) => {
      await loginAs(page, request, user, path);
      await expect(page.locator("html")).toHaveClass(/\blight\b/);
      await settle(page);
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, describe(v)).toEqual([]);
    });
  }
});

test("@mobile menu opens as a focus-trapped sheet and closes on Escape", async ({ page, request }) => {
  await loginAs(page, request, "usr_admin");
  await expect(page).toHaveURL(/\/home$/);
  await page.getByRole("button", { name: "Open menu" }).click();
  const sheet = page.getByRole("dialog", { name: "Menu" });
  await expect(sheet).toBeVisible();
  await page.keyboard.press("Tab");
  expect(await sheet.evaluate((el) => el.contains(document.activeElement))).toBeTruthy();
  await sheet.getByRole("link", { name: "Sign-off Desk" }).click();
  await expect(page).toHaveURL(/\/approvals/);
  await expect(sheet).toBeHidden();
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Menu" })).toBeHidden();
});
