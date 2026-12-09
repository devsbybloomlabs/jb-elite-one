const { test, expect } = require("@playwright/test");
const { loginFullDashboard } = require("../support/helpers");

// P21 D: the live figures sit on the Command Deck slides (Sales: bookings and quotations; Operations: orders, purchase
// orders and stock), so the test opens the slide that holds each.
async function slide(page, name) {
  await page.getByRole("tablist", { name: "Slides" }).getByRole("tab", { name, exact: true }).click();
  return page.getByRole("tabpanel", { name });
}

test.describe("CEO-01 dashboard v1", () => {
  test("shows live KPIs and answers a question", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    const sales = await slide(page, "Sales");
    await expect(sales.getByTestId("headline-bookings")).toBeVisible();
    await expect(sales.getByText("Open quotations", { exact: true })).toBeVisible();
    await expect(sales.getByRole("region", { name: "Sales by month" })).toBeVisible();
    const ops = await slide(page, "Operations");
    for (const k of ["Open orders", "Open purchase orders", "Inventory value"]) {
      await expect(ops.getByText(k, { exact: true })).toBeVisible();
    }
    await page.getByLabel("Ask a question").fill("Which orders are late?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: /orders are past their committed date/ })).toBeVisible();
  });

  test("@mobile dashboard fits a phone", async ({ page, request }) => {
    await loginFullDashboard(page, request, "usr_ceo", "/dashboard");
    await expect(page.getByRole("region", { name: "Command Deck slides" })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
});
