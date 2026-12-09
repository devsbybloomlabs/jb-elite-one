const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("AI-07 / AI-08 / AI-09 AI gateway", () => {
  test("confident routine action runs alone; payment always needs a person", async ({ request }) => {
    const admin = await apiAs(request, "usr_admin");
    expect((await admin.post("/ai/decide", { action: "send_reminder", confidence: 0.97 })).body.outcome).toBe("auto");
    expect((await admin.post("/ai/decide", { action: "payment", confidence: 1 })).body.outcome).toBe("review");
  });

  test("low-confidence item reaches the named reviewer and can be approved", async ({ page, request }) => {
    const admin = await apiAs(request, "usr_admin");
    const summary = `Unclear RFQ email ${uid()}`;
    const r = await admin.post("/ai/decide", { action: "categorize_message", confidence: 0.3, summary, proposed: { category: "rfq" } });
    expect(r.body.assigned_to).toBe("usr_salesmgr");

    // the queue shows what the AI wants to do, not the free-text summary, so open this item by its link
    await loginAs(page, request, "usr_salesmgr", `/ai/reviews/${r.body.review_id}`);
    const detail = page.getByRole("region").filter({ hasText: "AI confidence" });
    await expect(detail).toContainText("acts alone at");
    await detail.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByText("Approved", { exact: true }).first()).toBeVisible();
    await expect.poll(async () => (await admin.get(`/ai/reviews/${r.body.review_id}`)).body.status).toBe("approved");
  });

  test("always-human actions are locked in the automation editor", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/rules/automation_matrix");
    await expect(page.getByRole("combobox", { name: "Payment mode" })).toBeDisabled();
    await expect(page.getByRole("combobox", { name: "Routine reminders mode" })).toBeEnabled();
  });
});
