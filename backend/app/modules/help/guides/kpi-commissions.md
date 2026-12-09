---
title: Scoreboard (KPI & Commissions)
summary: KPI dashboards, targets against actuals, the sales funnel, performance, commission runs from draft to payroll, worked and windfall deals, the incentive report and your own KPIs.
roles: finance_manager, sales_manager, service_manager, hr_officer, ceo, super_admin, sales_rep, service_engineer, staff
primary: sales_manager, finance_manager, hr_officer
---
The **Scoreboard** tab shows how people, departments and companies perform against their targets, and is where commission is calculated each month. Everyone can see their own figures under **Account** > **My work** > **My KPIs**.

![KPI dashboard](img/kpi-commissions-1.jpg)

## How to read the KPI dashboard
1. Open **Scoreboard** > **Dashboard**.
2. Use the filters at the top: **Period** (This month, Last month, This quarter, Last quarter, This year, Last year), **Company** and **Department**.
3. The top card shows **PO value**, **Revenue invoiced**, **Gross profit** and **Sales target attainment**. The second card shows **Service tickets**, **Avg first response**, **Attendance** and **Tasks completed**.
4. **By department** compares departments. **Top reps** lists the best sales reps; click a name for their KPI card.

Money is shown in PHP at today's BSP rate. You only see the companies and departments you look after (a Service Manager sees Service).

## How to check one person's KPIs
1. Open **Scoreboard** > **People**.
2. Click a row. The KPI card shows sales, service work, attendance and tasks, how they did **Against targets**, their **Commission** and the **Last six months** trend.

## How to see your own KPIs
1. Open **Account** > **My work** > **My KPIs**.
2. Choose the **Period**. You see only your own measures, targets and the commission **Earned (approved runs)**.

## How to compare targets with actuals
1. Open **Scoreboard** > **Targets**.
2. The top shows **Sales target**, **Actual PO value** and **Attainment**.
3. **By rep** cards show each rep's PO value against target, split into worked and windfall. **By department** and **By company** roll these up.
4. **KPI targets per person** shows each person's non-sales measures; green means met, amber means missed.

Sales targets and KPI targets are PLACEHOLDER rules until the client rulebook is confirmed. The admin sets the real values before go-live.

## How to use the sales funnel
1. Open **Scoreboard** > **Funnel**.
2. The bars show visits, RFQs, quotations and POs, with the conversion rate at each step, then **PO value**, **Revenue invoiced**, **Gross profit** and **GP margin**.
3. Under **Breakdown**, use **Group by** (Rep, Department or Company) to compare win rate, revenue and margin.

## How to review performance
1. Open **Scoreboard** > **Performance**.
2. Use **Show** (Everyone, Engineers, Sales, Other staff).
3. Read the columns: engineers show tickets, response and resolution times; everyone shows attendance, late arrivals, tasks done, a six-month trend and **Targets met**.
4. Click a row for the full KPI card.

## Worked and windfall deals explained
Every customer PO is matched against field work. If the rep visited the customer (or a visit created the opportunity) within the match window before the PO date, it is a **worked** deal. Otherwise it is a **windfall** deal. Worked deals earn the standard rate; windfall deals earn the standard rate times the windfall multiplier, which is lower. A Sales Manager can change a deal type in **Fieldwork** > **PO matching** with **Correct**, giving a reason. The match window is a PLACEHOLDER rule.

![Commission runs](img/kpi-commissions-2.jpg)

## How to run monthly commissions
1. Open **Scoreboard** > **Commissions**. The card at the top shows the current rates: **Standard rate (worked deals)**, the windfall rate, the **Basis** (On PO value or When collected) and any accelerator.
2. Click **New run**, choose the **Company** and **Month**, and click **Compute**. The run takes every worked and windfall deal of the month that no other run has commissioned.
3. Check the totals (**Commission**, **On worked deals**, **On windfall deals**, **Deals / reps**) and each rep's **Deal breakdown**.
4. To add an incentive or a correction, click **Add adjustment**, choose the **Person**, enter an amount (negative to take some off) and a **Reason**. Every adjustment is audited.
5. Click **Recompute** if deals or rules changed.
6. Click **Submit for approval**. The run goes to the Finance Manager, and to the CEO above the limit. Follow it in the **Approval** card or click **Open in Sign-off Desk**.
7. Once approved, the run posts to the ledger (see **Books**) and each rep's commission is queued for the next payroll (see **Payroll**).

Commission rates are PLACEHOLDERS until the rulebook is confirmed; the page shows a **PLACEHOLDER rates** badge while that is true. The system calculates, but a person always approves commission before it is paid.

## How to cancel a commission run
1. Open the draft run and click **Cancel run**.
2. Add an optional reason and confirm with **Cancel run**.

Its deals go back to the pool and can be commissioned in another run.

## How to print or export the incentive report
1. Open **Scoreboard** > **Incentive report** and choose the **Period** and **Company**.
2. The report shows **Commission earned**, **From worked deals**, **From windfall deals**, **Accelerators and adjustments** and the commission per rep with attainment.
3. Click **Print** for a printed copy, or **CSV** to download it.

Only approved runs count as earned; drafts and submitted runs show as awaiting approval.

## What the statuses mean
| Status | Meaning |
|---|---|
| Draft | Computed and still editable; can be recomputed, adjusted or cancelled |
| Submitted | Sent for approval; no more edits |
| Approved | Approved and posted to the ledger; waiting for payroll |
| In payroll | Included in a payroll run |
| Paid | Paid out with payroll |
| Rejected | Turned down; its deals are free for a new run |
| Cancelled | Cancelled while in draft; its deals are free for a new run |
| Worked | Deal backed by the rep's field work |
| Windfall | Deal with no matching field work; earns the lower windfall rate |

## FAQ
### Why can't I start a second draft run for the same month?
There is one draft per company per month. Finish or cancel it first. Deals that arrive after a run is submitted can go into a supplementary run for the same month.

### Why is a deal missing from my commission run?
Each deal is commissioned once. It may already be in another run, it may be outside the month, or (with the collected basis) it may not be paid yet.

### Why is my deal marked windfall?
No visit to that customer was found in the match window before the PO. Ask your Sales Manager to review it in **Fieldwork** > **PO matching**.

### Why doesn't my commission show on My KPIs?
**Earned (approved runs)** only counts approved runs. Draft and submitted runs are not final.

### Why can I only see my own department?
KPI views follow your role and companies. Managers see the people they look after; everyone sees their own KPIs in **Account** > **My work**.

## Who to ask
Your Finance Manager for commission runs, rates and approvals. Your Sales Manager for worked or windfall questions and sales targets. Your HR Officer for attendance figures. For system problems, your super admin or Bloom DevLabs support.
