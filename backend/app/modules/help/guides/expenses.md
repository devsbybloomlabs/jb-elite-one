---
title: Expenses
summary: How to file an expense claim from a receipt photo, how the AI and budget checks work, how claims are approved and paid, and how cash advances, petty cash and liquidation work.
roles: staff, sales_rep, sales_manager, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, service_manager, service_engineer, hr_officer, finance_manager, accountant, ceo
primary: staff
---
Expenses is where every employee claims back money spent for work and requests cash advances. Open **Expenses** in the sidebar. Its tabs are **My claims**, **Approvals and team** and **Advances and petty cash**. Finance and the CEO also see **Review queue** and **Liquidation**.

![New claim: take or upload the receipt photo, then check the details](img/expenses-1.jpg)

## How to file an expense claim from a receipt photo
Make one claim per expense receipt.
1. Open **Expenses** > **My claims** and click **New claim**.
2. Under **1. Receipt**, click **Take photo** (on a phone this opens the camera) or **Upload photo or PDF**.
3. The AI reads the receipt photo and fills in the merchant, date and amount. Check them. If it could not read the receipt clearly, type the figures yourself.
4. Under **2. Claim**, check **Merchant**, **Receipt date**, **Currency** and **Amount**.
5. Choose a **Category**, or leave **Let the AI pick**.
6. Fill in **What was it for**.
7. Choose **Paid with**: **My own money (paid back in payroll)**, **A cash advance I received** or **Petty cash**. For an advance or petty cash, choose which one.
8. Click **Submit for approval**, or **Save draft** to finish later.

No receipt? You can still submit the claim, but it is flagged for Finance to check.

## How the AI checks your expense receipt
When you submit, the AI checks the receipt and shows the result in the **AI receipt check** card. It looks for:
- The same receipt already on another claim, or the same merchant, date and amount claimed twice.
- A receipt dated in the future, or older than 60 days.
- An amount or date that differs from the receipt.
- A category the expense policy does not accept, or spending on a weekend (except travel).
- A missing merchant, missing receipt or unreadable receipt.

If the AI is unsure, the claim still goes forward, but Finance is added to the approval chain to look at the receipt. These limits are PLACEHOLDER rules the admin will confirm before go-live.

## How the budget check works
Each person has a monthly expense budget, set by role (for example PHP 10,000 for staff and PHP 30,000 for sales reps; PLACEHOLDER amounts). When you submit, the **Budget check** card shows where you stand this month. A claim over budget is not refused, but the Finance Manager is added to the approval chain.

## How a claim is approved
The approval chain is built when you submit and shows in the **Approvals** card on the claim:
1. By amount: your department manager up to PHP 10,000, the Finance Manager up to PHP 100,000, the CEO above.
2. Finance is added if the AI was unsure of the receipt.
3. The Finance Manager is added if the claim is over budget.
4. The President (CEO) signs off last.

You never approve your own claim. The limits are PLACEHOLDER rules until JB Elite confirms its approval rules.

![Approvals and team: claims waiting on you, with AI and budget badges](img/expenses-2.jpg)

## How to approve or reject a claim
1. Open **Expenses** > **Approvals and team**. **Waiting on you** lists claims and cash advances waiting for your decision.
2. Each item shows **receipt OK** or **AI unsure** (with the reasons) and **within budget** or **over budget**.
3. Click the item to see the receipt photo, the AI check and the budget.
4. Click **Approve**, or **Reject** and enter a **Reason**. The person sees your reason.
5. A message with **Undo** shows for a few seconds. Tap it to take the decision back; after that the decision is sent. On a phone you can also swipe a claim right to approve or left to reject.

You can also approve from **Sign-off Desk** in the sidebar.

## How Finance checks a receipt the AI was unsure of
1. Open **Expenses** > **Review queue** (Finance and CEO only). It lists receipts the AI is unsure of and claims over budget.
2. Open a claim and look at the receipt photo.
3. If it is genuine, click **Mark receipt checked**, correct the **Category** if needed, add a **Note** and click **Confirm**.

## How you get paid back
When the last approver approves, the claim is posted to the books. If you paid with your own money, it is queued for your next payroll, then marked reimbursed when payroll pays it. Claims paid from a cash advance reduce what you still owe on that advance. Claims paid from petty cash reduce the fund (up to PHP 5,000 per claim, a PLACEHOLDER limit).

## How to request a cash advance
1. Open **Expenses** > **Advances and petty cash** and click **Request advance**.
2. Enter the **Purpose**, **Amount** and **Needed on** date.
3. Click **Send for approval**. Advances follow their own chain: department manager up to PHP 20,000, the Finance Manager up to PHP 100,000, the CEO above (PLACEHOLDER limits).
4. Once approved, Finance releases the cash (**Release cash**) from the bank or a petty cash fund.

You cannot request a new advance while one is overdue.

## How to liquidate a cash advance
1. File a claim for each expense receipt and set **Paid with** to **A cash advance I received**, then choose the advance.
2. Hand back any unspent cash to Finance, who records it with **Record cash returned**.
3. The advance page shows **Advanced**, **Liquidated with receipts**, **Returned or deducted** and **Still to liquidate**. It closes when nothing is left.

## How the liquidation cutoff works
An advance must be liquidated by the end of the month it was released. The hard cutoff is the 3rd of the next month, and you get reminders 5 days and 1 day before the due date. Past the cutoff the advance becomes **overdue**: new advances are blocked and the unliquidated balance is queued as a payroll deduction. Finance follows every open advance on the **Liquidation** tab. These dates are PLACEHOLDER rules the admin will confirm.

## How petty cash funds work
Funds are listed under **Petty cash funds** on **Advances and petty cash**. Each has a custodian.
- The custodian clicks **Count cash** to record the cash on hand. A difference from the book balance goes to the Finance Manager.
- Finance clicks **Replenish** when a fund shows **replenish** (low), and **Open a fund** to create one.

## What the statuses mean
| Status | Meaning |
|---|---|
| draft | Saved, not submitted. You can still edit or click **Delete draft**. |
| submitted | Waiting for approval (shown as **Waiting** in the filter). |
| approved | Approved and posted; waiting for payroll or settled from an advance or petty cash. |
| in payroll | Included in a payroll run. |
| reimbursed | Paid back to you. |
| rejected | Not approved. Open it and click **Edit and resubmit** to fix it and send it again. |

Cash advance statuses: **requested** (waiting for approval), **approved** (waiting to be released), **released**, **liquidating**, **closed**, **overdue** (past the cutoff) and **rejected**.

## FAQ
### Why was my claim flagged even though the receipt is real?
The AI flags anything it is unsure of, such as a blurry photo, a weekend date or an amount that differs from the receipt. Finance checks it; it is not a rejection.

### Can I edit a claim after submitting it?
No. Only drafts can be edited. If a claim is rejected, file a new one.

### Why is the Request advance button greyed out?
You have an overdue cash advance. Liquidate it first.

### Why does my claim go to the CEO?
The President signs off every claim last under the current rules (a PLACEHOLDER JB Elite will confirm).

### When will I be paid back?
With the next payroll after the last approval. The **Approved, to be paid in payroll** figure on **My claims** shows what is waiting.

## Who to ask
- Approvals and team claims: your department manager.
- Receipts, advances, petty cash and payroll reimbursement: your Accountant or Finance Manager.
- System problems: your super admin or Bloom DevLabs support.
