const { test, expect, request: pwRequest } = require("@playwright/test");
const { apiAs, loginAs, sidebarTabs } = require("../support/helpers");

const ALL = ["Command Deck", "Deal Room", "Fieldwork", "Stockroom", "Sourcing", "Freight Hub", "Treasury", "Expenses",
  "People Hub", "Scoreboard", "Service Bay", "Radar", "Spotlight", "The Desk", "Care Line", "JB AI", "Sign-off Desk", "Control Room"];

const EXPECTED = {
  usr_admin: ALL,
  // PLT-02: the CEO reads every business module but not Control Room
  usr_ceo: ALL.filter((t) => t !== "Control Room"),
  usr_rep_ph: ["Deal Room", "Fieldwork", "Stockroom", "Freight Hub", "Expenses", "Radar", "Spotlight", "The Desk", "Care Line", "JB AI"],
  // staff and hr_officer may use the assistant (ai: view, seed/roles.py AI_GRANTS); the review queue shows them only their own items
  usr_qa: ["Expenses", "JB AI"],
  usr_hr: ["Expenses", "People Hub", "Scoreboard", "Sign-off Desk", "JB AI"],
  usr_fin: ["Command Deck", "Sourcing", "Freight Hub", "Treasury", "Expenses", "People Hub", "Scoreboard",
    "The Desk", "JB AI", "Sign-off Desk"],
  usr_svcmgr: ["Stockroom", "Expenses", "Scoreboard", "Service Bay", "Radar", "The Desk", "Care Line", "JB AI", "Sign-off Desk"],
  usr_fse_ph: ["Stockroom", "Expenses", "Service Bay", "The Desk", "Care Line", "JB AI"],
};

// The sidebar groups its links and adds badge counts ("Sign-off Desk97"), so compare the set of names.
const tabNames = async (page) => {
  await expect(sidebarTabs(page).first()).toBeVisible();
  const texts = await sidebarTabs(page).allInnerTexts();
  return texts.map((t) => t.replace(/\s*\d+\+?$/, "").trim()).sort();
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
      // the tab list is the Normal menu; a saved Compact menu (P21 H1) groups the modules instead
      await (await apiAs(request, user)).patch("/auth/me/prefs", { nav: "normal" });
      await loginAs(page, request, user);
      await expect.poll(() => tabNames(page)).toEqual([...tabs].sort());
    });
  }

  test("a role without access is told so on the admin address", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/admin/users");
    await expect(page.getByText(/You don't have access to/)).toBeVisible();
    const rep = await apiAs(request, "usr_rep_ph");
    expect((await rep.get("/admin/users")).status).toBe(403);
  });

  test("PLT-02 the CEO is kept out of Control Room in the app and the API", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/admin/users");
    await expect(page.getByText(/You don't have access to/)).toBeVisible();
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
      await expect.poll(() => tabNames(page)).not.toContain("Service Bay");
      expect(await tabNames(page)).toContain("Control Room");
      await page.goto("/service/tickets");
      await expect(page.getByText(/You don't have access to|Page not found/)).toBeVisible();
      expect((await admin.get("/service/tickets")).status).toBe(403);
      expect((await admin.get("/admin/users")).status).toBe(200);
    } finally {
      await admin.put("/admin/rules/feature_flags", { value: flags, reason: "e2e restore" });
    }
  });
});
