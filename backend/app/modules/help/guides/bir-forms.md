---
title: BIR tax forms
summary: How to fill, check, edit, print, export and mark as filed the BIR forms (1601-C, 1604-C, 2316, 0619-E, 1601-EQ, 2307, 2550Q, 1702Q) from payroll and the books.
roles: finance_manager, accountant, ceo
primary: finance_manager, accountant
---
**Finance** > **Tax forms (BIR)** fills the BIR forms for you from paid payslips, the books and a list of the tax you withheld from suppliers. You check each form, fix what is flagged, then file it with BIR and record the reference number here. Each form is drawn on its own paper with the official item numbers and boxes, and prints or exports to PDF on 8.5 x 13 inch paper. Still compare it with the official form before you file.

> The company details (TIN, RDO, address, signatory) and the rates are **placeholders** until JB Elite's accountant confirms them. The badge on **Company details** says Placeholder or Confirmed. Do not file a form while it still says Placeholder.

## How to read the list
Open **Finance** > **Tax forms (BIR)**. Pick the year. Each row is one form for one period, with its due date and a status: **Not started**, **Draft**, **Filed**, or **Overdue** (past its due date and not filed). Click the "i" next to a form number to see what it is, who files it and the deadline. Click a row to open the form.

| Form | What it is | Usual deadline |
| --- | --- | --- |
| 1601-C | Tax withheld from employees' pay, each month | 10th of the next month |
| 1604-C | The year's summary of pay and tax withheld, with the alphalist | January 31 |
| 2316 | Certificate for each employee: pay and tax withheld in the year | January 31 |
| 0619-E | Tax withheld from suppliers in the first two months of a quarter | 10th of the next month |
| 1601-EQ | The quarter's tax withheld from suppliers, with the list of payees | End of the next month |
| 2307 | Certificate for each supplier: what you withheld in the quarter | 20 days after the quarter |
| 2550Q | Quarterly VAT: output VAT on sales less input VAT | 25 days after the quarter |
| 1702Q | Quarterly income tax on the profit so far this year | 60 days after the quarter |

The deadlines are the usual dates for manual filing. They can differ for eFPS filers.

## How to set up the company details first
1. Open **Tax forms (BIR)** and the **Company details** tab.
2. Fill in the TIN, RDO code, registered name and address, contact details, the authorized signatory and the income tax rate.
3. Tick **An accountant has checked these details** once they match JB Elite's BIR registration, then click **Save details**.

Until it is ticked the details are marked **Placeholder** and every form lists them as a gap to fix.

## How to open and read a form
1. Click a form row. For the 2316 (one per employee) and the 2307 (one per supplier) pick the person first.
2. The form looks like the paper form: item numbers on the left, the label, then the value. Schedules (the alphalist, the list of payees, the sales listing) follow below.
3. **To fix before filing** at the top lists gaps, such as a missing TIN. Each one links to where you fix it.
4. A small note under an item says where its value comes from, and the line at the bottom names the sources. Payroll forms read the paid and approved payslips: reimbursements are not compensation and commissions are. 2550Q reads the sales invoices, credit notes and the Input VAT account. 1702Q reads the profit and loss for the year so far.

## How to change a figure by hand
1. Hover over a value and click the pencil, type the new amount and press Enter.
2. Totals below it follow the new value. Edited items show a star and the computed amount on hover.
3. Click **Save as draft** (or **Save draft**). Who changed what, and when, is kept in the audit trail.
4. To undo one edit, hover and click the reset arrow. **Recalculate** reads payroll and the books again and keeps your edits. **Clear my edits** drops them all.

## How to list the tax you withheld from suppliers
The books do not record withholding tax on supplier payments yet, so the 0619-E, 1601-EQ and 2307 read a register.
1. Open **Tax forms (BIR)** > **Withholding register** and click **Add entry**.
2. Enter the date, payee, TIN, ATC, the income payment and the rate. The tax is the payment times the rate unless you type it.
3. Entries for the same supplier are grouped on its 2307. Add the supplier's TIN and address, or the form shows a gap.

An entry can't be added or removed once the 0619-E, 1601-EQ or 2307 for that period is filed. Reopen the form first.

## On a phone
The paper form is wide. Tap **Enlarge to read** above it to zoom in and scroll around, and **Fit to screen** to go back.

## How to export and print
- **Export PDF** makes a printable copy on a BIR-style layout, with the form number, period and TIN at the top.
- **Export Excel** gives a workbook with the form and one sheet for each schedule.
- **Download CSV** under a schedule gives that list alone, for example the alphalist or the list of payees.
- **Print** prints the form as a clean white page.

## How to mark a form filed
1. After you file with BIR, open the form and click **Mark as filed**.
2. Enter the date filed and the reference number (the eFPS or eBIRForms confirmation or the bank's validation number).
3. The figures freeze as filed, so later payroll or ledger changes can't move them. The list shows the reference.

To amend a filed return click **Reopen**, give a reason, make the changes and mark it filed again.

## Who can do what
Finance staff can open forms, make drafts and export them. Finance managers mark forms filed and reopen them. Nobody outside Finance sees the screen. The HR statutory reports under **HR** > **Statutory reports** still work and link here.

## FAQ

### Why is a form full of zeros?
There is nothing for that period yet: no paid payslips, no withholding entries in the register, or no invoices. The form says which, under **To fix before filing**.

### Why does the 2550Q show no input VAT?
Purchases do not record VAT in the books yet. Type the input tax in the form from your supplier invoices; it is kept as an edit.

### Why can't I change a form?
It is marked filed. A finance manager can reopen it with a reason.

### Do the forms file themselves with BIR?
No. You export or print the form, file it with BIR, then record the date and reference number here.

## Who to ask
- Whether a layout, deadline or tax rate is right: JB Elite's accountant.
- Marking forms filed and reopening them: your Finance Manager.
- Missing TINs or addresses on employees: HR.
- System problems: your super admin or Bloom DevLabs support.
