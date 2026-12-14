// BloomConnect: its own page in the Sales group, old Deal Room links forward to it, the embed says why it can't show.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test("BloomConnect sidebar entry opens its own page; /sales/connect forwards", async ({ page, request }) => {
  await loginAs(page, request, "usr_salesmgr", "/sales");
  const link = page.getByRole("link", { name: /^BloomConnect/ }).first();
  await expect(link).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Section" }).getByRole("link", { name: "Connect", exact: true })).toHaveCount(0);
  await link.click();
  await expect(page).toHaveURL(/\/connect\/chats$/);
  await expect(page.getByRole("heading", { level: 1, name: "BloomConnect" })).toBeVisible();
  await page.goto("/sales/connect/contacts");
  await expect(page).toHaveURL(/\/connect\/contacts$/);
  await expect(page.getByRole("region", { name: "BloomConnect contacts" })).toBeVisible();
});
