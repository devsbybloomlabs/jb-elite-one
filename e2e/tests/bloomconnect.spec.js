// BloomConnect: its own page (/connect), opened from Spotlight > Inbound, not a sidebar entry. Deal Room opens on its own
// pages even when an old visit left the retired Deal Room Connect tab as the remembered sub-tab.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test("Deal Room opens the Deal Room, BloomConnect is reached from Spotlight", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("jb_nav_last", JSON.stringify({ sales: "/sales/connect" })));
  await loginAs(page, request, "usr_salesmgr", "/home");
  const nav = page.getByRole("navigation", { name: "Modules" });
  const sales = nav.getByRole("button", { name: "Sales" });
  if ((await sales.getAttribute("aria-expanded")) !== "true") await sales.click();
  await expect(nav.getByRole("link", { name: "Spotlight" })).toBeVisible();
  await expect(nav.getByRole("link", { name: /BloomConnect/ })).toHaveCount(0);
  await nav.getByRole("link", { name: "Deal Room" }).click();
  await expect(page).toHaveURL(/\/sales$/);
  await page.goto("/marketing/inbound");
  await page.getByTestId("inbound-open-connect").click();
  await expect(page).toHaveURL(/\/connect$/);
  await expect(page.getByRole("heading", { level: 1, name: "BloomConnect" })).toBeVisible();
  await expect(page.getByText("Deals live in the Pipeline")).toHaveCount(0);
  await page.goto("/sales/connect/chats/ct_1");
  await expect(page).toHaveURL(/\/connect\/chats\/ct_1$/);
});
