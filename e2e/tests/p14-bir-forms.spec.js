const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

// P14C: BIR forms in Finance. The accountant opens Finance > Tax forms, fills the company details, lists a withholding in
// the register, opens the 1601-EQ it feeds, overwrites an item, saves a draft, exports it, marks it filed, reopens it and
// makes the supplier's 2307. A far-off year keeps every run's register and drafts separate from the dev data.
test("P14C BIR forms: register to 1601-EQ draft, edit, export, file, reopen and 2307", async ({ page, request }) => {
  test.setTimeout(180_000);
  const fin = await apiAs(request, "usr_fin");
  let year;
  for (;;) { // a far-off year with an empty register and no drafts
    year = 2040 + Math.floor(Math.random() * 60);
    const reg = (await fin.get(`/accounting/bir/ewt?company_id=JBE-PH&start=${year}-01-01&end=${year}-12-31`)).body.items;
    const cat = (await fin.get(`/accounting/bir/catalog?company_id=JBE-PH&year=${year}`)).body.items;
    if (!reg.length && cat.every((r) => r.status === "not_started")) break;
  }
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
  await page.getByLabel("Date").fill(`${year}-01-15`);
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
  const paper = page.getByLabel("BIR form 1601-EQ");
  await expect(paper.getByRole("row").filter({ hasText: "Total taxes withheld for the quarter" })).toContainText("1,000.00");
  await expect(paper.getByRole("row").filter({ hasText: "Tax still due / (overpayment)" }).first()).toContainText("0.00");
  await expect(page.getByText(/has no TIN in the withholding register/)).toBeVisible(); // a gap to fix
  await expect(page.getByText("To fix before filing")).toBeVisible();
  await expect(paper.getByText(payee)).toBeVisible(); // the QAP schedule lists the payee

  // overwrite item 17 and save as a draft; totals follow it
  const row17 = paper.getByRole("row").filter({ hasText: "Less: tax remitted in the return previously filed" });
  await row17.hover();
  await page.getByRole("button", { name: "Edit item 17" }).click();
  await page.getByLabel("Item 17").fill("100");
  await page.getByLabel("Item 17").press("Enter");
  await page.getByRole("button", { name: "Save as draft" }).click();
  await expect(page.getByText("Draft saved")).toBeVisible();
  await page.reload();
  await expect(paper.getByRole("row").filter({ hasText: "Less: tax remitted in the return previously filed" })).toContainText("100.00 *");
  await expect(paper.getByRole("row").filter({ hasText: "Tax still due / (overpayment)" }).first()).toContainText("(100.00)");

  // recalculating keeps the edit
  await page.getByRole("button", { name: "Recalculate" }).click();
  await expect(page.getByText("Recalculated")).toBeVisible();
  await expect(paper.getByRole("row").filter({ hasText: "Less: tax remitted in the return previously filed" })).toContainText("100.00 *");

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
  page.once("dialog", (d) => d.accept("E2E amended return"));
  await page.getByRole("button", { name: "Reopen" }).click();
  await expect(page.getByText("Form reopened")).toBeVisible();
  await expect(page.getByRole("button", { name: "Save draft" })).toBeVisible();

  // the supplier's 2307 for the quarter
  await page.goto(`/finance/tax-forms/2307/${year}-Q1`);
  await page.getByRole("row").filter({ hasText: payee }).click();
  await expect(page.getByRole("heading", { name: /BIR 2307/ })).toBeVisible();
  await expect(page.getByLabel("BIR form 2307").getByRole("row").filter({ hasText: "Total taxes withheld" })).toContainText("1,000.00");

  // clean up the register entry (the form is open again) and put the company details back as placeholders for the next run
  const left = (await fin.get(`/accounting/bir/ewt?company_id=JBE-PH&start=${year}-01-01&end=${year}-12-31`)).body.items;
  for (const e of left) await fin.del(`/accounting/bir/ewt/${e.id}`);
  await fin.put("/accounting/bir/settings", { company_id: "JBE-PH", tin: "", rdo_code: "", details_confirmed: false });
});

// P14C: a payroll form opens straight from the list with its figures, schedules and the HR link; a viewer is kept out.
test("P14C BIR forms: 1604-C alphalist from payroll and who may open the screen", async ({ page, request }) => {
  await loginAs(page, request, "usr_fin", "/finance/tax-forms/1604-C/2026");
  await expect(page.getByRole("heading", { name: /BIR 1604-C/ })).toBeVisible();
  const paper = page.getByLabel("BIR form 1604-C");
  await expect(paper.getByText("Schedule 7.x  Alphalist of employees")).toBeVisible();
  await expect(paper.getByText("Monthly 1601-C remittances")).toBeVisible();
  await expect(paper.getByRole("row").filter({ hasText: "Total taxes withheld (per payslips)" })).toBeVisible();
  const [csv] = await Promise.all([page.waitForEvent("download"), paper.getByRole("button", { name: "Download CSV" }).first().click()]);
  expect(csv.suggestedFilename()).toMatch(/alphalist\.csv$/);

  // HR statutory still works and links across
  await page.goto("/hr/statutory");
  await page.getByRole("link", { name: "Finance, Tax forms" }).click();
  await expect(page.getByRole("heading", { name: "Tax forms (BIR)" })).toBeVisible();

  // a sales rep has no Finance access
  const rep = await apiAs(request, "usr_rep_ph");
  expect((await rep.get("/accounting/bir/catalog?company_id=JBE-PH")).status).toBe(403);
});
