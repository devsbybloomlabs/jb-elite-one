// The sidebar remembers each module's last sub-page. JB AI's review queue lives at /ai/reviews, outside /assistant, and once
// was saved as "/assistant/s" (a page-not-found). A bad or retired saved path must never break a module link.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

test("JB AI opens the assistant after a visit to the review queue and with an old bad saved path", async ({ page, request }) => {
  await page.addInitScript(() => localStorage.setItem("jb_nav_last", JSON.stringify({ ai: "/assistant/s" })));
  await loginAs(page, request, "usr_ceo", "/ai/reviews");
  await expect(page.getByText("Page not found")).toHaveCount(0);
  const nav = page.getByRole("navigation", { name: "Modules" });
  const overview = nav.getByRole("button", { name: "Overview" });
  if ((await overview.getAttribute("aria-expanded")) !== "true") await overview.click();
  const link = nav.getByRole("link", { name: "JB AI" });
  await expect(link).not.toHaveAttribute("href", "/assistant/s");
  await page.goto("/assistant/s");
  await expect(page).toHaveURL(/\/assistant$/);
  await expect(page.getByText("Page not found")).toHaveCount(0);
});
