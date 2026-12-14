const { test, expect } = require("@playwright/test");
const { API, apiAs, loginAs, uid } = require("../support/helpers");

test.describe("PLT-03 super admin", () => {
  test("PLT-01 every admin tab opens its own page, starting from /admin", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin");
    await expect(page).toHaveURL(/\/admin\/users$/);
    const nav = page.getByRole("navigation", { name: "Admin sections" });
    for (const [path, name] of [["roles", "Roles"], ["rules", "Rules and approvals"], ["audit", "Audit trail"],
      ["jobs", "Jobs"], ["users", "Users"]]) {
      await nav.getByRole("link", { name, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`/admin/${path}$`));
    }
  });

  test("create a user, see the one-time password, deactivate revokes sessions", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/users");
    const email = `e2e-${uid()}@jbelite.demo`;
    await page.getByRole("button", { name: "Add user" }).click();
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Name", { exact: true }).fill("E2E Rep");
    await page.getByLabel("Department", { exact: true }).click();
    await page.getByRole("option", { name: "Logistics" }).click(); // LOG-01: the department is Logistics (Freight Hub is only the module brand), not Delivery
    await page.getByRole("button", { name: "Sales Representative" }).click();
    await page.getByRole("button", { name: "Create user" }).click();
    await expect(page.getByText("It is shown once")).toBeVisible();
    const temp = (await page.locator("code").innerText()).trim();
    await page.getByRole("button", { name: "Done" }).click();

    const login = await request.post(`${API}/auth/login`, { data: { email, password: temp } });
    expect(login.ok()).toBeTruthy();
    const token = (await login.json()).access_token;

    await page.getByPlaceholder("Search name or email").fill(email);
    await page.getByRole("cell", { name: new RegExp(email) }).click();
    await page.getByRole("button", { name: "Deactivate" }).click();
    await page.getByRole("alertdialog").or(page.getByRole("dialog")).getByRole("button", { name: "Deactivate" }).click(); // confirm
    await expect(page.getByRole("button", { name: new RegExp(email) })).toContainText(/inactive/i); // a clickable table row is role=button since UX2-3
    const me = await request.get(`${API}/auth/me`, { headers: { Authorization: `Bearer ${token}` } });
    expect(me.status()).toBe(401);
  });

  test("department list offers only the five departments", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/users");
    await page.getByRole("button", { name: "Add user" }).click();
    await page.getByLabel("Department", { exact: true }).click();
    await expect(page.getByRole("option")).toHaveText(["None (management)", "Sales", "Service", "Purchasing", "Logistics", "Finance", "HR"]);
    await expect(page.getByRole("option", { name: "Delivery" })).toHaveCount(0);
  });

  test("role permission grid saves", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const before = (await admin.get("/admin/roles")).body.items.find((r) => r.id === "hr_officer");
    await loginAs(page, request, "usr_admin", "/admin/roles");
    await page.getByRole("button", { name: "HR Officer" }).click();
    await page.getByRole("checkbox", { name: /Service Bay view/ }).click();
    await page.getByRole("button", { name: "Save role" }).click();
    await expect(page.getByText("Role saved")).toBeVisible();
    const after = (await admin.get("/admin/roles")).body.items.find((r) => r.id === "hr_officer");
    expect(after.permissions.service).toContain("view");
    await admin.patch("/admin/roles/hr_officer", { permissions: before.permissions, reason: "e2e restore" });
  });

  test("PLT-11 branding is JB Elite with Powered by Bloom DevLabs on Connect", async ({ page, request }) => {
    const b = await (await request.get(`${API}/meta/branding`)).json();
    expect(b.primary_color.toUpperCase()).toBe("#1F99DD");
    await loginAs(page, request, "usr_admin", "/sales"); // the Bloom launchers live in Sales since P17A
    await expect(page.getByText("JB ELITE ONE").first()).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Modules" }).getByRole("link", { name: /BloomConnect/ })).toHaveCount(0);  // BloomConnect opens from Spotlight
    await page.getByTestId("bloom-engage-open").click();
    await expect(page.getByRole("dialog", { name: "Bloom Engage" }).getByText("Powered by Bloom DevLabs").first()).toBeVisible();
  });
});
