// Public website (website/, P8b). Runs against the static export, not the staff app.
//   E2E_SITE_URL (default http://localhost:3012), E2E_API_URL (default http://localhost:8011),
//   E2E_WEB_URL is the staff app and is only used for its portal link default.
// The inquiry endpoint caps 10 per IP per hour and 5 per email, so each test sends a unique
// X-Forwarded-For and uses unique names and emails.
const { test, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;
const { apiAs, uid, pick } = require("../support/helpers");

const SITE = process.env.E2E_SITE_URL || "http://localhost:3012";
const API = process.env.E2E_API_URL || "http://localhost:8011";
const PORTAL = process.env.NEXT_PUBLIC_PORTAL_URL || "http://localhost:3011/portal/login";

const PAGES = ["/", "/about", "/products", "/products/test-handlers", "/products/equipment",
  "/products/spare-parts", "/services", "/contact"];

const blocking = (r) => r.violations.filter((v) => ["serious", "critical"].includes(v.impact));
const describe = (vs) => vs.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0]?.target}`).join("\n");

// One unique client address per test keeps the per-IP cap out of the way on repeat runs.
async function freshClient(page) {
  const ip = `10.${Math.floor(Math.random() * 250) + 1}.${Math.floor(Math.random() * 250)}.${Math.floor(Math.random() * 250) + 1}`;
  await page.setExtraHTTPHeaders({ "X-Forwarded-For": ip });
}

test.describe("Public website (WEB-01, WEB-02)", () => {
  for (const path of PAGES) {
    test(`WEB-01/02 page ${path} renders with one h1, main nav, footer and portal link`, async ({ page }) => {
      await page.goto(SITE + path);
      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.locator("h1")).toBeVisible();
      await expect(page.getByRole("navigation", { name: "Main" })).toBeAttached();
      const footer = page.getByRole("contentinfo");
      await expect(footer).toBeVisible();
      await expect(footer.getByRole("link", { name: "Customer portal login" })).toHaveAttribute("href", PORTAL);
    });
  }

  test("WEB-01 unknown path shows the custom 404 with a way home", async ({ page }) => {
    const res = await page.goto(`${SITE}/no-such-page-${uid()}`);
    expect(res.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "Page not found", level: 1 })).toBeVisible();
    await page.getByRole("link", { name: "Back to home" }).click();
    await expect(page).toHaveURL(`${SITE}/`);
  });

  test("WEB-02 product pages link to the RFQ form with the product prefilled", async ({ page }) => {
    await page.goto(`${SITE}/products/equipment`);
    const link = page.getByRole("link", { name: /Request a quote for/ }).first();
    await link.click();
    await expect(page).toHaveURL(/\/contact\?type=rfq&product=/);
    await expect(page.getByRole("tab", { name: "Request a quote" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByLabel("Part or product 1")).not.toHaveValue("");
  });
});

test.describe("Customer portal link (WEB-05)", () => {
  test("WEB-05 header Customer portal button points to the portal login", async ({ page }) => {
    await page.goto(SITE + "/");
    await expect(page.getByRole("banner").getByRole("link", { name: "Customer portal" })).toHaveAttribute("href", PORTAL);
  });
});

test.describe("Contact and RFQ form (WEB-05)", () => {
  test("WEB-05 contact submit shows the success message", async ({ page }) => {
    await freshClient(page);
    const name = `Web Contact ${uid()}`;
    await page.goto(`${SITE}/contact`);
    await page.getByLabel("Full name").fill(name);
    await page.getByLabel("Work email").fill(`web.contact.${uid()}@example.com`);
    await page.getByLabel("How can we help?").fill("E2E: please call back about handler service.");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByRole("status")).toContainText(/.+/, { timeout: 15_000 });
    await expect(page.getByLabel("Full name")).toHaveValue("");
  });

  test("WEB-05 RFQ with two items shows success and the lead is in the staff queue", async ({ page, request }) => {
    await freshClient(page);
    const name = `Web RFQ ${uid()}`;
    const email = `web.rfq.${uid()}@example.com`;
    await page.goto(`${SITE}/contact?type=rfq`);
    await page.getByLabel("Full name").fill(name);
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Company").fill("E2E Test Co");
    await pick(page, page.getByLabel("Country"), "PH");
    await page.getByLabel("Part or product 1").fill("E2E handler kit A");
    await page.getByLabel("Quantity").first().fill("3");
    await page.getByRole("button", { name: "Add another part" }).click();
    await page.getByLabel("Part or product 2").fill("E2E contact set B");
    await page.getByLabel("Quantity").nth(1).fill("12");
    await page.getByRole("button", { name: "Send quote request" }).click();
    await expect(page.getByRole("status")).toContainText(/.+/, { timeout: 15_000 });

    const staff = await apiAs(request, "usr_salesmgr");
    await expect
      .poll(async () => {
        const r = await staff.get(`/marketing/leads?status=all&q=${encodeURIComponent(name)}`);
        return (r.body.items ?? []).find((l) => l.name === name || l.email === email);
      }, { timeout: 15_000 })
      .toBeTruthy();
  });

  test("WEB-05 RFQ with only a message (untouched part row) sends", async ({ page }) => {
    await freshClient(page);
    await page.goto(`${SITE}/contact?type=rfq`);
    await page.getByLabel("Full name").fill(`Web RFQ Msg ${uid()}`);
    await page.getByLabel("Work email").fill(`web.rfqmsg.${uid()}@example.com`);
    await page.locator("#f-message").fill("E2E: we need a quote for a contactor set, part number unknown.");
    await page.getByRole("button", { name: "Send quote request" }).click();
    await expect(page.getByText("Enter the part number or product name.")).toHaveCount(0);
    await expect(page.getByRole("status")).toContainText(/.+/, { timeout: 15_000 });
  });

  test("WEB-05 honeypot field is hidden from people and screen readers", async ({ page }) => {
    await page.goto(`${SITE}/contact`);
    const honeypot = page.locator("input[name='website']");
    await expect(honeypot).toHaveCount(1);
    await expect(honeypot).toHaveAttribute("tabindex", "-1");
    await expect(honeypot).toHaveAttribute("autocomplete", "off");
    const hidden = await honeypot.evaluate((el) => {
      const r = el.getBoundingClientRect();
      return el.closest("[aria-hidden='true']") !== null && (r.right <= 0 || r.width <= 1);
    });
    expect(hidden).toBeTruthy();
  });

  test("WEB-05 client validation blocks an empty contact form and names the problem", async ({ page }) => {
    await page.goto(`${SITE}/contact`);
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByText("Enter your name")).toBeVisible();
    await expect(page.getByLabel("Full name")).toHaveAttribute("aria-invalid", "true");
  });

  test("WEB-01 QA P8b mobile menu closes on Escape and returns focus to the Menu button", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${SITE}/`);
    const toggle = page.getByRole("button", { name: "Menu" });
    await toggle.click();
    await expect(page.getByRole("button", { name: "Close" })).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(toggle).toBeFocused();
  });

  test("WEB-01 QA P8b placeholder contact facts stay out of the structured data", async ({ page }) => {
    await page.goto(`${SITE}/`);
    const ld = JSON.parse(await page.locator('script[type="application/ld+json"]').first().textContent());
    expect(ld.areaServed).toBeUndefined();
    expect(ld.address).toBeUndefined();
    expect(ld.name).toBeTruthy();
  });
});

test.describe("Accessibility (axe, serious/critical) (WEB-01)", () => {
  for (const path of [...PAGES, "/contact?type=rfq"]) {
    test(`axe page ${path}`, async ({ page }) => {
      await page.goto(SITE + path);
      await page.waitForLoadState("networkidle");
      const v = blocking(await new AxeBuilder({ page }).analyze());
      expect(v, describe(v)).toEqual([]);
    });
  }
});
