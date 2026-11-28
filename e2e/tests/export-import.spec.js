const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test.describe("PLT-12 export and PLT-10 import", () => {
  test("users and audit tables export CSV and Excel", async ({ page, request }) => {
    await loginAs(page, request, "usr_admin", "/admin/users");
    const csvHref = await page.getByRole("link", { name: "CSV" }).getAttribute("href");
    const csv = await request.get(csvHref);
    expect(csv.ok()).toBeTruthy();
    expect(await csv.text()).toContain("admin@jbelite.demo");

    await page.goto("/admin/audit");
    const xlsxHref = await page.getByRole("link", { name: "Excel" }).getAttribute("href");
    const xlsx = await request.get(xlsxHref);
    expect(xlsx.headers()["content-type"]).toContain("spreadsheetml");
  });

  test("staff can't export admin data", async ({ request }) => {
    const qa = await apiAs(request, "usr_qa");
    expect((await qa.get("/export/users")).status).toBe(403);
  });

  test("upload with errors shows a report, imports the good row, then undo", async ({ page, request }) => {
    const code = `E2E-${uid()}`;
    const csv = [
      "Customer code,Customer name,Company,Country,Currency,Credit limit",
      `${code},E2E Fab,JBE-PH,PH,PHP,"1,000.00"`,
      `${code}-B,,JBE-XX,PH,PHP,abc`,
    ].join("\n");
    await loginAs(page, request, "usr_admin", "/admin/import");
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Template" }).click();
    expect((await download).suggestedFilename()).toBe("jbelite-import-customers.xlsx");

    await page.locator('input[type="file"]').setInputFiles({ name: "customers.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await expect(page.getByText("1 ready")).toBeVisible();
    await expect(page.getByText("1 with problems")).toBeVisible();
    await expect(page.getByText("Customer name: is required")).toBeVisible();
    await page.getByRole("button", { name: "Import 1 rows" }).click();
    await expect(page.getByText("Imported: 1 new")).toBeVisible();
    await page.getByRole("row", { name: /committed/ }).first().getByRole("button", { name: "Undo" }).click();
    await expect(page.getByRole("row").filter({ hasText: "rolled back" }).first()).toBeVisible();
  });
});
