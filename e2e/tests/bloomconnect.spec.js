// BloomConnect: its own page in the Sales group, old Deal Room links forward to it, the embed says why it can't show.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test("BloomConnect sidebar entry opens its own page; /sales/connect forwards", async ({ page, request }) => {
  await loginAs(page, request, "usr_salesmgr", "/sales");
  const link = page.getByRole("link", { name: /^BloomConnect/ }).first();
  await expect(link).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Section" }).getByRole("link", { name: "Connect", exact: true })).toHaveCount(0);
  await link.click();
  await expect(page).toHaveURL(/\/connect$/);
  // the title, then the embed: no section tabs or notes
  await expect(page.getByRole("heading", { level: 1, name: "BloomConnect" })).toBeVisible();
  await expect(page.getByText("Deals live in the Pipeline")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "BloomConnect", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Chats", exact: true })).toHaveCount(0);
  await page.goto("/sales/connect/chats/ct_1");
  await expect(page).toHaveURL(/\/connect\/chats\/ct_1$/);
  await expect(page.getByRole("region", { name: "BloomConnect", exact: true })).toBeVisible();
});
