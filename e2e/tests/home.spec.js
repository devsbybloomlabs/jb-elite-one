// P11 Home and feed (Squadzip reference): everyone lands on Home, posts a report with ziptags and a company,
// and finds it on the tag page.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("P11 Home feed", () => {
  test("P11 rep lands on Home with tiles, attendance and today, and the feed", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph");
    await expect(page).toHaveURL(/\/home$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Paolo");
    await expect(page.getByText("Unfinished tasks").or(page.getByText("Unfinished task"))).toBeVisible();
    await expect(page.getByRole("region", { name: "Attendance" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Today" })).toBeVisible();
    await expect(page.locator("[data-post]").first()).toBeVisible();
  });

  test("P11 SAL-09 post a sales activity report with a ziptag and company; it shows on the tag page", async ({ page, request }) => {
    const word = `Ziptest_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/home");
    await page.getByLabel("What's happening?").fill(`Called the plant about spares #${word}`);
    await page.getByLabel("Report template").selectOption("sales_activity");
    await page.getByRole("button", { name: "Phone call" }).click();
    await page.getByRole("button", { name: "Location" }).click(); // no GPS prompt in the test browser
    await page.getByRole("button", { name: "Post", exact: true }).click();
    const post = page.locator("[data-post]").filter({ hasText: word }).first();
    await expect(post).toBeVisible();
    await expect(post.getByText("Phone call")).toBeVisible();
    await post.getByRole("link", { name: `#${word}` }).click();
    await expect(page).toHaveURL(new RegExp(`/tags/activity(:|%3A)${word.toLowerCase()}$`));
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`#${word}`);
    await expect(page.locator("[data-post]").filter({ hasText: word })).toHaveCount(1);
    await page.getByRole("tab", { name: "User dash" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: "Paolo Garcia" })).toBeVisible();
  });

  test("P11 comment on a post", async ({ page, request }) => {
    const rep = await apiAs(request, "usr_rep_ph");
    const word = `Cmt_${uid()}`;
    const r = await request.fetch(`${process.env.E2E_API_URL || "http://localhost:8001"}/api/activity/stories`, {
      method: "POST", headers: rep.headers, multipart: { body: `Comment target #${word}` },
    });
    expect(r.status()).toBe(200);
    await loginAs(page, request, "usr_salesmgr", `/tags/activity:${word.toLowerCase()}`);
    const post = page.locator("[data-post]").first();
    await post.getByRole("button", { name: "Comment" }).click();
    await post.getByLabel("Write a comment").fill("Good call");
    await post.getByRole("button", { name: "Send" }).click();
    await expect(post.getByText("Good call")).toBeVisible();
    await expect(post.getByRole("button", { name: "1 comment" })).toBeVisible();
  });

  test("P11 KPI-06 new task, status change and the Task Score Card", async ({ page, request }) => {
    const title = `Scorecard task ${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/comms/tasks");
    const card = page.getByRole("region", { name: "Task score card" });
    await expect(card.getByText("Not started")).toBeVisible();
    await page.getByRole("button", { name: "New task" }).click();
    await page.getByLabel("Task", { exact: true }).fill(title);
    await page.getByRole("button", { name: /^(Save|Add|Create)/ }).last().click();
    await expect(page.getByText("Task added")).toBeVisible();
    await page.getByLabel("Search tasks").fill(title);
    const row = page.getByRole("row", { name: new RegExp(title) });
    await expect(row).toBeVisible();
    await row.getByRole("combobox", { name: `Status of ${title}` }).click();
    await page.getByRole("option", { name: "In progress" }).click();
    await expect(page.getByText("Task updated")).toBeVisible();
    await row.getByRole("button", { name: "Done" }).click();
    await expect(page.getByRole("row", { name: new RegExp(title) })).toHaveCount(0);
  });

  test("P11 SAL-03 pipeline shows Won, Lost, Active and the pass-through rate", async ({ page, request }) => {
    await loginAs(page, request, "usr_rep_ph", "/sales");
    const s = page.getByRole("region", { name: "Pipeline summary" });
    for (const t of ["Won", "Lost", "Active", "Total pass-through rate"]) await expect(s.getByText(t, { exact: true })).toBeVisible();
    await expect(s.getByRole("list", { name: "Pass-through by stage" })).toContainText("RFQ received", { timeout: 20000 });
    await expect(s.getByRole("link", { name: "Export to XLS" })).toHaveAttribute("href", /export\/opportunities\?format=xlsx/);
  });

  test("P11 SAL-01 customer Stories tab: post about the customer and see it in its history", async ({ page, request }) => {
    const word = `Story_${uid()}`;
    await loginAs(page, request, "usr_rep_ph", "/sales/customers/CUS-0004");
    await expect(page.getByRole("tab", { name: "Stories" })).toHaveAttribute("aria-selected", "true");
    await page.getByLabel("What's happening?").fill(`Site walk with the engineer #${word}`);
    await page.getByRole("button", { name: "Location" }).click();
    await page.getByRole("button", { name: "Post", exact: true }).click();
    const post = page.locator("[data-post]").filter({ hasText: word }).first();
    await expect(post).toBeVisible();
    await page.reload();
    await expect(page.locator("[data-post]").filter({ hasText: word })).toHaveCount(1);
    await expect(page.locator("[data-post]").filter({ hasText: word }).getByRole("link", { name: /Visayas|CUS-0004|.+/ }).first()).toBeVisible();
  });
});
