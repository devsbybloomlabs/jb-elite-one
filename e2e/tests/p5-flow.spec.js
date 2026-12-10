const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, nameOf, employeeOf, rx } = require("../support/helpers");

const PNG = (text) => Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.from(` ${text} `)]);
const month = () => new Date().toISOString().slice(0, 7);

// Who holds each approval step in the demo org.
const APPROVER = { sales_manager: "usr_salesmgr", finance_manager: "usr_fin", ceo: "usr_ceo", hr_officer: "usr_hr",
  service_manager: "usr_svcmgr", accountant: "usr_acct" };

/** Most recent weekday before today (weekend receipts are flagged). */
function weekday() {
  const d = new Date(Date.now() - 86400000);
  while ([0, 6].includes(d.getDay())) d.setDate(d.getDate() - 1);
  return d.toISOString().slice(0, 10);
}

/** Letters only: the mock OCR stops a merchant name at a digit. */
const tag = () => Array.from({ length: 5 }, () => "ABCDEFGHJKLMNPQRSTUVWXYZ"[Math.floor(Math.random() * 24)]).join("");

/** An off-cycle payroll run for one employee, in a period of its own so reruns never collide with an earlier run. */
async function offCycleRun(hr, emp) {
  // The run must cover this month's reimbursement (inputs are paid by runs for their period or later) and stay within
  // the API's bounds (12 months ahead). Each paid run uses up one (period, cycle) slot for this employee for good, so
  // try the free slots at random; after ~26 flow runs on one dev DB (PH pays semi-monthly), reset P5 data (backend/scripts/reset_p5.py).
  const now = new Date();
  const slots = [];
  for (let m = 0; m <= 12; m++) {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + m, 1));
    for (const cycle of [1, 2]) slots.push({ period: d.toISOString().slice(0, 7), cycle });
  }
  slots.sort(() => Math.random() - 0.5);
  for (const { period, cycle } of slots) {
    const r = await hr.post("/hr/payroll/runs", { company_id: "JBE-PH", period, cycle, employee_ids: [emp.id],
      note: "P5 flow off-cycle run" });
    if (r.status === 200) return r.body;
    expect(r.status, JSON.stringify(r.body)).toBe(409);
  }
  throw new Error(`no free payroll slot for ${emp.name}; run backend/scripts/reset_p5.py`);
}

/** Open a journal entry from the ledger by a search term and check its debit and credit accounts. */
async function checkJournal(page, search, memo, debit, credit) {
  await page.goto("/finance/ledger");
  await page.getByRole("textbox", { name: "Search" }).fill(search);
  await page.getByRole("row").filter({ hasText: memo }).first().click();
  const lines = page.getByRole("region", { name: "Entry lines" });
  const amountCells = (acct) => lines.getByRole("row").filter({ hasText: new RegExp(`^${acct} `) }).getByRole("cell");
  await expect(amountCells(debit).nth(2)).not.toHaveText("");
  await expect(amountCells(debit).nth(3)).toHaveText("");
  await expect(amountCells(credit).nth(2)).toHaveText("");
  await expect(amountCells(credit).nth(3)).not.toHaveText("");
  await page.keyboard.press("Escape");
}

/** A fresh JBE-PH order for rep.ph, classified as the given deal type (as tests/test_kpi.py and kpi.spec.js do). */
async function deal(request, type) {
  const mgr = await apiAs(request, "usr_salesmgr");
  const c = await mgr.post("/customers", { name: `P5 Flow ${uid()}`, company_id: "JBE-PH", country: "PH", currency: "PHP",
    account_owner_email: "rep.ph@jbelite.demo" });
  await mgr.post(`/customers/${c.body.code}/contacts`, { name: "Buyer", email: `p5-${uid()}@example.com`, is_primary: true });
  const rep = await apiAs(request, "usr_rep_ph");
  const q = await rep.post("/quotations", { customer_code: c.body.code, lines: [{ sku: "SPR-SUCTION", qty: 1 }] });
  await rep.post(`/quotations/${q.body.id}/send`);
  const a = await rep.post(`/quotations/${q.body.id}/accept`, { customer_po: `PO-${uid()}` });
  const so = a.body.sales_order;
  expect((await mgr.post(`/field/matching/${so.id}/override`, { type, reason: "P5 flow deal type" })).status).toBe(200);
  return so;
}

// P5 exit: expense -> approval -> payroll -> GL. A staff member captures a receipt, the chain approves it, the claim
// posts and queues a reimbursement, an off-cycle payroll run pays it, the run's journal balances, and the payslip shows it.
test("P5 EXP-01 EXP-02 EXP-04 EXP-06 HR-03 HR-04 HR-08 expense to approval to payroll to GL", async ({ page, request }) => {
  test.setTimeout(150_000);
  const merchant = `Jollibee ${tag()}`;
  const amount = (1000 + Math.floor(Math.random() * 900)).toLocaleString("en-US", { minimumFractionDigits: 2 });
  const day = weekday();

  // EXP-01 / EXP-02: capture the receipt, OCR prefills, submit; the AI check and the chain show on the claim
  await loginAs(page, request, "usr_qa", "/expenses/new");
  await page.getByTestId("receipt-file").setInputFiles({ name: "receipt.png", mimeType: "image/png", buffer: PNG(`${merchant} PHP ${amount} ${day}`) });
  await expect(page.getByTestId("ocr-result")).toContainText(`PHP ${amount}`);
  await expect(page.getByLabel("Amount")).toHaveValue(amount.replace(/,/g, ""));
  await expect(page.getByLabel("Merchant")).toHaveValue(merchant);
  await page.getByLabel("What was it for").fill("Client lunch, P5 flow");
  await page.getByRole("button", { name: "Submit for approval" }).click();
  const heading = page.getByRole("heading", { name: new RegExp(`${merchant} · EXP-`) });
  await expect(heading).toBeVisible();
  const number = (await heading.textContent()).split(" · ").pop().trim();
  const claimId = page.url().split("/").pop();
  await expect(page.getByRole("heading", { name: "AI receipt check" })).toBeVisible();
  await expect(page.getByText(/Category: Meals and representation · confidence \d+%/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /Budget check/ })).toHaveCount(0); // the filer does not see budget positions (FIN-14)

  // EXP-04: each approver on the chain approves from their Approvals tab
  const fin = await apiAs(request, "usr_fin");
  for (let i = 0; i < 4; i++) {
    const c = (await fin.get(`/expenses/claims/${claimId}`)).body;
    if (c.approval.status !== "pending") break;
    const who = APPROVER[c.approval.steps[c.approval.current].role];
    expect(who, `approver for ${c.approval.steps[c.approval.current].role}`).toBeTruthy();
    await loginAs(page, request, who, "/expenses/approvals");
    const item = page.getByTestId("approval-item").filter({ hasText: number });
    await item.getByRole("button", { name: "Approve" }).click();
    // P21 H2: Approve is a Fuse Button: the item leaves once the ~6 s fuse ends and the decision is sent
    await expect(page.getByTestId("approval-item").filter({ hasText: number })).toHaveCount(0, { timeout: 15_000 });
    // approving waits out a ~6 s fuse: wait until the server has moved the chain on
    const step = `${c.approval.status}:${c.approval.current}`;
    await expect.poll(async () => { const a = (await fin.get(`/expenses/claims/${claimId}`)).body.approval; return `${a.status}:${a.current}`; }, { timeout: 20000 }).not.toBe(step);
  }

  // EXP-06: approved, posted (Dr expense account / Cr reimbursements payable) and queued for payroll
  await loginAs(page, request, "usr_qa", `/expenses/claims/${claimId}`);
  await expect(page.getByText(/^approved$/i).first()).toBeVisible();
  await expect(page.getByText("Queued for the next payroll. Accounting has been notified.")).toBeVisible();
  const claim = (await fin.get(`/expenses/claims/${claimId}`)).body;
  expect(claim.journal, "claim journal").toBeTruthy();
  expect(claim.payroll_input.status).toBe("pending");
  await loginAs(page, request, "usr_acct", "/finance/ledger");
  await checkJournal(page, number, `Expense ${number}`, "6300", "2330");

  // HR-03 / HR-04: an off-cycle run for this employee only (created through the API so the test can pick a free
  // slot), then computed, checked and submitted in the UI
  const hr = await apiAs(request, "usr_hr");
  const emp = await employeeOf(request, "usr_qa");
  const run = await offCycleRun(hr, emp);
  await loginAs(page, request, "usr_hr", `/hr/payroll/${run.id}`);
  await expect(page.getByRole("heading", { name: new RegExp(`${run.number} · `) })).toBeVisible();  // the period reads in words, e.g. Aug 2027
  await expect(page.getByText(/selected employees/)).toBeVisible();
  await page.getByRole("button", { name: "Compute", exact: true }).click();
  const inputs = page.locator("section", { has: page.getByRole("heading", { name: "Payroll inputs in this run" }) });
  await expect(inputs.getByText(new RegExp(`reimbursement · Expense ${number}`, "i"))).toBeVisible();
  await expect(page.getByText(/^Totals balance/)).toBeVisible();
  await page.getByRole("cell", { name: rx(emp.name) }).first().click();
  const slip = page.getByRole("dialog");
  await expect(slip.getByText(`Expense ${number}: Meals and representation`)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(slip).toBeHidden();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText(/^pending approval$/i).first()).toBeVisible();
  expect((await fin.get(`/expenses/claims/${claimId}`)).body.status).toBe("in_payroll");

  // finance (and the CEO above the limit) approve in Approvals
  for (let i = 0; i < 3; i++) {
    const r = (await fin.get(`/hr/payroll/runs/${run.id}`)).body;
    if (r.status !== "pending_approval") break;
    const a = (await fin.get(`/approvals/${r.approval_id}`)).body;
    await loginAs(page, request, APPROVER[a.steps[a.current].role], `/approvals/${r.approval_id}`);
    await expect(page.getByRole("heading", { name: new RegExp(`Payroll ${run.number}`) })).toBeVisible();
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByText(/^Approved: /)).toBeVisible();
    await page.waitForTimeout(7000);  // the decision is sent when the Approve button's fuse (P21 H2) burns out
  }

  // approved: the payroll journal is posted and balances; then HR marks it paid and the payment posts
  await loginAs(page, request, "usr_hr", `/hr/payroll/${run.id}`);
  await expect(page.getByText(/^approved$/i).first()).toBeVisible();
  await expect(page.getByText(/^Totals balance/)).toBeVisible();
  const books = page.locator("section", { has: page.getByRole("heading", { name: "General ledger" }) });
  await expect(books.getByRole("listitem")).toHaveCount(1);
  await page.getByRole("button", { name: "Mark paid" }).click();
  // P21 H2: Mark paid is a Slide Commit (slide the knob, or Enter on it); a click only nudges it
  await page.getByRole("dialog").getByRole("button", { name: "Mark paid" }).press("Enter");
  await expect(page.getByText(/^paid$/i).first()).toBeVisible();
  await expect(books.getByRole("listitem")).toHaveCount(2);
  const posted = (await fin.get(`/hr/payroll/runs/${run.id}`)).body;
  const entries = [];
  for (const j of posted.journals) {
    const je = (await fin.get(`/finance/journals/${j.id}`)).body;
    const dr = je.lines.reduce((s, l) => s + (l.debit_minor || 0), 0);
    expect(dr).toBe(je.lines.reduce((s, l) => s + (l.credit_minor || 0), 0));
    entries.push(je);
  }
  // the accrual clears reimbursements payable (Dr 2330) for everything the run reimbursed, this claim included
  const accrual = entries.find((je) => je.lines.some((l) => l.account === "2330"));
  expect(accrual.lines.find((l) => l.account === "2330").debit_minor).toBe(posted.totals.reimbursement_minor);
  expect(posted.totals.reimbursement_minor).toBeGreaterThanOrEqual(claim.amount_minor);
  await loginAs(page, request, "usr_acct", "/finance/ledger");
  await page.getByRole("tab", { name: "Trial balance" }).click();
  await expect(page.getByText("Debits equal credits.")).toBeVisible({ timeout: 20_000 });

  // the claim is reimbursed, and the employee sees it on their payslip (HR-08)
  await loginAs(page, request, "usr_qa", `/expenses/claims/${claimId}`);
  await expect(page.getByText(/^reimbursed$/i).first()).toBeVisible();
  await page.goto("/me/payslips");
  const cycle = run.cycle === 1 ? "1st to 15th" : run.cycle === 2 ? "16th to end" : "Monthly";
  // the list shows the period in words ("Aug 2027"); rows are a table on a desktop
  const inWords = new Date(`${run.period}-01T00:00:00Z`).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  await page.getByRole("row").filter({ hasText: inWords }).filter({ hasText: cycle }).first().click();
  const mine = page.getByRole("dialog");
  await expect(mine.getByText("Net pay", { exact: true })).toBeVisible();
  await expect(mine.getByText(`Expense ${number}: Meals and representation`)).toBeVisible();
});

// P5 exit, second half: commissions computed from the rules engine. A worked and a windfall deal close, finance computes
// the month's run, sees each treatment, submits; it is approved and posts Dr sales commissions / Cr commissions payable.
test("P5 KPI-04 SAL-12 commissions computed from the rules engine and posted", async ({ page, request }) => {
  test.setTimeout(120_000);
  const worked = await deal(request, "worked");
  const windfall = await deal(request, "windfall");
  const fin = await apiAs(request, "usr_fin");
  const draft = (await fin.get(`/kpi/commissions/runs?company_id=JBE-PH&period=${month()}&status=draft`)).body.items[0];

  await loginAs(page, request, "usr_fin", "/kpi/commissions");
  await expect(page.getByRole("heading", { name: "Commission runs" })).toBeVisible();
  if (draft) {
    // a leftover draft owns the month: open it and recompute so it takes the new deals
    await page.getByRole("cell", { name: draft.number }).click();
    await page.getByRole("button", { name: "Recompute" }).click();
    await expect(page.getByText("Recomputed from the current rules")).toBeVisible();
  } else {
    await page.getByRole("button", { name: "New run" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByLabel("Company").click();
    await page.getByRole("option", { name: "JB Elite Philippines (PHP)" }).click();
    await dlg.getByLabel("Month").click();
    await page.getByRole("option", { name: new Date().toLocaleDateString("en-PH", { month: "long", year: "numeric" }) }).click();
    await dlg.getByRole("button", { name: "Compute" }).click();
  }
  const heading = page.getByRole("heading", { name: /CR-PH-\d{4}-\d{4} · / });
  await expect(heading).toBeVisible();
  const number = (await heading.textContent()).split(" · ")[0].trim();
  const runId = page.url().split("/").pop();
  await expect(page.getByText(/% standard, windfall x /)).toBeVisible();

  // worked vs windfall treatment per deal, from commission_plan / commission_policy
  const rep = page.locator("section", { has: page.getByRole("link", { name: "Paolo Garcia" }) });
  const details = rep.locator("details");
  if (!(await details.evaluate((d) => d.open))) await rep.locator("details summary").click();
  await expect(rep.locator("li", { hasText: worked.number }).getByText(/Worked: \d/)).toBeVisible();
  await expect(rep.locator("li", { hasText: windfall.number }).getByText(/Windfall: .* x /)).toBeVisible();
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Sent for approval")).toBeVisible();

  // the preparer's own tier is skipped, so the CEO approves in Approvals
  for (let i = 0; i < 3; i++) {
    const r = (await fin.get(`/kpi/commissions/runs/${runId}`)).body;
    if (r.approval.status !== "pending") break;
    const role = r.approval.steps[r.approval.current].role;
    expect(role).not.toBe("finance_manager");
    await loginAs(page, request, APPROVER[role], `/approvals/${r.approval.id}`);
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByText(/^Approved: /)).toBeVisible();
    await page.waitForTimeout(7000);  // the decision is sent when the Approve button's fuse (P21 H2) burns out
  }

  // posted Dr 6120 sales commissions / Cr 2340 commissions payable, and queued for payroll
  await loginAs(page, request, "usr_fin", `/kpi/commissions/${runId}`);
  await expect(page.getByText(/Posted as JE-PH-\S+ on .*: Dr Sales commissions, Cr Commissions payable\./)).toBeVisible();
  const payroll = page.locator("section", { has: page.getByRole("heading", { name: "Payroll" }) });
  await expect(payroll.getByText(/Paolo Garcia/)).toBeVisible();
  await expect(payroll.getByText(/· pending$/i).first()).toBeVisible();
  await checkJournal(page, number, `Commissions ${month()} (${number})`, "6120", "2340");
});
