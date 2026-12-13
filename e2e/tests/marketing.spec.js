// P8a marketing through the UI: Bloom Engage campaigns (MKT-01) and Bloom Connect inbound (MKT-02) open inside JB Elite
// (MKT-03) with "Powered by Bloom DevLabs" (PLT-11); a simulated lead is converted into Sales (MKT-04); credits and the
// lifetime licence (MKT-05, MKT-06). Each run makes its own demo lead (unique name and email domain).
const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { apiAs, loginAs, settle } = require("../support/helpers");

const MGR = "usr_salesmgr";
const blocking = (r) => r.violations.filter((v) => ["serious", "critical"].includes(v.impact));
const describe = (vs) => vs.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0]?.target}`).join("\n");

test.describe("P8a marketing (Bloom Engage, Bloom Connect)", () => {
  test("MKT-01 MKT-03 PLT-11 campaigns tab embeds Bloom Engage with stats and Powered by Bloom DevLabs", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/marketing");
    await expect(page.getByRole("heading", { name: "Campaigns", exact: true })).toBeVisible();
    const engage = page.getByRole("region", { name: "Bloom Engage campaigns" });
    await expect(engage).toBeVisible();
    await expect(engage.getByText("Powered by Bloom DevLabs")).toBeVisible();
    await expect(engage.locator('iframe[title="Bloom Engage campaigns"]')).toBeAttached();
    await expect(engage.getByRole("link", { name: "Open in new tab" })).toHaveAttribute("href", /bybloomlabs\.com/);
    await expect(page.getByRole("cell", { name: "LinkedIn: PH test engineering managers" })).toBeVisible();
    await expect(page.getByRole("cell", { name: "LinkedIn", exact: true }).first()).toBeVisible();
  });

  test("MKT-02 MKT-03 PLT-11 inbound tab embeds Bloom Connect and lists recent inbound", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/marketing");
    await page.getByRole("navigation", { name: "Section" }).getByRole("link", { name: "Inbound" }).click();
    await expect(page.getByRole("heading", { name: "Inbound", exact: true })).toBeVisible();
    const connect = page.getByRole("region", { name: "Bloom Connect inbox" });
    await expect(connect.getByText("Powered by Bloom DevLabs")).toBeVisible();
    // SALES-14: a product that refuses to be framed (CSP frame-ancestors) shows the error state at once instead of a blank frame
    await expect(connect.locator('iframe[title="Bloom Connect inbox"]').or(connect.getByRole("alert"))).toBeAttached();
    await expect(page.getByRole("heading", { name: "Recent inbound" })).toBeVisible();
  });

  test("MKT-04 simulate a lead, convert it, and the customer exists in Sales", async ({ page, request }) => {
    const api = await apiAs(request, MGR);
    await loginAs(page, request, MGR, "/marketing/leads");
    await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();
    const [resp] = await Promise.all([
      page.waitForResponse((r) => r.url().includes("/marketing/mock/event") && r.request().method() === "POST"),
      page.getByRole("button", { name: "Simulate lead" }).click(),
    ]);
    const sim = await resp.json();
    expect(sim.queued, JSON.stringify(sim)).toBe(true);
    const lead = (await api.get(`/marketing/leads/${sim.lead_id}`)).body;
    await expect(page.getByText("New lead added to the queue")).toBeVisible();
    await page.getByLabel("Search leads").fill(lead.name);
    await expect(page.getByText(lead.name, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: `Convert ${lead.name}` }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByLabel("Customer name")).toHaveValue(lead.company);
    await dialog.getByRole("button", { name: "Convert to customer" }).click();
    await expect(page.getByText(new RegExp(`added to Sales as CUS-`))).toBeVisible();
    const after = (await api.get(`/marketing/leads/${sim.lead_id}`)).body;
    expect(after.status).toBe("converted");
    // the queue no longer offers it; the converted filter links to the customer
    await page.getByRole("button", { name: /^Converted/ }).click();
    await page.getByRole("link", { name: lead.company }).first().click();
    await expect(page).toHaveURL(new RegExp(`/sales/customers/${after.customer_code}$`));
    await expect(page.getByRole("heading", { name: lead.company })).toBeVisible();
    await page.getByRole("tab", { name: /^Contacts/ }).click();
    await expect(page.getByText(lead.email).first()).toBeVisible();
  });

  test("MKT-05 MKT-06 PLT-11 credits and licence panel", async ({ page, request }) => {
    await loginAs(page, request, MGR, "/marketing/credits");
    await expect(page.getByRole("heading", { name: "Credits & licence" })).toBeVisible();
    for (const t of ["Credits left", "Used this month", "Projected run-out", "Reload pack"]) {
      await expect(page.getByText(t, { exact: true })).toBeVisible();
    }
    await expect(page.getByText(/PHP\s25,000\.00/).first()).toBeVisible();
    await expect(page.getByText(/Lifetime licence:/)).toBeVisible();
    await expect(page.getByText(/licensed to JB Elite for life/)).toBeVisible();
    await expect(page.getByRole("main").getByText("Powered by Bloom DevLabs")).toBeVisible();
  });

  test("MKT-04 CEO has full marketing access", async ({ page, request }) => {
    await loginAs(page, request, "usr_ceo", "/marketing/leads");
    await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();
    await settle(page);
    await expect(page.getByRole("button", { name: "Simulate lead" })).toBeVisible();
  });

  test("MKT-03 marketing pages pass axe (serious/critical)", async ({ page, request }) => {
    test.setTimeout(90_000); // four pages, two with a cross-origin Bloom iframe that never goes network-idle locally
    await loginAs(page, request, MGR, "/marketing");
    for (const p of ["/marketing", "/marketing/inbound", "/marketing/leads", "/marketing/credits"]) {
      await page.goto(p);
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
      await expect(page.getByText("Loading…")).toHaveCount(0);
      await page.waitForTimeout(1200);  // let the shell's fade-in finish, or axe reads half-faded text
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, `${p}\n${describe(v)}`).toEqual([]);
    }
  });

  test("@mobile MKT-03 marketing fits a 390px phone", async ({ page, request }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    for (const p of ["/marketing", "/marketing/leads", "/marketing/credits"]) {
      await loginAs(page, request, MGR, p);
      await settle(page);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, p).toBeLessThanOrEqual(1);
    }
    await expect(page.getByText("Credits left", { exact: true })).toBeVisible();
    await expect(page.getByRole("main").getByText("Powered by Bloom DevLabs")).toBeVisible();
  });
});
