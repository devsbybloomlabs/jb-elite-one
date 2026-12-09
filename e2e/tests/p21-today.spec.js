// P21 role-first screens: /today is built from GET /api/today (the section registry) and shows only what the person
// may open. Phase specs (A rep, B department, C HR) add their own role checks.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs } = require("../support/helpers");

test.describe("P21 today", () => {
  test("P21 21.0 today screen shows the API's figures, what needs you and shortcuts", async ({ page, request }) => {
    const api = (await (await apiAs(request, "usr_ceo")).get("/today")).body;
    await loginAs(page, request, "usr_ceo", "/today");
    await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
    for (const f of api.figures) await expect(page.getByTestId(`today-figure-${f.key}`)).toContainText(f.label);
    await expect(page.getByTestId("needs-you")).toBeVisible();
    for (const s of api.shortcuts) await expect(page.getByTestId(`shortcut-${s.key}`)).toBeVisible();
  });

});
