const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

// P14C: BIR forms in Finance. The accountant opens Finance > Tax forms, fills the company details, lists a withholding in
// the register, opens the 1601-EQ it feeds, overwrites an item, saves a draft, exports it, marks it filed, reopens it and
// makes the supplier's 2307. A far-off year keeps every run's register and drafts separate from the dev data.
test("P14C BIR forms: register to 1601-EQ draft, edit, export, file, reopen and 2307", async ({ page, request }) => {
  test.setTimeout(180_000);
  const fin = await apiAs(request, "usr_fin");
  let year = null;
  const years = Array.from({ length: 61 }, (_, i) => 2040 + i).sort(() => Math.random() - 0.5);
  for (const y of years) { // a far-off year with an empty register and no drafts
    const reg = (await fin.get(`/accounting/bir/ewt?company_id=JBE-PH&start=${y}-01-01&end=${y}-12-31`)).body.items;
    const cat = (await fin.get(`/accounting/bir/catalog?company_id=JBE-PH&year=${y}`)).body.items;
    if (!reg.length && cat.every((r) => r.status === "not_started")) { year = y; break; }
  }
  expect(year, "every year 2040-2100 is used by earlier runs: cd backend && .venv/bin/python -m scripts.reset_bir_test_years").not.toBeNull();
  const payee = `E2E Supplier ${uid()}`;
  const ref = `E2E-REF-${uid()}`;

  await loginAs(page, request, "usr_fin", "/finance");
  await page.getByRole("navigation", { name: "Finance sections" }).getByRole("link", { name: "Tax forms (BIR)" }).click();
  await expect(page.getByRole("heading", { name: "Tax forms (BIR)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "HR statutory reports" })).toBeVisible();

  // the list shows every form with its due date, and each form carries an info tip
  await expect(page.getByRole("row").filter({ hasText: "1601-C" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "About 1601-C" }).first()).toBeVisible();

  // company details (placeholders until confirmed)
  await page.getByRole("tab", { name: "Company details" }).click();
  await expect(page.getByText("Placeholder", { exact: true })).toBeVisible();
  await page.getByLabel("TIN (9 digits)").fill("123-456-789");
  await page.getByLabel("RDO code").fill("044");
  await page.getByRole("button", { name: "Save details" }).click();
  await expect(page.getByText("Company details saved")).toBeVisible();

  // the withholding register
  await page.getByRole("tab", { name: "Withholding register" }).click();
  await page.getByRole("button", { name: "Add entry" }).click();
  await page.getByLabel("Date", { exact: true }).fill(`${year}-01-15`);
  await page.getByLabel("Payee", { exact: true }).fill(payee);
  await page.getByLabel("Income payment (PHP)").fill("100000");
  await page.getByLabel("Rate (%)").fill("1");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Entry added")).toBeVisible();

  // the 1601-EQ for that quarter
  await page.getByRole("tab", { name: "Forms" }).click();
  await page.getByLabel("Year").fill(String(year));
  await page.getByRole("combobox", { name: "Form" }).click();
  await page.getByRole("option", { name: "1601-EQ" }).click();
  await page.getByRole("row").filter({ hasText: `Q1 ${year}` }).first().click();
  await expect(page.getByRole("heading", { name: /BIR 1601-EQ/ })).toBeVisible();
  // the form is drawn on its paper; each box reads out its figure as data-value
  const sheet = page.locator("main .bir-sheets");
  const item = (no) => sheet.locator(`button[aria-label^="Item ${no}:"]`).first();
  await expect(item(19)).toHaveAttribute("data-value", "1,000.00"); // Total Taxes Withheld for the Quarter
  await expect(item(25)).toHaveAttribute("data-value", "0.00"); // Tax Still Due/(Over-remittance)
  await expect(page.getByText(/has no TIN in the withholding register/)).toBeVisible(); // a gap to fix
  await expect(page.getByText("To fix before filing")).toBeVisible();
  await expect(page.getByText(payee).first()).toBeVisible(); // the QAP attachment lists the payee

  // overwrite item 22 and save as a draft; totals follow it
  await item(22).click();
  await page.getByRole("textbox", { name: /^Item 22:/ }).fill("100");
  await page.getByRole("textbox", { name: /^Item 22:/ }).press("Enter");
  await page.getByRole("button", { name: "Save as draft" }).click();
  await expect(page.getByText("Draft saved")).toBeVisible();
  await page.reload();
  await expect(item(22)).toHaveAttribute("data-value", "100.00");
  await expect(item(22)).toHaveClass(/bir-over/);
  await expect(item(25)).toHaveAttribute("data-value", "(100.00)");

  // recalculating keeps the edit
  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(page.getByText("Recalculated")).toBeVisible();
  await expect(item(22)).toHaveAttribute("data-value", "100.00");

  // exports and print
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export PDF" }).click()]);
  expect(pdf.suggestedFilename()).toMatch(/^bir-1601-EQ-.*\.pdf$/);
  const [xlsx] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export Excel" }).click()]);
  expect(xlsx.suggestedFilename()).toMatch(/\.xlsx$/);
  await page.evaluate(() => { window.__printed = 0; window.print = () => { window.__printed += 1; }; });
  await page.getByRole("button", { name: "Print" }).click();
  expect(await page.evaluate(() => window.__printed)).toBe(1);

  // mark as filed: figures freeze and editing stops
  await page.getByRole("button", { name: "Mark as filed" }).click();
  await page.getByLabel("Reference number").fill(ref);
  await page.getByRole("button", { name: "Mark as filed" }).last().click();
  await expect(page.getByText("Marked as filed")).toBeVisible();
  await expect(page.getByText(`reference ${ref}`).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Reopen" })).toBeVisible();

  // the list shows it filed
  await page.getByRole("link", { name: "All tax forms" }).click();
  await page.getByLabel("Year").fill(String(year));
  await expect(page.getByRole("row").filter({ hasText: `Q1 ${year}` }).filter({ hasText: "1601-EQ" })).toContainText("Filed");

  // reopen to amend
  await page.getByRole("row").filter({ hasText: `Q1 ${year}` }).filter({ hasText: "1601-EQ" }).click();
  await page.getByRole("button", { name: "Reopen" }).click();
  await page.getByLabel("Why reopen it?").fill("E2E amended return");
  await page.getByRole("dialog").getByRole("button", { name: "Reopen" }).click();
  await expect(page.getByText("Form reopened")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft" })).toBeVisible();

  // the supplier's 2307 for the quarter
  await page.goto(`/finance/tax-forms/2307/${year}-Q1`);
  await page.getByRole("row").filter({ hasText: payee }).click();
  await expect(page.getByRole("heading", { name: /BIR 2307/ })).toBeVisible();
  await expect(page.locator("main .bir-sheets").locator('button[aria-label^="Item 4:"]').first()).toBeVisible(); // the payee's registered address box
  await expect(page.getByText(payee).first()).toBeVisible();

  // clean up the register entry (the form is open again) and put the company details back as placeholders for the next run
  const left = (await fin.get(`/accounting/bir/ewt?company_id=JBE-PH&start=${year}-01-01&end=${year}-12-31`)).body.items;
  for (const e of left) await fin.del(`/accounting/bir/ewt/${e.id}`);
  await fin.put("/accounting/bir/settings", { company_id: "JBE-PH", tin: "", rdo_code: "", details_confirmed: false });
});

// P14C: a payroll form opens straight from the list with its figures, schedules and the HR link; a viewer is kept out.
test("P14C BIR forms: 1604-C alphalist from payroll and who may open the screen", async ({ page, request }) => {
  await loginAs(page, request, "usr_fin", "/finance/tax-forms/1604-C/2026");
  await expect(page.getByRole("heading", { name: /BIR 1604-C/ })).toBeVisible();
  await expect(page.locator("main .bir-page").first()).toBeVisible(); // the form on its paper
  await expect(page.getByText("Schedule 7.x  Alphalist of employees (attachment)")).toBeVisible();
  await expect(page.getByText("Total taxes withheld (per payslips)")).toBeVisible(); // working figures beside the paper form
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download CSV" }).first().click()]);
  expect(csv.suggestedFilename()).toMatch(/alphalist\.csv$/);

  // HR statutory still works and links across
  await page.goto("/hr/statutory");
  await page.getByRole("link", { name: "Finance, Tax forms" }).click();
  await expect(page.getByRole("heading", { name: "Tax forms (BIR)" })).toBeVisible();

  // a sales rep has no Finance access
  const rep = await apiAs(request, "usr_rep_ph");
  expect((await rep.get("/accounting/bir/catalog?company_id=JBE-PH")).status).toBe(403);
});
