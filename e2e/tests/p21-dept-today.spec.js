// P21 B "Your department today": department heads land on /today and see their department's numbers, what is late,
// the team's KPIs against target and who has what. Built from GET /api/today (the section registry).
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs } = require("../support/helpers");

test.describe("P21 B department today", () => {
  test("P21 B sales manager lands on /today and sees the department cards", async ({ page, request }) => {
    const api = (await (await apiAs(request, "usr_salesmgr")).get("/today")).body;
    expect(api.title).toBe("Your department today");
    await loginAs(page, request, "usr_salesmgr", "/");
    await expect(page).toHaveURL(/\/today$/, { timeout: 20000 });
    await expect(page.getByRole("heading", { name: "Your department today" })).toBeVisible({ timeout: 20000 });
    for (const f of api.figures) await expect(page.getByTestId(`today-figure-${f.key}`)).toContainText(f.label);
    const workload = page.getByTestId("today-list-team_workload");
    await expect(workload).toContainText("Team workload");
    await expect(workload).toContainText("Paolo Garcia");
    await expect(page.getByTestId("today-list-team_kpis")).toContainText("Team KPIs vs target");
    await expect(page.getByTestId("shortcut-pipeline")).toBeVisible();
  });

  test("P21 B a needs item opens its one record", async ({ page, request }) => {
    const api = (await (await apiAs(request, "usr_salesmgr")).get("/today")).body;
    test.skip(!api.needs.length, "nothing needs the sales manager in this database");
    await loginAs(page, request, "usr_salesmgr", "/today");
    const first = page.getByTestId("needs-you").getByRole("link").first();
    await expect(first).toContainText(api.needs[0].title, { timeout: 20000 });
    await first.click();
    await expect(page).toHaveURL(new RegExp(`${api.needs[0].link.replace(/[?]/g, "\\?")}$`));
  });

  test("P21 B service manager opens a ticket past the SLA from their screen", async ({ page, request }) => {
    const api = (await (await apiAs(request, "usr_svcmgr")).get("/today")).body;
    const ticket = api.needs.find((n) => n.section === "tickets_past_sla");
    test.skip(!ticket, "no service ticket is past the SLA in this database");
    await loginAs(page, request, "usr_svcmgr", "/");
    await expect(page).toHaveURL(/\/today$/, { timeout: 20000 });
    await page.getByTestId("needs-you").getByRole("link", { name: ticket.title }).click();
    await expect(page).toHaveURL(new RegExp(`/service/tickets/${ticket.source.id}$`));
  });

  test("P21 B purchasing manager has no Scoreboard card but sees the team workload", async ({ page, request }) => {
    await loginAs(page, request, "usr_purmgr", "/");
    await expect(page).toHaveURL(/\/today$/, { timeout: 20000 });
    await expect(page.getByTestId("today-figure-team_open_pos")).toContainText("Open purchase orders");
    await expect(page.getByTestId("today-list-team_workload")).toContainText("Ana Villanueva");
    await expect(page.getByTestId("today-list-team_kpis")).toHaveCount(0);
  });
});
