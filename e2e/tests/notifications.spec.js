const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("PLT-06 notifications", () => {
  test("urgent announcement reaches staff, shows in the bell, marks read", async ({ page, request, browser }) => {
    const qa = await apiAs(request, "usr_qa");
    await qa.post("/notifications/read-all");
    const title = `Maintenance tonight ${uid()}`;

    await loginAs(page, request, "usr_admin", "/admin/broadcast");
    await page.getByLabel("Tier").click();
    await page.getByRole("option", { name: "Urgent" }).click();
    await page.getByLabel("Title").fill(title);
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText(/Sent to \d+ people/)).toBeVisible();

    const staff = await (await browser.newContext()).newPage();
    await loginAs(staff, request, "usr_qa");
    const bell = staff.getByRole("button", { name: /Notifications, \d+ unread/ });
    await expect(bell).toBeVisible();
    await bell.click();
    const item = staff.getByRole("button", { name: new RegExp(title) });
    await expect(item).toContainText(/urgent/i);
    await item.click();
    await expect.poll(async () => (await qa.get("/notifications/unread-count")).body.total).toBe(0);
    await staff.context().close();
  });

  test("Escape closes the notification menu", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin");
    await page.getByRole("button", { name: /^Notifications/ }).click();
    await expect(page.getByText("Mark all read")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByText("Mark all read")).toBeHidden();
  });
});
