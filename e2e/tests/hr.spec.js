const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, nameOf, employeeOf, rx, pick } = require("../support/helpers");

const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`; };  // local parts: toISOString shifts a month in UTC+8

/** A random weekday a few years out, so repeated runs don't overlap earlier leave. */
function farWeekday() {
  const d = new Date(Date.UTC(2028 + Math.floor(Math.random() * 8), Math.floor(Math.random() * 12), 1 + Math.floor(Math.random() * 25)));
  while ([0, 6].includes(d.getUTCDay())) d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

test.describe("HR and payroll", () => {
  test("HR-01 employee list, record with government IDs shown in full to HR", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/employees");
    await page.getByRole("textbox", { name: "Search" }).fill("Arnel");
    await page.getByRole("cell", { name: /Arnel Torres/ }).click();
    await expect(page.getByRole("heading", { name: "Arnel Torres" })).toBeVisible();
    await expect(page.getByText("Shown in full because you work in People Hub.")).toBeVisible();
    await page.getByRole("link", { name: "Org chart" }).click();
    await expect(page.getByRole("link", { name: "J. Briones Jr." })).toBeVisible();
  });

  test("HR-01 a view-only role sees masked IDs", async ({ page, request }) => {
    const hr = await apiAs(request, "usr_fin");
    const emp = (await hr.get("/hr/employees?q=Arnel")).body.items[0];
    await loginAs(page, request, "usr_ceo", `/hr/employees/${emp.id}`);
    await expect(page.getByText("Masked. Only People Hub (HR) can see the full values.")).toBeVisible();
  });

  test("HR-01 finance sees bank details for payment but government IDs stay masked", async ({ page, request }) => {
    const fin = await apiAs(request, "usr_fin");
    const emp = (await fin.get("/hr/employees?q=Arnel")).body.items[0];
    await loginAs(page, request, "usr_fin", `/hr/employees/${emp.id}`);
    await expect(page.getByText("Bank details shown for salary payment. Government IDs are masked; only People Hub (HR) can see them in full.")).toBeVisible();
  });

  test("HR-03 HR-04 off-cycle payroll run for chosen employees, cancelled with a reason", async ({ page, request }) => {
    const hr = await apiAs(request, "usr_hr");
    const name = `Offcycle ${uid()}`;
    const emp = (await hr.post("/hr/employees", { name, company_id: "JBE-PH", department: "Sales", hire_date: "2024-01-15",
      pay: { basis: "monthly", base_minor: 2500000, allowances: [] } })).body;
    expect(emp.id).toBeTruthy();
    await loginAs(page, request, "usr_hr", "/hr/payroll");
    await page.getByRole("button", { name: "New payroll run" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByText("Off-cycle: choose employees").click();
    await dialog.getByLabel("Find employees").fill(name);
    await dialog.getByRole("checkbox", { name }).click();
    await expect(dialog.getByText("1 selected")).toBeVisible();
    await dialog.getByRole("button", { name: "Create" }).click();
    await expect(page.getByText(/selected employees/)).toBeVisible();
    await page.getByRole("button", { name: "Compute" }).click();
    await expect(page.getByRole("cell", { name: new RegExp(name) })).toBeVisible();
    const runId = page.url().split("/").pop();
    const run = (await hr.get(`/hr/payroll/runs/${runId}`)).body;
    expect(run.employee_count).toBe(1);
    expect(run.kind).toBe("partial");
    // HR-03: cancelling asks for a reason first instead of acting on one click
    await page.getByRole("button", { name: "Cancel run" }).click();
    const cancelDlg = page.getByRole("dialog");
    await expect(cancelDlg.getByText(/inputs go back to the queue/)).toBeVisible();
    expect((await hr.get(`/hr/payroll/runs/${runId}`)).body.status).toBe("computed");
    await cancelDlg.getByLabel("Reason").fill("E2E wrong cut-off");
    await cancelDlg.getByRole("button", { name: "Cancel run" }).click();
    await expect(page.getByText("Cancelled: E2E wrong cut-off")).toBeVisible();
    expect((await hr.get(`/hr/payroll/runs/${runId}`)).body.status).toBe("cancelled");
  });

  test("HR-02 HR-08 staff file leave in self-service and HR sees it waiting for approval", async ({ page, request }) => {
    const day = farWeekday();
    await loginAs(page, request, "usr_qa", "/me/leave");
    await page.getByRole("button", { name: "File leave" }).click();
    await page.getByRole("dialog").getByLabel("Type").click();
    await page.getByRole("option", { name: "Leave without pay" }).click();
    await page.getByLabel("From").fill(day);
    await page.getByLabel("To").fill(day);
    await page.getByLabel("Reason").fill("E2E errand");
    await page.getByRole("dialog").getByRole("button", { name: /^File( \d+ days?)?$/ }).click();
    await expect(page.getByText("Leave filed")).toBeVisible();
    const shown = new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    await expect(page.getByRole("cell", { name: shown })).toBeVisible();   // dates read "Apr 25, 2030"
    await page.goto("/me/requests");
    await expect(page.getByText(/waiting on sales manager/).first()).toBeVisible();
    const hr = await apiAs(request, "usr_hr");
    const req = (await hr.get("/hr/leave?status=pending")).body.items.find((r) => r.start === day && r.user_id === "usr_qa");
    expect(req).toBeTruthy();
    await loginAs(page, request, "usr_hr", "/hr/leave");
    await expect(page.getByRole("cell", { name: shown })).toBeVisible();
    await (await apiAs(request, "usr_qa")).post(`/hr/me/leave/${req.id}/cancel`);
  });

  test("HR-02 attendance board and monthly summary", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/attendance");
    await expect(page.getByRole("region", { name: "Attendance today" })).toBeVisible();
    await page.getByRole("link", { name: "Monthly summary" }).click();
    await expect(page.getByText("Late min", { exact: true })).toBeVisible();
  });

  test("HR-03 HR-04 seeded payroll run is paid and its journal balances", async ({ page, request }) => {
    const fin = await apiAs(request, "usr_fin");
    const run = (await fin.get("/hr/payroll/runs?company_id=JBE-PH&status=paid&limit=1000")).body.items.find((r) => r.status === "paid" && r.kind === "regular");
    expect(run, "seeded paid run").toBeTruthy();
    // open it by link: test runs pile up in the dev DB, so the list may not show the seeded run on screen
    await loginAs(page, request, "usr_fin", `/hr/payroll/${run.id}`);
    await expect(page.getByRole("heading", { name: new RegExp(run.number) })).toBeVisible();
    await expect(page.getByText(/^Totals balance/)).toBeVisible();
    await expect(page.getByText(/Payroll .* paid/).first()).toBeVisible();
    const qa = (await employeeOf(request, "usr_qa")).name;
    await page.getByRole("cell", { name: rx(qa) }).first().click();
    await expect(page.getByRole("dialog").getByText("Net pay", { exact: true })).toBeVisible();
    await expect(page.getByRole("dialog").getByText("SSS (employee)")).toBeVisible();
  });

  test("HR-05 skills matrix answers who can do a job", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/skills");
    await page.getByLabel("Who can do this? (dispatch lookup)").click();
    await page.getByRole("option", { name: "Kit changeover" }).click();
    await expect(page.getByText(/Arnel Torres/).first()).toBeVisible();
    await expect(page.getByText("Cohu handler service certification").first()).toBeVisible();
  });

  test("HR-06 recruitment pipeline and onboarding checklist", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/recruitment");
    await expect(page.getByText("Field Service Engineer · Service")).toBeVisible();
    await expect(page.getByText("Bea Aquino")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Onboarding checklists" })).toBeVisible();
    await expect(page.getByText(/Jun Dela Cruz/).first()).toBeVisible();
  });

  test("HR-07 assets and admin requests", async ({ page, request }) => {
    await loginAs(page, request, "usr_hr", "/hr/assets");
    await expect(page.getByRole("cell", { name: /Toyota Hilux/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Admin requests", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: /Certificate of employment/ }).first()).toBeVisible();
  });

  test("INT-06 parallel run pulls the current tool's register and flags differences", async ({ page, request }) => {
    await loginAs(page, request, "usr_fin", "/hr/parallel");
    const last = lastMonth();  // P27: the month field is a month list and a year list
    await pick(page, "Period, month", last.slice(5));
    await pick(page, "Period, year", last.slice(0, 4));
    await page.getByRole("button", { name: "Pull from current tool" }).click();
    await expect(page.getByText(/rows pulled/)).toBeVisible();
    await expect(page.getByText("Employees flagged")).toBeVisible();
    await expect(page.getByText(/^match$/i).first()).toBeVisible();
  });

  test("HR-08 staff see My HR but not the HR module, and payslips are their own", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/");
    await page.getByTestId("sidebar-profile").click();  // My work (the former My Space) sits in the Me sheet
    await expect(page.getByRole("link", { name: /My work/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("navigation", { name: "Modules" }).getByRole("link", { name: "People Hub" })).toHaveCount(0);
    await page.goto("/me/payslips");
    await expect(page.getByText(/^Net pay,/)).toBeVisible();
    const qa = await apiAs(request, "usr_qa");
    expect((await qa.get("/hr/payroll/runs")).status).toBe(403);
  });

  test("HR-08 clock and payslip on a phone @mobile", async ({ page, request }) => {
    await loginAs(page, request, "usr_qa", "/me/attendance");
    await expect(page.getByRole("region", { name: "Today" })).toBeVisible();
    await page.goto("/me/payslips");
    await page.getByRole("button", { name: "Open", exact: true }).first().click();  // phones list payslips as cards; seeded ones age, so open any
    await expect(page.getByRole("dialog").getByText("Net pay", { exact: true })).toBeVisible();
    const sw = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(sw).toBeLessThanOrEqual(page.viewportSize().width);
  });
});
