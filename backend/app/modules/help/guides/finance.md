---
title: Finance
summary: How to issue invoices, record customer receipts, chase collections, pay suppliers, match bank statements, post manual journals, close months and read the statements.
roles: finance_manager, accountant, ceo
---
Finance holds JB Elite's books for every company: what customers owe, what we owe suppliers, the bank, the ledger and the statements. Open **Finance** in the sidebar. Its tabs are **Overview**, **Receivables**, **Payables**, **Bank**, **Ledger**, **Statements** and **Budget and segments**.

## How to read the Finance overview
Open **Finance** > **Overview**. The top shows **Owed to us**, **Overdue**, **We owe suppliers** and **Cash in the books**, all in PHP at today's BSP rate. Quick links below them take you to invoices to issue, bank lines to match, and payments or journals awaiting approval. The **Cash, next 13 weeks** chart shows money in (blue) and out (grey) by due date.

## How to use the AI financial analyst
The **Financial analyst** card on the Overview summarises what needs attention: overdue collections past 30 days, budget lines over the threshold and suggested actions. Click **Run again** to refresh it. The analyst only reads and suggests; it never posts or pays anything.

## How to issue an invoice
Order invoices are created automatically as drafts from billing milestones (for example on delivery). You check and issue them.
1. Open **Finance** > **Receivables** and set **Show** to **Drafts to issue**.
2. Click the draft and check the lines, customer and terms.
3. Click **Issue invoice**. It gets its number and is posted to the ledger.

Billing milestones are a PLACEHOLDER rule until JB Elite confirms them: handlers and kits bill 30% on PO acceptance and 70% on delivery; parts and consumables bill 100% on delivery.

## How to create a manual invoice
Use this for service work or one-off charges.
1. Open **Finance** > **Receivables** and click **New invoice**.
2. Choose the **Customer** and **Currency**.
3. Add each line with **Description**, **Qty** and **Unit price**. Click **Add line** for more.
4. Click **Create draft**, then open the draft and click **Issue invoice**.

![Receivables by age; open an invoice to record a receipt](img/finance-1.jpg)

## How to record a customer receipt
Use this when a customer pays an invoice (bank transfer, wire, check, cash or card).
1. Open **Finance** > **Receivables**. Search for the invoice number, customer or order.
2. Click the invoice to open it.
3. Click **Record receipt**.
4. Check the **Amount** (it starts at the full amount still owed; change it for a part payment).
5. Set **Received on**, choose the **Method** and enter the **Reference** (the bank or check reference).
6. Click **Record**. The receipt is posted to the ledger and the invoice becomes **partially paid** or **paid**.

Rules: the amount cannot be more than what is still owed, and the date cannot be in the future or before the invoice was issued. A wire recorded on an order in **Logistics** (**Record payment**) is applied to the order's invoice automatically. You can also record a receipt from the bank: matching a bank deposit to an invoice on the **Bank** tab creates the receipt for you.

## How to apply a payment that was not matched to an invoice
Payments recorded on an order before its invoice existed show under **Payments not yet applied** at the bottom of **Receivables**.
1. Click **Apply** on the payment.
2. Choose the **Invoice** (only open invoices in the same currency are listed).
3. Click **Apply**.

## How collection reminders work
Reminders go out automatically: 3 days before the due date, then 1, 7, 15 and 30 days after. The AI drafts each one; when it is unsure, the reminder waits in **AI Assistant** > **AI review queue** for a person. Past 30 days the Sales Manager is told. This schedule is a PLACEHOLDER the admin will confirm before go-live. On an invoice you can:
- Click **Send reminder** to send one now.
- Click **Pause reminders** (with a reason, for example a dispute) and later **Resume reminders**.
- Click **Add note** to log a call. Add a **Promised payment date** and reminders wait until that date.

The **Receivables by age** bar at the top of Receivables shows how old the unpaid balance is.

## How to void an invoice
Only the Finance Manager can void, and only a draft or an issued invoice with no money received.
1. Open the invoice and click **Void**.
2. Enter a **Reason** and click **Void invoice**. An issued invoice gets a credit note that reverses its ledger entry; the milestone can then be invoiced again.

## How to pay a supplier invoice
Supplier invoices appear in **Payables** only after they pass the three-way match (PO, goods receipt and invoice) in **Purchasing**.
1. Open **Finance** > **Payables** and click the invoice.
2. Click **Schedule payment**, enter the amount, **Pay on** date and a **Note for the approver**.
3. Click **Send for approval**. Every supplier payment needs a person's approval: the Finance Manager up to PHP 100,000, the CEO above (PLACEHOLDER limits).
4. Once approved, pay it from the bank, then click **Mark paid**. The payment is posted to the ledger.

![Bank: statement lines to match](img/finance-2.jpg)

## How to import and match a bank statement
1. Open **Finance** > **Bank** and choose the **Account**.
2. Click **Import statement** and pick the file (CSV, Excel or OFX). Lines already loaded are skipped, and clear matches are matched automatically.
3. With **Show** set to **To match**, each line lists up to three suggestions from the books (receipts, invoices, supplier payments). Click **Match** on the right one.
4. For bank-only items (such as bank charges), click **Post to account**, choose the **Account**, enter a **Memo** and click **Post**.
5. For a line you cannot explain yet, click **Set aside** and give a reason.

The statement column layout is a PLACEHOLDER until JB Elite's bank formats arrive.

## How to post a manual journal
Manual journals are adjustments. They post only after approval.
1. Open **Finance** > **Ledger** and click **Adjustments**.
2. Click **New journal**. Enter the **Date** and **Memo**.
3. Add lines with an account and a debit or credit. Debits must equal credits. Add a department if needed.
4. Fill in **Why is this needed?** and click **Send for approval**.

Journals go to the Finance Manager up to PHP 250,000 and the CEO above (PLACEHOLDER limits). You never approve your own request.

## How to reverse a journal entry
Posted entries cannot be edited or deleted. To correct one, reverse it.
1. Open **Finance** > **Ledger** > **Journal** and click the entry.
2. If it is a manual entry, enter the **Reason for reversing** and click **Post reversal** (Finance Manager only).
3. Post a new, correct journal if needed.

## How to close a month
1. Open **Finance** > **Ledger** > **Periods** (Finance Manager only).
2. Choose the **Month** and click **Close month**.
3. To reopen, enter a **Reason (needed to reopen)** and click **Reopen**.

A closed month accepts no manual postings. Automatic postings dated in it move to the next open month.

## How to view the financial statements
1. Open **Finance** > **Statements**.
2. Choose **Profit and loss**, **Balance sheet** or **Cash flow**.
3. Pick the company (or **Consolidated (PHP)**) and the **Period** (or **As of** date for the balance sheet).

Everything is built straight from the ledger. Consolidated figures are in PHP at BSP rates.

## How to check budget against actual
Open **Finance** > **Budget and segments** and choose a **Period**. Lines over the threshold are marked **watch**. Below that, **Spending patterns** suggests next year's budget from the last 12 months; click **Use as** (year) **budget** to adopt it. **Segments** shows revenue, margin and net **By** product line, company, department, country, customer or supplier.

## What the statuses mean
| Status | Meaning |
|---|---|
| draft | Invoice created but not issued; not in the ledger yet. |
| issued | Sent and posted; nothing received yet. |
| partially paid | Some money received; a balance is still owed. |
| paid | Fully paid. |
| void | Cancelled; issued ones are reversed by a credit note. |
| overdue | Past its due date with a balance. |
| pending approval | A supplier payment or manual journal waiting for the approver. |
| approved | A supplier payment approved and ready to pay. |
| rejected | The approver said no. |
| posted | A manual journal approved and written to the ledger. |
| failed | An approved journal could not post (for example the month is closed); ask your Finance Manager. |
| reversed | A journal entry cancelled by a reversal entry. |

## FAQ
### Why can't I edit a posted journal entry?
The ledger is permanent so the books can be audited. Reverse the entry and post a correct one instead.

### Why can't I record a receipt on this invoice?
Receipts only apply to issued invoices with a balance. Issue the draft first, or check whether it is already paid or void.

### The customer paid more than the invoice. What do I do?
A receipt cannot be more than the balance. Record the invoice amount and ask your Finance Manager how to handle the extra.

### Why isn't a supplier invoice in Payables?
It is still waiting on the three-way match in Purchasing. The Payables page shows how many are waiting.

### Why can't I void an invoice?
Money was already received against it, or you are not the Finance Manager.

### Does the AI pay suppliers or post journals?
No. The AI drafts reminders and gives analysis. Payments and journals always need a person's approval.

## Who to ask
- Approvals, voids, reversals and closing months: your Finance Manager.
- Large payments and journals above the Finance Manager's limit: the CEO.
- Supplier invoice matching: your Purchasing Manager.
- System problems: your super admin or Bloom DevLabs support.
