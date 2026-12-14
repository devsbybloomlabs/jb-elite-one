// The interactive tour (lib/tour.jsx) walks every stop for a role and ends on Home, with no stop skipped by mistake.
// Stops: the clock points at the Home clock card (the top-bar button hides while it is in view); Today sits above
// Who's in so the side column never hides it; Help points at the sidebar's Help Desk on a desktop, the Me sheet on a phone.
const { test, expect } = require("@playwright/test");
const { loginAs } = require("../support/helpers");

const RUNS = [
  ["usr_admin", 1440, 900, ["Your modules", "Find anything fast", "Share what you did", "Who is in today", "Clock in and out", "Meet JB AI",
    "Every number explains itself", "Notifications", "Your Me sheet", "Your day, in order", "Sign-off Desk", "Command Deck: Simplified or Full",
    "Treasury: BIR tax forms", "Control Room: Integrations", "Help Desk is one tap away"]],
  ["usr_rep_ph", 390, 844, ["Your modules", "Share what you did", "Clock in and out", "Meet JB AI", "Every number explains itself", "Notifications",
    "Your Me sheet", "Your day, in order", "Help Desk is one tap away"]],
];

for (const [uid, w, h, titles] of RUNS) {
  test(`tour walks every stop for ${uid} at ${w}px`, async ({ page, request }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width: w, height: h });
    await page.addInitScript(() => localStorage.setItem("jb_effects", "off"));
    await loginAs(page, request, uid, "/home");
    await page.locator('[data-tour="account"]:visible').first().click();
    await page.getByRole("button", { name: "Take the tour" }).click();
    const seen = [];
    for (let i = 0; i < titles.length; i++) {
      const dlg = page.locator('[role="dialog"][aria-label^="Tour step"]');
      await expect(dlg).toHaveAttribute("aria-label", new RegExp(`^Tour step ${i + 1} of ${titles.length}: `), { timeout: 10_000 });
      seen.push((await dlg.getAttribute("aria-label")).replace(/^Tour step \d+ of \d+: /, ""));
      await dlg.getByRole("button", { name: i === titles.length - 1 ? "Finish" : /^Next/ }).click();
    }
    expect(seen).toEqual(titles);
    await expect(page).toHaveURL(/\/home$/);
    await expect(page.getByText("Page not found")).toHaveCount(0);
  });
}
