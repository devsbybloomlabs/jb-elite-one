const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test("PLT-05 converts USD to PHP and shows the BSP rate date", async ({ page, request }) => {
  await loginAs(page, request, "usr_admin", "/admin/fx");
  await page.getByRole("button", { name: "Convert" }).click();
  await expect(page.getByText(/PHP\s[\d,]+\.\d{2}/)).toBeVisible();
  await expect(page.getByText(/BSP rate of \d{4}-\d{2}-\d{2}/)).toBeVisible();
});
