const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test.describe("P14D integrations hub (P16B layout)", () => {
  test("P14D Admin > Integrations lists every connection with a summary and a status chip on each card", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin");
    await page.getByRole("navigation", { name: "Admin sections" }).getByRole("link", { name: "Integrations", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/integrations/);
    await expect(page.getByTestId("integrations-summary")).toContainText(/connected/);
    for (const name of ["Microsoft 365 mail", "Microsoft Teams", "Bloom Connect", "Bloom Engage", "Expo push",
      "Bank feeds", "Courier tracking", "Payroll tool", "Market feed", "Machine exports",
      "Exchange rates", "Map tiles", "Speech to text", "MongoDB", "Anthropic Claude", "OpenRouter"]) {
      await expect(page.getByText(name, { exact: true }).first()).toBeVisible();
    }
    await expect(page.getByTestId("integration-m365_mail").getByText("Mock", { exact: true })).toBeVisible();
  });

  test("P14D Test shows an inline result, records history and the setup steps open with the card", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/integrations?open=banks");
    const card = page.getByTestId("integration-banks");
    await expect(card.getByText("How to set it up")).toBeVisible();
    await card.getByRole("button", { name: "Test", exact: true }).click();
    await expect(card.getByTestId("integration-result")).toContainText(/Passed \(mock\)/);
    await expect(card.getByRole("list", { name: "Latest checks" })).toBeVisible();
  });

  test("P14D the integrations page needs the admin module", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/admin/integrations");
    await expect(page.getByTestId("integrations-summary")).toHaveCount(0);
  });
});
