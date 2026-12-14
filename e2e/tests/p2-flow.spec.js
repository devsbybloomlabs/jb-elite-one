// P2 exit criterion, driven through the UI: email -> categorize -> draft quote -> reply sent, and a Teams client
// message -> the agent answers with that client's order status -> a person takes over.
const { test, expect } = require("@playwright/test");
const { apiAs, loginAs, uid } = require("../support/helpers");

test("P2 exit: COM-02 COM-03 COM-04 TMS-02 TMS-05 TMS-07 TMS-09 email to draft quote, Teams agent loop, takeover", async ({ page, request }) => {
  test.setTimeout(120_000);
  const admin = await apiAs(request, "usr_admin");
  const cust = (await admin.get("/customers/CUS-0001")).body;
  const con = cust.contacts[0];

  // 1. RFQ email arrives and is sorted, drafted and answered
  const subject = `P2 flow RFQ ${uid()}`;
  // the email arrives through the mock mailbox (the UI has no simulate button)
  const mgr = await apiAs(request, "usr_salesmgr");
  const sent = await mgr.post("/comms/mock/inbound", { channel: "email", from_email: con.email, subject,
    body: "Please quote 4 pcs CON-KLV-0650 and 2 x SKT-BGA-14 for Line 2." });
  expect(sent.status, JSON.stringify(sent.body)).toBe(200);
  await loginAs(page, request, "usr_salesmgr", `/comms/${sent.body.id}`);
  await expect(page.getByRole("heading", { name: subject })).toBeVisible();
  await expect(page.getByText(/^draft quotation$/i)).toBeVisible();
  const number = (await page.getByRole("link", { name: /^QT-/ }).textContent()).trim();
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByText("Reply sent", { exact: true }).first()).toBeVisible();
  await page.goto("/comms");
  await expect(page.getByRole("button", { name: new RegExp(subject) }).getByText("replied")).toBeVisible();  // clickable rows are buttons
  await page.goto("/sales/quotations");
  await expect(page.getByRole("cell", { name: number })).toBeVisible();

  // 2. The same client writes in Teams; staff verify the sender once, then the agent answers on its own
  const sender = `aad-flow-${uid()}`;
  const svc = await apiAs(request, "usr_svcmgr");
  const first = (await svc.post("/support/mock/inbound", { sender_id: sender, sender_name: con.name, text: "Hello" })).body;
  await svc.post(`/support/contacts/${con.id}/unlink-teams`);
  await svc.post(`/support/conversations/${first.conversation_id}/link-contact`, { contact_id: con.id });
  const turn = (await svc.post("/support/mock/inbound", { sender_id: sender, chat_id: first.chat_id,
    text: "Where is my order? What is the delivery status?" })).body;
  expect(turn.result.tool).toBe("order_status");

  await loginAs(page, request, "usr_svcmgr", `/support/${first.conversation_id}`);
  await expect(page.getByRole("heading", { name: cust.name })).toBeVisible();
  await expect(page.getByText(/^order status$/i).last()).toBeVisible();

  // 3. A person takes over and replies in Teams
  await page.getByRole("button", { name: "Take over" }).click();
  await expect(page.getByText("Paused (staff)")).toBeVisible();
  await page.getByLabel("Reply as yourself").fill("Thanks, I'll call you about the delivery window today.");
  await page.getByRole("button", { name: "Send in Teams" }).click();
  await expect(page.getByText("Thanks, I'll call you about the delivery window today.").last()).toBeVisible();
});
