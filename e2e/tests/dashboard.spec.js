const { test, expect } = require("@playwright/test");
const { loginAs, loginFullDashboard } = require("../support/helpers");

test.describe("CEO-01 dashboard v1", () => {
  test("shows live KPIs and answers a question", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    for (const k of ["Bookings this month", "Open quotations", "Open purchase orders", "Open deliveries", "Inventory value"]) {
      await expect(page.getByText(k, { exact: true }).last()).toBeVisible();
    }
    await expect(page.getByRole("region", { name: "Sales by month" })).toBeVisible();
    await page.getByLabel("Ask a question").fill("Which orders are late?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: /orders are past their committed date/ })).toBeVisible();
  });

  test("@mobile dashboard fits a phone", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    await expect(page.getByText("Bookings this month", { exact: true }).last()).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
});
