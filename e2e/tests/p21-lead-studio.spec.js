// P21 I: a lead builds a view in the lead studio from words or chips, saves it, uses it as their first screen, and
// reads the period summary on /today. Numbers come from the registry; only the layout is generated.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("P21 I lead studio", () => {
  test("P21 I lead makes a view from words, saves it and uses it as the first screen", async ({ page, request }) => {
    const name = `P21 view ${uid()}`;
    await loginAs(page, request, "usr_salesmgr", "/today/studio");
    await page.getByLabel("What do you need to see today?").fill("quiet deals and my approvals this week");
    await page.getByRole("button", { name: "Make my view" }).click();
    const preview = page.getByTestId("studio-preview");
    await expect(preview.getByTestId("today-figure-my_open_deals")).toBeVisible({ timeout: 15000 });
    await expect(preview.getByTestId("today-figure-waiting_on_me")).toBeVisible();
    // a chip adds a section
    await page.getByRole("button", { name: "Today's visits" }).click();
    await expect(preview.getByTestId("today-list-visits_today")).toBeVisible();
    await page.getByLabel("View name").fill(name);
    await page.getByRole("button", { name: "Save view" }).click();
    await expect(page.getByText("View saved")).toBeVisible();
    await page.getByRole("button", { name: `Use ${name} as my first screen` }).click();
    await expect(page.getByText("This is now your first screen")).toBeVisible();
    await page.goto("/today");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
    await expect(page.getByTestId("today-list-visits_today")).toBeVisible();
    // clean up through the API
    const mgr = await apiAs(request, "usr_salesmgr");
    const v = (await mgr.get("/today/studio/views")).body.items.find((x) => x.name === name);
    await mgr.del(`/today/studio/views/${v.id}`);
  });

  test("P21 I lead reads the period summary on /today and switches the period", async ({ page, request }) => {
    await loginAs(page, request, "usr_salesmgr", "/today");
    const card = page.getByTestId("today-summary");
    await expect(card.getByTestId("summary-headline")).toBeVisible({ timeout: 20000 });
    await card.getByRole("radio", { name: "Month" }).click();  // P21 H2: the period is a Rubber Segment (radio group)
    await expect(card).toContainText("the last 30 days", { ignoreCase: true });
    await expect(card.getByRole("link", { name: /Deals won/ })).toBeVisible();
  });

  test("P21 I a rep has no lead studio", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/today");
    await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
    await expect(page.getByTestId("open-studio")).toHaveCount(0);
    await expect(page.getByTestId("today-summary")).toHaveCount(0);
  });
});
