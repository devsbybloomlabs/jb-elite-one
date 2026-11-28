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

    await loginAs(page, request, "usr_salesmgr", "/ai/reviews");
    const card = page.locator(".card", { hasText: summary });
    await expect(card).toContainText("below");
    await card.getByRole("button", { name: "Approve" }).click();
    await expect(card).toHaveCount(0);
  });

  test("always-human actions are locked in the automation editor", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/rules/automation_matrix");
    await expect(page.getByRole("combobox", { name: "Payment mode" })).toBeDisabled();
    await expect(page.getByRole("combobox", { name: "Routine reminders mode" })).toBeEnabled();
  });
});
