// Staff screens speak plain language: no feature IDs like "(SVC-01)", rule keys like "attendance_policy" or env var
// names like REACT_APP_..., and status badges start with a capital letter.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

const PAGES = [
  ["usr_svcmgr", "/service", "Service tickets"],
  ["usr_svcmgr", "/service/work-orders", "Work orders"],
  ["usr_svcmgr", "/service/map", "Dispatch and engineer map"],
  ["usr_svcmgr", "/service/metrics", "Repair KPIs"],
  ["usr_svcmgr", "/service/pm", null],
  ["usr_svcmgr", "/support", "Teams support"],
  ["usr_svcmgr", "/support/tickets", "Service tickets"],
  ["usr_svcmgr", "/support/knowledge", "Approved knowledge"],
  ["usr_hr", "/hr/attendance", null],
  ["usr_fin", "/kpi/targets", "Targets against actuals"],
  ["usr_fin", "/finance/payables", null],
];
const DEV = /\((?:[A-Z]{2,4}-\d{2}[^)]*)\)|rule: |attendance_policy|sales_targets|kpi_targets|REACT_APP_/;

test.describe("PLT-01 plain staff language", () => {
  for (const [user, path, heading] of PAGES) {
    test(`${path} shows no feature IDs, rule keys or env var names`, async ({ page, request }) => {
      await loginAs(page, request, user, path);
      if (heading) await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
      else await page.waitForTimeout(2000);
      const text = await page.locator("main").innerText();
      expect(text).not.toMatch(DEV);
    });
  }

  test("status badges read in sentence case", async ({ page, request }) => {
    await loginAs(page, request, "usr_svcmgr", "/support");
    const badge = page.getByRole("table").getByText(/^(Waiting on staff|Waiting on client|resolved|open)$/).first();
    await expect(badge).toBeVisible();
    // the first letter shows as a capital through CSS; the value itself (and text matching in tests) is unchanged
    expect(await badge.evaluate((el) => getComputedStyle(el, "::first-letter").textTransform)).toBe("uppercase");
  });
});
