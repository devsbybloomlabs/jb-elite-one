// P21 A: the sales rep lands on their day (/today): visits in time order with Overdue, deals waiting on them, tasks
// due, the month against target and their shortcuts (SALES-3, SALES-7, SALES-19).
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs } = require("../support/helpers");

test.describe("P21 A sales rep first screen", () => {
  test("P21 A SALES-19 rep lands on /today with their visits, deals waiting on them and tasks due", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const late = (await rep.post("/field/visits", { customer_code: "CUS-0004", planned_at: new Date(Date.now() - 30 * 60000).toISOString(), purpose: "P21 e2e late visit" })).body;
    try {
      await loginAs(page, request, "usr_rep_ph", "/");
      await expect(page).toHaveURL(/\/today$/);
      await expect(page.getByRole("heading", { level: 1 })).toContainText("Your day");
      for (const key of ["my_visits_today", "my_open_deals", "my_open_quotes", "my_month"]) await expect(page.getByTestId(`today-figure-${key}`)).toBeVisible();
      await expect(page.getByTestId("today-list-visits_today")).toBeVisible();
      await expect(page.getByTestId("today-list-deal_next_steps")).toBeVisible();
      await expect(page.getByTestId("today-list-tasks_due")).toBeVisible();
      // the late visit is the most urgent thing that needs the rep
      const needs = page.getByTestId("needs-you");
      await expect(needs.getByRole("link").first()).toContainText("Visit to");
      // one clock prompt on the first screen besides the top bar (SALES-3)
      await expect(page.getByTestId("shortcut-clock")).toHaveCount(1);
      await expect(page.getByText("Click to Clock-In")).toHaveCount(0);
    } finally {
      await rep.post(`/field/visits/${late.id}/cancel`, { reason: "e2e cleanup" });
    }
  });

  test("P21 A SALES-7 target this month opens My KPIs; shortcuts open a quotation and Search", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/today");
    await page.getByTestId("today-figure-my_month").click();
    await expect(page).toHaveURL(/\/account\/work\/kpis$/);
    await page.goto("/today");
    await page.getByTestId("shortcut-new_quote").click();
    await expect(page).toHaveURL(/\/sales\/quotations\/new$/);
    await page.goto("/today");
    await page.getByTestId("shortcut-find_customer").click();
    await expect(page.getByRole("dialog").getByRole("combobox").or(page.getByRole("dialog").getByRole("searchbox")).first()).toBeVisible();
  });

  test("P21 A a deal waiting on the rep opens that quotation", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/today");
    const card = page.getByTestId("today-list-deal_next_steps");
    await expect(card).toBeVisible({ timeout: 20000 });
    const row = card.locator("li a").first();
    if (!(await row.count())) test.skip(true, "no quotation waits on this rep in this database");
    await row.click();
    await expect(page).toHaveURL(/\/sales\/(quotations\/qt_|customers\/)/);
  });
});
