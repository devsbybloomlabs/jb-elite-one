const { test, expect } = require("@playwright/test");
const { authenticator } = require("otplib");
const { apiAs, loginWithForm, uid } = require("../support/helpers");

test.describe("PLT-08 sign-in and security", () => {
  test("wrong password shows an error and stays on login", async ({ page }) => {
    await loginWithForm(page, "qa@jbelite.demo", "definitely-wrong");
    await expect(page.getByRole("alert")).toContainText("Wrong email or password");
    await expect(page).toHaveURL(/\/login/);
  });

  test("demo sign-in buttons sign in and sign out", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: /^CEO/ }).click();
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByText("J. Briones Jr.")).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test("protected pages redirect to login when signed out", async ({ page }) => {
    await page.goto("/admin/users");
    await expect(page).toHaveURL(/\/login\?next=%2Fadmin%2Fusers/);
  });

  test("MFA enrol, sign in with a code, change password", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const email = `mfa-${uid()}@jbelite.demo`;
    const created = await admin.post("/admin/users", { email, name: "MFA Tester", role_ids: ["staff"] });
    expect(created.status).toBe(200);
    const temp = created.body.temporary_password;

    await loginWithForm(page, email, temp);
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();
    await page.getByRole("link", { name: "Account and security" }).click();
    const secret = (await page.locator("code").first().innerText()).trim();
    await page.getByLabel("Code", { exact: true }).fill(authenticator.generate(secret));
    await page.getByRole("button", { name: "Turn on" }).click();
    await expect(page.getByText("Multi-factor sign-in is on")).toBeVisible();

    // second step is now required
    await page.getByRole("button", { name: "Sign out" }).click();
    await loginWithForm(page, email, temp);
    await expect(page.getByLabel("Authentication code")).toBeVisible();
    await page.getByLabel("Authentication code").fill("000000");
    await page.getByRole("button", { name: "Verify" }).click();
    await expect(page.getByRole("alert")).toContainText("Wrong code");
    await page.getByLabel("Authentication code").fill(authenticator.generate(secret));
    await page.getByRole("button", { name: "Verify" }).click();
    await expect(page.getByRole("navigation", { name: "Modules" })).toBeVisible();

    // password change
    await page.goto("/account");
    await page.getByLabel("Current password").fill(temp);
    await page.getByLabel("New password").fill("A-much-longer-pass-123");
    await page.getByRole("button", { name: "Change password" }).click();
    await expect(page.getByText("Password changed")).toBeVisible();

    await admin.patch(`/admin/users/${created.body.user.id}`, { active: false, reason: "e2e cleanup" });
  });
});
