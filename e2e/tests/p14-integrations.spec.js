const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test.describe("P14D integrations hub", () => {
  test("P14D Admin > Integrations lists every connection with a summary, modes and settings checklists", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin");
    await page.getByRole("navigation", { name: "Admin sections" }).getByRole("link", { name: "Integrations", exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/integrations$/);
    await expect(page.getByTestId("integrations-summary")).toContainText(/mock|healthy/);
    for (const name of ["Microsoft 365 mail", "Microsoft 365 Teams", "Bloom Connect", "Bloom Engage", "Mobile push (Expo)",
      "Bank feeds", "Courier tracking", "Payroll tool (parallel run)", "Market feed", "Machine export parsers",
      "Exchange rates", "Map tiles", "Speech to text", "MongoDB", "Anthropic Claude"]) {
      await expect(page.getByText(name, { exact: true }).first()).toBeVisible();
    }
    const card = page.getByTestId("integration-m365_mail");
    await expect(card.getByText("Mock", { exact: true })).toBeVisible();
    await expect(card.getByRole("list", { name: "Settings checklist" })).toContainText("GRAPH_TENANT_ID");
  });

  test("P14D Test now shows a result toast, records history and the setup guide opens", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/integrations");
    const card = page.getByTestId("integration-banks");
    await card.getByRole("button", { name: "Test now" }).click();
    await expect(page.getByText(/Bank feeds passed \(mock\)/)).toBeVisible();
    await expect(card).toContainText(/Checked/);
    await card.getByRole("button", { name: "History and setup" }).click();
    await expect(page.getByText("Setup guide")).toBeVisible();
    await expect(page.getByText("Check history")).toBeVisible();
    await expect(page.getByText("passed").first()).toBeVisible();
  });

  test("P14D the integrations page needs the admin module", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/admin/integrations");
    await expect(page.getByTestId("integrations-summary")).toHaveCount(0);
  });
});
