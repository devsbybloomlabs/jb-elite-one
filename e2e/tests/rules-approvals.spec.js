const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("EXP-08 authority matrix and PLT-07 audit", () => {
  test("editing a tier bumps the version and lands in the audit trail", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const rule = (await admin.get("/admin/rules/authority_matrix")).body;
    const reason = `e2e tier change ${uid()}`;
    try {
      await loginAs(page, request, "usr_admin", "/admin/rules/authority_matrix");
      await expect(page.getByText("PLACEHOLDER")).toBeVisible();
      const firstLimit = page.getByLabel("Up to (PHP)").first();
      await firstLimit.fill("12000");
      // PLT-07: no reason, no save
      await page.getByRole("button", { name: "Save", exact: true }).click();
      await expect(page.getByText("Add a reason for the change. It goes in the audit trail.")).toBeVisible();
      expect((await admin.get("/admin/rules/authority_matrix")).body.version).toBe(rule.version);
      await page.getByLabel("Reason for change (goes in the audit trail)").fill(reason);
      await page.getByRole("button", { name: "Save", exact: true }).click();
      await expect(page.getByText("Authority matrix saved")).toBeVisible();
      const after = (await admin.get("/admin/rules/authority_matrix")).body;
      expect(after.version).toBe(rule.version + 1);
      expect(after.value.expense[0].up_to).toBe(12000);

      await page.goto("/admin/audit");
      await page.getByLabel("Action starts with").fill("rule.");
      await page.getByRole("button", { name: "Filter" }).click();
      await expect(page.getByRole("cell", { name: reason })).toBeVisible();
    } finally {
      await admin.put("/admin/rules/authority_matrix", { value: rule.value, reason: "e2e restore" });
    }
  });

  test("two-step expense approval through the UI", async ({ page, request, browser }) => {
    const qa = await apiAs(request, "usr_qa");
    const title = `E2E dinner ${uid()}`;
    const created = await qa.post("/approvals", { doc_type: "expense", title, amount_minor: 2_500_000, reason: "client visit" });
    expect(created.body.steps.map((s) => s.role)).toEqual(["sales_manager", "finance_manager"]);

    await loginAs(page, request, "usr_salesmgr", "/approvals");
    await page.getByLabel("Search approvals").fill(title);  // the dev DB piles up hundreds of approvals
    await page.getByRole("cell", { name: title }).click();
    await page.getByRole("button", { name: "Approve" }).click();
    // a decision waits a few seconds while the Approve button's fuse burns (P21 H2) before it is sent
    await expect(page.getByText(`Approved: ${title}`)).toBeVisible();
    await expect.poll(async () => (await qa.get(`/approvals/${created.body.id}`)).body.steps[0].status, { timeout: 20_000 }).toBe("approved");

    const fin = await (await browser.newContext()).newPage(); // separate session for the second approver
    await loginAs(fin, request, "usr_fin", `/approvals/${created.body.id}`);
    await fin.getByRole("button", { name: "Reject" }).click();
    await expect(fin.getByText(/Say why you are rejecting/)).toBeVisible();
    await fin.getByLabel("Comment (required to reject)").fill("Looks fine");
    await fin.getByRole("button", { name: "Approve" }).click();
    await expect.poll(async () => (await qa.get(`/approvals/${created.body.id}`)).body.status, { timeout: 20_000 }).toBe("approved");
    await fin.context().close();
  });

  test("requester can't approve their own request", async ({ request }) => {
    const mgr = await apiAs(request, "usr_salesmgr");
    const a = await mgr.post("/approvals", { doc_type: "discount", title: "Own discount", pct: 3 });
    expect((await mgr.post(`/approvals/${a.body.id}/decide`, { approve: true })).status).toBe(403);
  });
});
