# Manager.io payroll and HR screens (research for P26E, 2026-12-13)

Sources: manager.io/guides/employees, payslips, payslip-items, expense-claims, expense-claim-payers. The public
guides are short; where they are silent the note says "inferred".

## Tab order (Manager, payroll part)
Employees, Payslips, Expense Claims. Payslip Items (Earnings, Deduction, Contribution) and Expense Claim Payers sit
under Settings. Payroll reports live in Reports (Payslip Summary, payslip totals by item, employee statements).

## Employees (list)
Columns: Code, Name, Email address, Control account (default "Employee Clearing Account"), Division (only with
divisional accounting), Balance, Status (Paid = zero, Unpaid = owed to the employee, Paid in advance = negative).
Balance rises when a payslip is issued by the net pay and falls when a payment is recorded. Form fields are not
listed in the guide (inferred: code, name, email, address/phone, control account, division, opening balance).

## Payslips (list)
Columns: Date, Reference, Employee, Description, Gross pay, Deduction, Net pay, Contribution. New Payslip button.
Net pay = gross pay minus deductions. Contributions are employer paid and never change net pay; they are an
expense. The payslip date sets the period the payroll expense lands in (a future date warns). Creating a payslip
raises the employee's balance by the net pay.

## Payslip Items (Settings)
Three kinds: Earnings, Deduction, Contribution (examples: wages, overtime, tax withholding, pension). Each item
has a name and, inferred from Manager's other item lists, a default amount and the account it posts to. Payslips
are made of lines that pick one of these items.

## Expense Claims
Columns: Date, Reference, Paid by (Employee, Capital Account or Expense Claims Payer), Payee, Description,
Accounts (several when split), Amount. The payer is who fronted the cost; the amount is owed back to them.

## What JB Elite copies and what it keeps
- Order and names of the tabs, the list columns, the item kinds, the "contributions are employer cost" rule.
- Not copied: Manager's free-standing payslip form that posts on Create. JB Elite payslips come from approved
  payroll runs (approval chain, coverage so nobody is paid twice, inputs from expenses and KPI), so the Payslips
  screen is a Manager-shaped view of those with the line breakdown. Expense claims stay in the Expenses module
  (approvals, OCR checks); People Hub shows them read-only through the expenses API.
- Expense Claim Payers and divisional accounting are left out (no equivalent in the JB Elite design).
