---
title: People Hub (HR & Payroll)
summary: Employee records, attendance, leave and overtime, payroll runs and payslips, skills, recruitment, assets, the parallel run, and your own self-service under Account > My work.
roles: hr_officer, finance_manager, ceo, super_admin, staff, sales_rep, sales_manager, service_engineer, service_manager, purchasing_manager, purchasing_officer, logistics_manager, logistics_officer, accountant
primary: hr_officer
---
HR staff work in the **People Hub** tab. Every employee, whatever their role, uses **Account** > **My work** (open the **Me** sheet from your photo or initials) to clock in, file leave and overtime, see payslips and file admin requests.

## How to clock in and out
1. Tap **Clock in** on the clock button in the top bar, on **Home**, or in the **Me** sheet. (**Account** > **My work** > **Attendance** shows the same card.) Confirm it's you with your passkey or password; clocking out asks the same (the Home guide explains passkeys).
2. If your role needs a photo, take it, and allow location when asked (the Home guide explains what to do if location is blocked). The time and a running timer show.
3. Tap **Clock out** when you finish.
4. Pick a **Month** to see your days present, late minutes, absences, leave and hours worked.

You cannot clock in on a day of approved leave. If a time is wrong, ask HR to correct it.

![Account > My work > Leave: balances and requests](img/hr-payroll-1.jpg)

## How to file leave
1. Open **Account** > **My work** > **Leave**. Your balances for the year are shown at the top.
2. Click **File leave**.
3. Choose the **Type** (for example Vacation leave, Sick leave or Leave without pay), the **From** and **To** dates and a **Reason**.
4. Click **File**. Your department head is asked to approve it.

Only working days count. You cannot file more days than your balance, or overlap leave you already filed. While a request is still pending you can click **Cancel** on its row. Approved leave can still be cancelled with **Cancel** until its first day; after that, ask HR.

## How to file overtime
1. Open **Account** > **My work** > **Overtime** and click **File overtime**.
2. Enter the **Date**, **Hours**, **Kind** (Regular day, Rest day or Holiday) and a **Reason**.
3. Click **File**. Your department head approves it, and approved overtime is paid on the next payroll.

## How to view your payslip
1. Open **Account** > **My work** > **Payslips**. The latest net pay, gross pay, contributions and tax are shown at the top.
2. Click a row to open the payslip: earnings, deductions, what the company pays on top (not deducted) and your attendance for the period.

Payslips appear once a payroll run is approved.

## How to file an admin request
1. Open **Account** > **My work** > **Requests** and click **New admin request**.
2. Choose the **Type** (Certificate of employment, ID replacement, Equipment request, Travel booking, Facilities or office request, Other) and write the **Details**.
3. Click **File**. The **Requests** list shows all your leave, overtime and admin requests, who the approval is **waiting on**, and an **Open** link to the approval.

Your own KPIs are under **Account** > **My work** > **My KPIs** (see the KPI and commissions guide).

## How to add or edit an employee
1. Open **People Hub** > **Employees** and click **Add employee**.
2. Fill in **Full name**, company, **Department**, **Position**, **Manager**, **Hire date**, **Employment type**, **Pay basis** and pay.
3. Tax ID, social security number and bank details are encrypted. Only HR sees them in full; others see them masked.
4. Click **Add**. To change a record later, open it and click **Edit** (blank sensitive fields keep what is stored).

**Org chart** shows reporting lines and department heads. You cannot create or link your own employee record; another HR officer must do it. An employee record is linked to the staff login with the same email automatically. When it shows **Platform login: Not linked**, click **Link to login** and enter the email of their login (an admin adds logins in Control Room > Users).

## How to correct attendance
1. Open **People Hub** > **Attendance** > **Daily board** and pick the **Day**.
2. Click an employee's row, set **Time in**, **Time out** or **Status**, and click **Save**.
3. To load the biometric export, click **Import CSV** (columns: employee_no, date, time_in, time_out, status optional).
4. **Monthly summary** totals present, late, absent, leave, hours and overtime per person.

Late is counted from the shift start plus a grace period. That attendance policy is a PLACEHOLDER rule the admin sets before go-live.

## How to approve a leave or overtime request
A leave or overtime request needs two sign-offs: the person's department head first, then HR. A department head's own request goes straight to HR, and a request from HR goes to the CEO.
1. Open **Sign-off Desk** and click the leave or overtime request.
2. Add a comment if you like (a comment is required to reject).
3. Click **Approve** or **Reject**.

HR can follow every request in **People Hub** > **Leave and overtime**, filter with **Show**, open the **Approval**, or **Cancel** a pending one. Approved leave marks attendance; approved overtime goes to payroll. HR can also **Cancel** an approved leave at any time (a trip called off, a mistake); its days go back to the balance and count as working days again.

![People Hub > Payroll runs](img/hr-payroll-2.jpg)

## How to run payroll
1. Open **People Hub** > **Payroll** and click **New payroll run**.
2. Choose the company, **Period** and **Cycle** (1st to 15th, or 16th to end of month, for semi-monthly companies). Tick **Off-cycle: choose employees** to pay only selected people, such as a new hire.
3. Click **Create**, then **Compute**. The run pulls in attendance, unpaid leave, approved overtime and the queued payroll inputs (expense reimbursements, commissions, cash advance deductions).
4. Check the totals, open payslips, read any warnings and check **General ledger** shows "Totals balance". Click **Recompute** after fixing data.
5. Click **Submit for approval**. The Finance Manager approves, and the CEO too above the limit.
6. After the bank transfer, click **Mark paid** and enter **Paid on**.

Journals post automatically on approval and on payment. **Cancel run** returns its inputs to the queue. Statutory tables (contributions and withholding tax) are PLACEHOLDERS until the client confirms them.

## How to use the payroll parallel run
1. Open **People Hub** > **Parallel run** and choose the company and **Period**.
2. Click **Import register CSV** (employee_no, name, gross, deductions, net) or **Pull from current tool**.
3. Review **Employees flagged**: each row compares **Current tool net** with **Platform net**. Investigate every difference before go-live.

## How to record skills, certifications and training
1. Open **People Hub** > **Skills and training**.
2. Click a cell in the matrix, or **Set a skill**, and choose a level from 0 to 5.
3. Click **Add certification** to record a certificate with its expiry date.
4. Click **Add training**, pick the attendees and, optionally, the skill it builds. Click **complete** on an attendee to raise that skill.

The **Who can do this?** list shows everyone with a skill, which helps engineer dispatch.

## How to hire through recruitment
1. Open **People Hub** > **Recruitment** and click **Open requisition**.
2. Click **Add candidate** on the requisition.
3. Move candidates with **To screening**, **To interview** and **To offer**, or **Reject** them.
4. At offer, click **Hire**, set the **Start date** and **Monthly base pay**, and click **Hire**. This creates the employee record and an onboarding checklist.
5. Tick off the checklist items under **Onboarding checklists**.

## How to assign company assets and handle admin requests
1. Open **People Hub** > **Assets and requests** and click **Register asset**.
2. Click **Assign** to give it to an employee, or **Return** when it comes back (Good, Damaged or Lost).
3. Under **Admin requests**, click **Mark done** on an approved request once it is handled.

## What the statuses mean
| Status | Meaning |
|---|---|
| Pending | Leave, overtime or admin request waiting for approval |
| Approved | Request or payroll run approved |
| Rejected | Turned down; a rejected payroll run can be recomputed and resubmitted |
| Cancelled | Withdrawn before approval, or a cancelled payroll run |
| Done | Admin request completed by HR |
| Draft | Payroll run created but not computed |
| Computed | Payslips calculated, not yet submitted |
| Pending approval | Payroll run waiting for Finance (and CEO) |
| Paid | Payroll paid; payslips show the paid date |
| Present, Late, Absent, Leave | Attendance for the day |

## FAQ
### Why does My work say there is no employee record linked to my account?
Your login is not linked to an employee record yet. Ask HR to link it.

### Why can't I clock in?
You already clocked in today, you are on approved leave that day, or your passkey or password was not confirmed. Try again; if your password is locked after wrong tries, wait 15 minutes or ask an admin to reset it.

### What does "not verified" mean on a clock-in?
For HR: the clock was sent from a phone with no connection, so the person's passkey or password could not be checked. It is kept with its time and appears in the review queue with the other offline clocks. Check it was really them, then mark it checked; correct the time if needed.

### Why was my leave refused with "Not enough" days?
The days requested are more than your balance. File the extra days as Leave without pay, or ask HR.

### Why don't I see my payslip?
Payslips show only after the payroll run is approved. Draft or computed runs are not visible to employees.

### Why can't I see someone's full bank or government ID numbers?
Only HR sees them in full. Others see masked values to protect the employee.

### Can the AI change payroll?
No. Payroll is computed by fixed rules and always goes to a person for approval before it is paid.

## Who to ask
Your HR Officer for records, leave balances and payslips. Your department head for pending approvals. Your Finance Manager for payroll approval and payment. For system problems, your super admin or Bloom DevLabs support.
