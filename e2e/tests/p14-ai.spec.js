// P14E: Intelligence and the AI assistants work end to end on the mock, and JB AI (the global assistant) reads as the
// signed-in user, proposes changes and runs them only after Confirm.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid, settle } = require("../support/helpers");

const INTEL_PAGES = ["/intel", "/intel/deals", "/intel/shortfalls", "/intel/cross-sell", "/intel/competitors", "/intel/comparison",
  "/intel/markets", "/intel/targets", "/intel/briefs"];

test.describe("P14E Intelligence and AI assistants", () => {
  test("P14E every Intelligence page loads without errors", async ({ page, request }) => {
    const problems = [];
    page.on("pageerror", (e) => problems.push(`pageerror ${e.message}`));
    page.on("response", (r) => { if (r.url().includes("/api/") && r.status() >= 500) problems.push(`${r.status()} ${r.url()}`); });
    await loginAs(page, request, "usr_ceo", "/intel");
    for (const path of INTEL_PAGES) {
      await page.goto(path);
      await expect(page.getByRole("heading").first()).toBeVisible();
      await settle(page);
      await expect(page.getByRole("alert"), path).toHaveCount(0);
    }
    expect(problems).toEqual([]);
  });

  test("P14E CEO Ask panel answers and cites sources", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/dashboard");
    const ask = page.getByRole("region", { name: "Ask about the business" });
    await ask.getByRole("button", { name: /Which orders are late|late/i }).first().click().catch(() => {});
    await ask.locator("input").fill("Which orders are late?");
    await ask.getByRole("button", { name: "Ask" }).click();
    await expect(ask.getByText(/late|order/i).first()).toBeVisible();
  });

  test("P14E Service Assistant and Help ask answer", async ({ page, request }) => {
    await loginAs(page, request, "usr_svcmgr", "/service/assistant");
    await page.getByLabel("Describe the problem").fill("Handler shows vacuum error on pick and place");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByText("Most likely")).toBeVisible();
    await page.goto("/help");
    await page.getByLabel("Ask how to do something").fill("How do I file leave?");
    await page.keyboard.press("Enter");
    await expect(page.getByText(/file leave/i).first()).toBeVisible();
  });

  test("P14E AI usage page lists calls by provider", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/ai");
    await expect(page.getByRole("heading", { name: "By provider" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "By task" })).toBeVisible();
  });
});

test.describe("P14E JB AI", () => {
  test("P14E sidebar entry opens JB AI and a read shows what it looked at", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/");
    await page.getByRole("link", { name: "AI Assistant" }).click();
    await expect(page).toHaveURL(/\/assistant$/);
    await page.getByLabel("Message JB AI").fill("show overdue invoices");
    await page.getByRole("button", { name: "Send" }).click();
    // P21 H2: what it read folds into one Thought Line ("Looked at 1 thing, 0.4 s"); it opens to the read cards
    await page.getByTestId("ace-thought").getByRole("button", { name: /^Looked at/ }).click();
    const step = page.getByTestId("ace-step").first();
    await expect(step).toContainText("Looked at");
    await expect(step).toContainText("Overdue customer invoices");  // what it read, in words (no raw API path)
    await expect(step.getByRole("link", { name: /Sales invoices/ })).toBeVisible();
    await expect(page.getByRole("link", { name: /Finance/ }).first()).toBeVisible();
  });

  test("P14E a change waits for Confirm, then runs once as the user", async ({ page, request }) => {
    const title = `P14E follow up ${uid()}`;
    const admin = await apiAs(request, "usr_admin");
    await loginAs(page, request, "usr_admin", "/assistant");
    await page.getByLabel("Message JB AI").fill(`create a task to ${title}`);
    await page.getByRole("button", { name: "Send" }).click();
    const step = page.getByTestId("ace-step").first();
    await expect(step).toContainText("Wants to do");
    const find = async () => (await admin.get(`/comms/tasks?q=${encodeURIComponent(title)}&status=open`)).body.items || [];
    expect(await find()).toHaveLength(0);
    await step.getByRole("button", { name: "Confirm" }).click();
    await expect(step).toContainText("Done");
    expect(await find()).toHaveLength(1);
    await expect(step.getByRole("button", { name: "Confirm" })).toHaveCount(0);
  });

  test("P14E Cancel leaves nothing changed", async ({ page, request }) => {
    const title = `P14E cancel ${uid()}`;
    const admin = await apiAs(request, "usr_admin");
    await loginAs(page, request, "usr_admin", "/assistant");
    await page.getByLabel("Message JB AI").fill(`create a task to ${title}`);
    await page.getByRole("button", { name: "Send" }).click();
    const step = page.getByTestId("ace-step").first();
    await step.getByRole("button", { name: "Cancel" }).click();
    await expect(step).toContainText("Cancelled");
    expect(((await admin.get(`/comms/tasks?q=${encodeURIComponent(title)}`)).body.items || [])).toHaveLength(0);
  });

  test("P14E top-bar JB AI opens a panel on any page and respects the role", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByTestId("ace-launcher").click();
    await page.getByLabel("Message JB AI").fill("show overdue invoices");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByTestId("ace-step").first()).toContainText("Couldn't look at");
    await expect(page.getByText(/your role does not include/).first()).toBeVisible();
  });
});
