// Regressions from the Dec 2026 codebase audit (staff app).
const { test, expect } = require("@playwright/test");
const { loginAs, uid } = require("../support/helpers");

test.describe("Audit fixes (PLT-01, PLT-03)", () => {
  test("PLT-01 a server error while loading the session keeps the user signed in", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/");
    await page.route("**/api/auth/me", (route) => route.fulfill({ status: 500, body: "boom" }));
    await page.reload();
    await expect(page.getByText("We couldn't reach the server")).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem("jb_token"))).toBeTruthy();
    await page.unroute("**/api/auth/me");
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.getByText("We couldn't reach the server")).toHaveCount(0);
    await expect(page).not.toHaveURL(/\/login/);
  });

  test("PLT-03 double-clicking Send broadcasts once", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/broadcast");
    let posts = 0;
    page.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/notifications/broadcast")) posts += 1; });
    await page.getByLabel("Title").fill(`E2E once ${uid()}`);
    await page.getByRole("button", { name: "Send" }).dblclick();
    await expect(page.getByText(/Sent to \d+ people/)).toBeVisible();
    expect(posts).toBe(1);
  });
});
