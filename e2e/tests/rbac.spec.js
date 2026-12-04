const { test, expect, request: pwRequest } = require("@playwright/test");
const { apiAs, loginAs, sidebarTabs } = require("../support/helpers");

const ALL = ["CEO Dashboard", "Sales & CRM", "Field Sales", "Inventory", "Purchasing", "Logistics", "Finance", "Expenses",
  "HR & Payroll", "KPI & Commissions", "Service", "Intelligence", "Marketing", "Inbox & Tasks", "Client Support", "AI Assistant", "Approvals", "Super Admin"];

const EXPECTED = {
  usr_admin: ALL,
  // PLT-02: the CEO reads every business module but not Super Admin
  usr_ceo: ALL.filter((t) => t !== "Super Admin"),
  usr_rep_ph: ["Sales & CRM", "Field Sales", "Inventory", "Logistics", "Expenses", "Intelligence", "Marketing", "Inbox & Tasks", "Client Support", "AI Assistant"],
  usr_qa: ["Expenses"],
  usr_hr: ["Expenses", "HR & Payroll", "KPI & Commissions", "Approvals"],
  usr_fin: ["CEO Dashboard", "Purchasing", "Logistics", "Finance", "Expenses", "HR & Payroll", "KPI & Commissions",
    "Inbox & Tasks", "AI Assistant", "Approvals"],
  usr_svcmgr: ["Inventory", "Expenses", "KPI & Commissions", "Service", "Intelligence", "Inbox & Tasks", "Client Support", "AI Assistant", "Approvals"],
  usr_fse_ph: ["Inventory", "Expenses", "Service", "Inbox & Tasks", "Client Support", "AI Assistant"],
};

test.describe("PLT-01 / PLT-02 one system, tabs by role", () => {
  // The feature-flag test hides Service; if it times out mid-test its own `finally` can lose its request
  // context, so a fresh context makes sure no module flag is left switched off for later tests.
  test.afterAll(async () => {
    const ctx = await pwRequest.newContext();
    try {
      const admin = await apiAs(ctx, "usr_admin");
      const flags = (await admin.get("/admin/rules/feature_flags")).body.value || {};
      if (flags.service === false) {
        const { service, ...rest } = flags;
        await admin.put("/admin/rules/feature_flags", { value: rest, reason: "e2e cleanup" });
      }
    } finally {
      await ctx.dispose();
    }
  });

  for (const [user, tabs] of Object.entries(EXPECTED)) {
    test(`${user} sees exactly its tabs`, async ({ page, request }) => {
      await loginAs(page, request, user);
      await expect(sidebarTabs(page)).toHaveText(tabs);
    });
  }

  test("a role without access is sent away from admin", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/admin/users");
    await expect(page).not.toHaveURL(/\/admin/);
    const rep = await apiAs(request, "usr_rep_ph");
    expect((await rep.get("/admin/users")).status).toBe(403);
  });

  test("PLT-02 the CEO is kept out of Super Admin in the app and the API", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/admin/users");
    await expect(page).not.toHaveURL(/\/admin/);
    const ceo = await apiAs(request, "usr_ceo");
    for (const path of ["/admin/users", "/admin/roles", "/admin/rules", "/admin/jobs", "/admin/audit"]) {
      expect((await ceo.get(path)).status, path).toBe(403);
    }
  });

  test("SVC service manager sees every service tab; an engineer lands on My jobs without manager pages", async ({ page, request }) => {
    await loginAs(page, request, "usr_svcmgr", "/service");
    const mgrTabs = page.getByRole("navigation", { name: "Section" }).getByRole("link");
    await expect(mgrTabs).toHaveText(["Tickets", "Dispatch and map", "Work orders", "PM and contracts", "Metrics", "Machines", "Assistant"]);
    await loginAs(page, request, "usr_fse_ph", "/service");
    await expect(page).toHaveURL(/\/service\/my$/);
    await expect(page.getByRole("navigation", { name: "Section" }).getByRole("link")).toHaveText(["My jobs", "Tickets", "Work orders", "Assistant"]);
    await page.goto("/service/metrics");
    await expect(page).toHaveURL(/\/service\/my$/);
    const fse = await apiAs(request, "usr_fse_ph");
    expect((await fse.post("/service/contracts", { customer_code: "CUS-0002", start: "2026-01-01", end: "2026-12-31", value_minor: 1 })).status).toBe(403);
    // engineers only see tickets assigned to them
    const mine = (await fse.get("/service/tickets?limit=200")).body.items;
    expect(mine.every((t) => t.assigned_to?.id === "usr_fse_ph")).toBeTruthy();
  });

  test("PLT-03 a feature flag hides a module tab and closes it by URL and API", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const flags = (await admin.get("/admin/rules/feature_flags")).body.value;
    await admin.put("/admin/rules/feature_flags", { value: { ...flags, service: false }, reason: "e2e" });
    try {
      await loginAs(page, request, "usr_admin");
      await expect(sidebarTabs(page)).not.toContainText(["Service"]);
      await expect(sidebarTabs(page)).toContainText(["Super Admin"]);
      await page.goto("/service/tickets");
      await expect(page).not.toHaveURL(/\/service/);
      expect((await admin.get("/service/tickets")).status).toBe(403);
      expect((await admin.get("/admin/users")).status).toBe(200);
    } finally {
      await admin.put("/admin/rules/feature_flags", { value: flags, reason: "e2e restore" });
    }
  });
});
