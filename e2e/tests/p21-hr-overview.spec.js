// P21 C: People Hub opens on Overview (headcount, in today, flagged clock-ins, leave and overtime waiting, payroll,
// contracts and probations ending), HR lands there after sign-in, and the tab strip still reaches every page.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const inDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d); };

test.describe("P21 C People Hub overview", () => {
  test("P21 C HR lands on People Hub Overview after sign-in", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/");
    await expect(page).toHaveURL(/\/hr$/, { timeout: 20000 });
    await expect(page.getByTestId("hr-overview")).toBeVisible();
    await expect(page.getByRole("link", { name: "Overview", exact: true })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { name: "Overview", level: 1 })).toBeVisible();
  });

  test("P21 C overview shows each card from the API, and a figure opens its list", async ({ page, request }) => {
    const api = (await (await apiAs(request, "usr_hr")).get("/today/pages/hr_overview")).body;
    expect(api.figures.map((f) => f.key)).toEqual(["hr_headcount", "hr_in_today", "hr_flagged_clockins", "hr_requests_waiting"]);
    await loginAs(page, request, "usr_hr", "/hr");
    await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
    for (const f of api.figures) {
      await expect(page.getByTestId(`today-figure-${f.key}`)).toContainText(f.label);
      await expect(page.getByTestId(`today-figure-${f.key}`)).toContainText(String(f.count));
    }
    await expect(page.getByTestId("needs-you")).toBeVisible();
    for (const s of api.lists) await expect(page.getByTestId(`today-list-${s.key}`)).toContainText(s.label);
    await page.getByTestId("today-figure-hr_headcount").click();
    await expect(page).toHaveURL(/\/hr\/org$/);
    await page.goBack();
    await page.getByTestId("today-figure-hr_flagged_clockins").click();
    await expect(page).toHaveURL(/\/hr\/attendance\/flagged$/);
    await expect(page.getByRole("heading", { name: "Flagged clock-ins", level: 1 })).toBeVisible();
  });

  test("P21 C the tab strip still reaches every People Hub page", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr");
    await expect(page.getByTestId("hr-overview")).toBeVisible({ timeout: 20000 });
    const tabs = page.getByRole("navigation", { name: "Section" }).first();
    for (const [label, url, heading] of [["Employees", /\/hr\/employees$/, "Employees"], ["Org chart", /\/hr\/org$/, "Organisation"],
      ["Attendance", /\/hr\/attendance$/, "Attendance"], ["Leave and overtime", /\/hr\/leave$/, "Leave and overtime"],
      ["Payroll", /\/hr\/payroll$/, "Payroll"], ["Overview", /\/hr$/, "Overview"]]) {
      await tabs.getByRole("link", { name: label, exact: true }).click();
      await expect(page).toHaveURL(url);
      await expect(page.getByRole("heading", { name: heading, level: 1 })).toBeVisible();
    }
    // an employee record's back link returns to the list, not the Overview
    await page.goto("/hr/employees");
    await page.getByRole("textbox", { name: "Search" }).fill("Arnel");
    await page.getByRole("cell", { name: /Arnel Torres/ }).click();
    await page.getByRole("link", { name: "Employees", exact: true }).last().click();
    await expect(page).toHaveURL(/\/hr\/employees$/);
  });

  test("P21 C contract ending shows on the Overview and opens the filtered list", async ({ page, request }) => {
    const hr = await apiAs(request, "usr_hr");
    const name = `Contract ${uid()}`;
    const emp = (await hr.post("/hr/employees", { name, company_id: "JBE-PH", department: "Sales", hire_date: inDays(-200),
      employment_type: "contractual", contract_end: inDays(3) })).body;
    expect(emp.contract_end).toBe(inDays(3));
    try {
      await loginAs(page, request, "usr_hr", "/hr");
      const cardEl = page.getByTestId("today-list-hr_ending_list");
      await expect(cardEl).toBeVisible({ timeout: 20000 });
      await cardEl.getByRole("link", { name: /See / }).click();
      await expect(page).toHaveURL(/\/hr\/employees\?ending=30$/);
      await expect(page.getByText("Probation or contract ends in the next 30 days")).toBeVisible();
      await expect(page.getByRole("cell", { name: new RegExp(name) })).toBeVisible();
      await page.getByRole("button", { name: "Show everyone" }).click();
      await expect(page).toHaveURL(/\/hr\/employees$/);
      // the record shows the date and the form edits it
      await page.goto(`/hr/employees/${emp.id}`);
      await expect(page.getByText("Contract ends")).toBeVisible();
      await page.getByRole("button", { name: "Edit" }).click();
      const dialog = page.getByRole("dialog");
      await expect(dialog.getByLabel("Probation ends")).toBeVisible();
      await dialog.getByLabel("Contract ends").fill(inDays(40));
      await dialog.getByRole("button", { name: "Save" }).click();
      await expect(dialog).toBeHidden();
      expect((await hr.get(`/hr/employees/${emp.id}`)).body.contract_end).toBe(inDays(40));
    } finally {
      await hr.patch(`/hr/employees/${emp.id}`, { status: "inactive" });
    }
  });

  test("P21 C FIN-23 payroll inputs list opens from a link", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/payroll?held=1");
    await expect(page.getByRole("heading", { name: "Payroll", level: 1 })).toBeVisible({ timeout: 20000 });
    const pending = (await (await apiAs(request, "usr_hr")).get("/hr/payroll/inputs?status=pending")).body.items;
    test.skip(!pending.length, "no queued payroll inputs in this database");
    await expect(page.getByRole("columnheader", { name: "Why it is held" }).or(page.getByText(pending[0].held_reason).first())).toBeVisible();
    await page.getByRole("link", { name: "Hide the list" }).click();
    await expect(page).toHaveURL(/\/hr\/payroll$/);
  });

  test("P21 C overview fits a 375 px phone with no sideways scroll", async ({ page, request }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await loginAs(page, request, "usr_hr", "/hr");
    await expect(page.getByTestId("today-screen")).toBeVisible({ timeout: 20000 });
    await expect(page.getByTestId("today-list-hr_payroll_list")).toBeVisible();
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(wide).toBeLessThanOrEqual(376);
    await page.screenshot({ path: test.info().outputPath("hr-overview-375.png"), fullPage: true });
  });
});
