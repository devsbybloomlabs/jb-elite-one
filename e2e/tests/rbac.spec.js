const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, sidebarTabs } = require("../support/helpers");

const ALL = ["CEO Dashboard", "Sales & CRM", "Field Sales", "Inventory", "Purchasing", "Logistics", "Finance", "Expenses",
  "HR & Payroll", "KPI & Commissions", "Service", "Marketing", "Inbox & Tasks", "Client Support", "AI Assistant", "Approvals", "Super Admin"];

const EXPECTED = {
  usr_admin: ALL,
  usr_rep_ph: ["Sales & CRM", "Field Sales", "Inventory", "Logistics", "Expenses", "Inbox & Tasks", "Client Support", "AI Assistant"],
  usr_qa: ["Expenses"],
  usr_hr: ["Expenses", "HR & Payroll", "KPI & Commissions", "Approvals"],
  usr_fin: ["CEO Dashboard", "Purchasing", "Logistics", "Finance", "Expenses", "HR & Payroll", "KPI & Commissions",
    "Inbox & Tasks", "AI Assistant", "Approvals"],
};

test.describe("PLT-01 / PLT-02 one system, tabs by role", () => {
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

  test("a feature flag hides a module tab", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const flags = (await admin.get("/admin/rules/feature_flags")).body.value;
    await admin.put("/admin/rules/feature_flags", { value: { ...flags, service: false }, reason: "e2e" });
    try {
      await loginAs(page, request, "usr_admin");
      await expect(sidebarTabs(page)).not.toContainText(["Service"]);
      await expect(sidebarTabs(page)).toContainText(["Super Admin"]);
    } finally {
      await admin.put("/admin/rules/feature_flags", { value: flags, reason: "e2e restore" });
    }
  });
});
