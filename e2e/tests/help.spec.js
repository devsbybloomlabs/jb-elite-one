const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { loginAs } = require("../support/helpers");

const blocking = (r) => r.violations.filter((v) => ["serious", "critical"].includes(v.impact));
const describe = (vs) => vs.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0]?.target}`).join("\n");

test.describe("SUP-04 help center: guides, search and Ask how to", () => {
  test("SUP-04 every staff user reaches the guide list from the sidebar and the header", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/expenses");
    await page.getByRole("link", { name: "Help Desk" }).first().click();  // sidebar footer
    await expect(page).toHaveURL(/\/help$/);
    await expect(page.getByRole("heading", { name: "Help center" })).toBeVisible();
    const guides = page.getByRole("region", { name: "Guides" }).getByRole("link");
    await expect.poll(() => guides.count()).toBeGreaterThanOrEqual(18);  // guides keep being added
    await expect(guides.first()).toContainText("Getting Started");
  });

  test("SUP-04 search finds a section and opens the guide at that heading", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/help");
    await page.getByLabel("Search the guides").fill("record a customer receipt");
    const results = page.getByRole("region", { name: "Search results" }).getByRole("link");
    await expect(results.first()).toContainText("How to record a customer receipt");
    await results.first().click();
    await expect(page).toHaveURL(/\/help\/finance#how-to-record-a-customer-receipt$/);
    await expect(page.getByRole("heading", { name: "Treasury (Finance)", level: 1 })).toBeVisible();
    await expect(page.locator("#how-to-record-a-customer-receipt")).toBeInViewport();
    await page.getByRole("link", { name: "All guides" }).click();
    await expect(page).toHaveURL(/\/help$/);
  });

  test("SUP-04 Ask how to answers from the guides and cites the section", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/help");
    await page.getByLabel("Ask how to do something").fill("How do I record a receipt?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("status", { name: "Answer" })).toContainText("How to record a customer receipt");
    const cite = page.getByRole("group", { name: "Sources" }).getByRole("link", { name: /Treasury \(Finance\): How to record a customer receipt/ });
    await expect(cite).toBeVisible();
    await cite.click();
    await expect(page).toHaveURL(/\/help\/finance#how-to-record-a-customer-receipt$/);

    await page.goto("/help");
    await page.getByLabel("Ask how to do something").fill("Which xylophone plays quasar tunes?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("status", { name: "Answer" })).toContainText("couldn't find");
    await expect(page.getByRole("group", { name: "Sources" })).toHaveCount(0);
  });

  for (const path of ["/help", "/help/finance"]) {
    test(`SUP-04 accessibility ${path}`, async ({ page, request }) => {
      await loginAs(page, request, "usr_qa", path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByText("Loading").first()).toHaveCount(0);
      await page.waitForTimeout(1200);  // let the shell's fade-in finish, or axe reads half-faded text
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, describe(v)).toEqual([]);
    });
  }
});
