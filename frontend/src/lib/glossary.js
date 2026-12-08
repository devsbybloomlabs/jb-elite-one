/**
 * What each number on screen means (P11.1 info tips). One place, so a metric is explained the same way everywhere.
 * Keyed by the label people see, in lower case; glossFor() also strips counts like "(180 runs)" and a trailing period.
 * `text` is the plain answer, `how` the calculation. Targets and rules marked PLACEHOLDER in the rules still apply.
 */
const G = {
  // ---- Home ----
  "unfinished tasks": { text: "Tasks assigned to you that are not completed or abandoned.", how: "Counts not started, in progress and on hold." },
  "unfinished task": { text: "Tasks assigned to you that are not completed or abandoned.", how: "Counts not started, in progress and on hold." },
  "deals not updated": { text: "Your open deals (not won or lost) that nobody has changed for a while.", how: "The number of days comes from the activity feed rule (14 by default)." },
  "approvals waiting on you": { text: "Requests waiting for your decision at the step you approve.", how: "Your own requests are not counted." },
  "approval waiting on you": { text: "Requests waiting for your decision at the step you approve.", how: "Your own requests are not counted." },
  "approvals waiting": { text: "Requests waiting for your decision at the step you approve." },
  "expense claims to approve": { text: "Expense claims and cash advances waiting for your decision." },
  "attendance": { text: "Share of working days people were present, late or on approved leave.", how: "Present and late days divided by working days in the period." },
  "today": { text: "Your visits and tasks due today. Open items are listed first." },
  "who's in today": { text: "People in your department and whether they are online or clocked in today.", how: "Online means the app was open in the last 3 minutes. Times, location and photos are shown to HR and managers only." },
  "team activity": { text: "How much your company posts in the feed, and which tags are used most." },
  "posts and comments per day": { text: "Posts and comments added each day in the period you choose, from posts you can see." },
  "most used ziptags": { text: "The tags used most often in posts you can see during the period." },
  "most used tags": { text: "The tags used most often in posts you can see during the period." },

  // ---- Tasks ----
  "task score card": { text: "How tasks created in the chosen period are going.", how: "A task counts once, in its current status. Late means still open after its due time." },
  "completed": { text: "Share of tasks created in this period that are completed.", how: "Completed tasks divided by all tasks created in the period." },
  "not started": { text: "Tasks created in the period that nobody has started yet, and that are not late." },
  "in progress": { text: "Tasks someone has started and not finished, and that are not late." },
  "late": { text: "Open tasks (not started, in progress or on hold) whose due time has passed." },
  "on hold": { text: "Tasks paused on purpose, for example waiting on a customer." },
  "abandoned": { text: "Tasks closed without being done." },
  "average to complete": { text: "Average time from creating a task to completing it." },
  "average response": { text: "Average time from creating a task to someone starting it." },
  "average resolution": { text: "Average time from starting a task to completing it." },
  "average on hold": { text: "Average total time a task spent on hold." },

  // ---- Pipeline ----
  "won": { text: "Deals created in the range that reached PO received.", how: "A deal is won only when the customer's PO is recorded on its quotation." },
  "lost": { text: "Deals created in the range that were marked lost, with a reason." },
  "active": { text: "Deals created in the range that are still open: lead, RFQ received or quoted." },
  "total pass-through rate": { text: "Share of deals created in the range that became a PO.", how: "Won divided by all deals created in the range." },
  "pass-through by stage": { text: "How many deals reached each stage, and the share that passed from the stage before.", how: "A lost deal counts up to the furthest stage its records show (RFQ or quotation)." },

  // ---- KPI and sales ----
  "po value": { text: "Value of customer POs received in the period, in PHP at today's BSP rate." },
  "actual po value": { text: "Value of customer POs received in the period, in PHP at today's BSP rate." },
  "actual pos": { text: "Value of customer POs received in the period." },
  "revenue invoiced": { text: "Sales invoices issued in the period, before VAT." },
  "gross profit": { text: "Invoiced revenue minus the cost of the goods sold on those invoices." },
  "gp margin": { text: "Gross profit as a share of invoiced revenue.", how: "Gross profit divided by revenue invoiced." },
  "sales target": { text: "The sales target for the people in view. Starting values until JB Elite confirms its targets." },
  "target": { text: "The target for this measure. Starting values until JB Elite confirms its targets." },
  "sales target attainment": { text: "PO value against the sales target.", how: "PO value divided by the sales target." },
  "target attainment": { text: "PO value against the sales target.", how: "PO value divided by the sales target." },
  "attainment": { text: "How much of the target has been reached.", how: "Actual divided by target." },
  "deals / reps": { text: "Number of open deals and the number of reps they belong to." },
  "commission": { text: "Commission calculated for the period under the commission policy." },
  "commission earned": { text: "Commission from approved, in-payroll or paid commission runs.", how: "Cancelled and rejected runs are left out." },
  "commissions earned": { text: "Commission from approved, in-payroll or paid commission runs.", how: "Cancelled and rejected runs are left out." },
  "commissions pending approval": { text: "Commission in draft or submitted runs, not yet approved." },
  "from worked deals": { text: "Commission on deals with a visit or forecast behind them, at the full rate." },
  "from windfall deals": { text: "Commission on POs with no visit or forecast behind them, at the reduced windfall rate." },
  "on worked deals": { text: "PO value on deals with a visit or forecast behind them." },
  "on windfall deals": { text: "PO value on POs that arrived with no visit or forecast behind them." },
  "worked deals": { text: "POs with a visit or forecast behind them within the matching window." },
  "windfall deals": { text: "POs that arrived with no visit or forecast behind them." },
  "worked share of po value": { text: "Share of PO value that came from worked deals.", how: "Worked PO value divided by all PO value." },
  "accelerators and adjustments": { text: "Extra commission from accelerators and manual adjustments in the run." },
  "best case": { text: "Forecast if every likely deal closes at the high end." },
  "most likely": { text: "Forecast using each deal's stage probability and visit signals." },
  "worst case": { text: "Forecast counting only deals very likely to close." },

  // ---- CEO dashboard ----
  "bookings": { text: "Customer POs received in the period, in PHP.", how: "The bar shows progress toward the bookings target." },
  "revenue": { text: "Sales invoices issued in the period, before VAT." },
  "cash": { text: "Cash in bank and on hand at the end of the period.", how: "Compared with the cash floor, the minimum level to keep." },
  "floor": { text: "The minimum cash level the business wants to keep." },
  "ai forecast": { text: "The AI's estimate for the end of the period, from the pipeline and history." },
  "period end": { text: "Expected cash at the end of the period." },
  "margin": { text: "Gross profit as a share of revenue." },
  "visits": { text: "Customer visits checked in during the period." },
  "visit to rfq": { text: "Share of visits followed by a customer RFQ.", how: "Follows the same visits through the funnel, so it stays at or below 100%." },
  "rfq to quote": { text: "Share of customer RFQs that received a quotation." },
  "quoted rfq to po": { text: "Share of quoted RFQs that became a PO." },
  "quote win rate": { text: "Share of decided quotations that were accepted.", how: "Accepted divided by accepted plus lost." },
  "open tickets": { text: "Service tickets not yet closed." },
  "at risk / past sla": { text: "Open tickets close to their SLA deadline, and those already past it." },
  "first-time fix": { text: "Share of repairs fixed on the first visit, with no repeat failure within 30 days." },
  "repeat failures": { text: "Machines that failed again within 30 days of a repair." },
  "avg resolution": { text: "Average time from a ticket being opened to it being resolved." },
  "avg first response": { text: "Average time from a ticket being opened to the first response." },
  "avg response": { text: "Average time from a ticket being opened to the first response." },
  "accounts": { text: "Customers where a competitor's equipment is installed." },
  "competitor units": { text: "Competitor machines known to be installed at your customers." },
  "open quotations": { text: "Quotations not yet accepted, lost or expired, with their total value." },
  "purchase orders": { text: "Open purchase orders to suppliers, with their total value." },
  "deliveries": { text: "Customer orders not yet delivered." },
  "collections this period": { text: "Customer payments received in the period." },
  "receivables": { text: "Unpaid sales invoices, and how much of that is overdue." },
  "payables": { text: "Unpaid supplier invoices, and how much is due in the next 30 days." },

  // ---- Service ----
  "service tickets": { text: "Service tickets in the period." },
  "tickets": { text: "Service tickets in the period." },
  "tickets handled": { text: "Tickets this person worked on in the period." },
  "tasks done": { text: "Tasks completed in the period." },
  "tasks completed": { text: "Share of tasks completed in the period." },

  // ---- Finance ----
  "cash in the books": { text: "Cash and bank balances in the general ledger." },
  "cash in bank and on hand": { text: "Cash and bank balances in the general ledger." },
  "owed to us": { text: "Unpaid sales invoices." },
  "owed to us by customers": { text: "Unpaid sales invoices." },
  "we owe suppliers": { text: "Unpaid supplier invoices." },
  "overdue": { text: "Amounts or items past their due date." },
  "matched": { text: "Bank lines matched to a receipt, payment or journal." },

  // ---- HR and payroll ----
  "present": { text: "People with a clock-in today, on time or late." },
  "absent": { text: "People with no clock-in and no approved leave today." },
  "on leave": { text: "People on approved leave today." },
  "no record yet": { text: "People with no attendance record yet today." },
  "days present": { text: "Days with a clock-in this month, including late days." },
  "times late": { text: "Clock-ins after the shift start plus the grace minutes in the attendance policy." },
  "hours worked": { text: "Hours between clock-in and clock-out, added up for the period." },
  "gross pay": { text: "Pay before deductions: basic pay, allowances, overtime, commissions and reimbursements." },
  "net pay": { text: "Pay after statutory contributions, tax and other deductions." },
  "statutory and tax": { text: "Government contributions and withholding tax deducted in the run." },
  "contributions and tax": { text: "Government contributions and withholding tax deducted in the run." },
  "reimbursements and commissions": { text: "Approved expense reimbursements and commissions paid through payroll." },
  "commissions and reimbursements": { text: "Approved commissions and expense reimbursements paid through payroll." },
  "employees flagged": { text: "Employees whose pay differs between the platform and the current payroll tool by more than the allowed amount." },
  "net pay, platform": { text: "Net pay calculated by JB Elite One for the parallel run." },
  "net pay, current tool": { text: "Net pay from the payroll tool used today, for comparison." },

  // ---- Expenses ----
  "to review": { text: "Claims the AI or a rule flagged for a person to check." },
  "advances to release": { text: "Approved cash advances not yet paid out." },
  "overdue advances": { text: "Cash advances not liquidated by the cutoff." },
  "drafts": { text: "Claims saved but not yet submitted." },
  "waiting for approval": { text: "Submitted claims waiting for a decision." },
  "approved, to be paid in payroll": { text: "Approved claims that will be reimbursed in the next payroll." },
  "open advances": { text: "Cash advances not yet fully liquidated." },
  "due within 5 days": { text: "Open advances whose liquidation cutoff is within 5 days." },
  "past the cutoff": { text: "Open advances past their liquidation cutoff." },
  "advanced": { text: "Amount given as a cash advance." },
  "liquidated with receipts": { text: "Part of the advance covered by approved receipts." },
  "returned or deducted": { text: "Part of the advance returned in cash or deducted from pay." },
  "still to liquidate": { text: "Part of the advance not yet covered by receipts, returns or deductions." },

  // ---- Marketing ----
  "credits left": { text: "BloomEngage and BloomConnect usage credits remaining." },
  "used this month": { text: "Credits used since the start of the month." },
  "projected run-out": { text: "When credits run out at the current rate of use." },
  "reload pack": { text: "Credits added by one reload, and its price." },
};

const norm = (s) => String(s || "").toLowerCase()
  .replace(/\(.*?\)/g, "").replace(/\s+in\s+\d+\s+days$/, "").replace(/[.:]+$/, "").replace(/\s+/g, " ").trim();

/** Explanation for a label, or null. Tries the full label, then the part before a comma ("Net pay, June" -> "net pay"). */
export function glossFor(label) {
  if (!label || typeof label !== "string") return null;
  const k = norm(label);
  return G[k] || G[k.split(",")[0].trim()] || (k.startsWith("deals not updated") ? G["deals not updated"] : null);
}

export default G;
