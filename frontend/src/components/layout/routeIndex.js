/**
 * The page index behind search (Cmd+K and the phone Search tab). Every page a person can open is listed here with a
 * title, the module it lives in, and the words people use for it. Static entries mirror each module's routes and section
 * tabs (keep them in step when a tab is added); dynamic entries (rules, help guides, tax forms, ledger accounts) are
 * fetched when search opens. Everything is filtered by the signed-in user's access before it is shown.
 */
import { brandFor } from "@/lib/brand";
import { companyToday, withoutFeatureIds } from "@/lib/format";

// [path, title, keywords]. `when` limits an entry to a role check.
const M = {
  dashboard: [
    ["/dashboard", "Overview", "ceo dashboard headline digest ask forecast cash health"],
  ],
  sales: [
    ["/sales", "Sales pipeline", "deals opportunities board kanban stages funnel crm leads"],
    ["/sales/quotations", "Quotations", "quotes quote price offer proposals quotation"],
    ["/sales/quotations/new", "New quotation", "create quote build quote price list discount"],
    // each quotation's PDF and print view (/sales/quotations/:id/print) open from the quotation itself
    ["/sales/quotations", "Quotation PDF and print", "print pdf download quotation document paper terms payment vat validity signature conforme"],
    ["/sales", "Why deals were lost (loss report)", "loss report lost reasons price competitor timing no budget win rate lost deals"],
    ["/sales/customers", "Customers", "clients accounts companies contacts crm"],
    ["/sales/equipment", "Equipment due", "installed machines replacement renewal upsell due"],
    ["/connect/chats", "BloomConnect chats", "bloomconnect bloom connect chats inbox messages whatsapp conversations reply customers"],
    ["/connect/contacts", "BloomConnect contacts", "bloomconnect bloom connect contacts people leads whatsapp numbers"],
    ["/sales?bloom=engage", "Bloom Engage", "campaigns outbound outreach linkedin messaging"],
  ],
  field: [
    ["/field", "Customer visits", "check in check-in minutes sales calls reps itinerary"],
    ["/field/map", "Customer heat map", "territory map coverage gps locations"],
    ["/field/matching", "Visit-to-PO matching", "purchase order visit match windfall worked"],
    ["/field/targets", "Fieldwork targets", "visit targets quota goals reps"],
  ],
  inventory: [
    ["/inventory", "Stock", "stock levels sku items warehouse reservations on hand"],
    ["/inventory/movements", "Movements", "stock movements in out transfer ledger history"],
    ["/inventory/alerts", "Reorder alerts", "low stock reorder shortage min level"],
  ],
  purchasing: [
    ["/purchasing", "Requests", "purchase requests requisition buy"],
    ["/purchasing/rfqs", "Supplier RFQs", "request for quotation supplier quotes bids"],
    ["/purchasing/orders", "Purchase orders", "po orders suppliers receiving"],
    ["/purchasing/invoices", "Supplier invoices", "supplier invoices bills payable three way match"],
    ["/purchasing/suppliers", "Suppliers", "supplier list vendors contacts add supplier"],
    ["/purchasing/scorecards", "Scorecards", "supplier rating performance reliability"],
  ],
  logistics: [
    ["/logistics", "Orders", "sales orders committed date delivery status"],
    ["/logistics/shipments", "Shipments", "tracking courier freight carrier arrival"],
    ["/logistics/payments", "Payments", "order payments deposits collected"],
  ],
  finance: [
    ["/finance", "Summary", "accounting overview home books cash position"],
    ["/finance/insights", "Insights", "cash forecast 13 weeks analyst charts"],
    ["/finance/bank-accounts", "Bank and cash accounts", "banks cash balances accounts"],
    ["/finance/receipts", "Receipts", "customer payments received collections money in"],
    ["/finance/payments", "Payments", "supplier payments money out pay bills"],
    ["/finance/transfers", "Transfers", "move money between accounts"],
    ["/finance/bank-reconciliations", "Bank reconciliations", "statement match unmatched bank lines reconcile"],
    ["/finance/customers", "Customer balances", "customer balances receivable accounts"],
    ["/finance/sales-invoices", "Sales invoices", "ar receivables invoices billing aged overdue collections"],
    ["/finance/sales-invoices/new", "New sales invoice", "create invoice bill customer"],
    ["/finance/suppliers", "Suppliers", "vendors payables parties"],
    ["/finance/purchase-invoices", "Purchase invoices", "ap payables bills supplier invoices aged"],
    ["/finance/journal-entries", "Journal entries", "ledger postings gl debits credits"],
    ["/finance/journal-entries?view=adjust", "Adjustments", "manual journal adjusting entry approval"],
    ["/finance/journal-entries?view=tb", "Trial balance", "tb accounts balances debit credit"],
    ["/finance/fixed-assets", "Fixed assets", "depreciation equipment asset register"],
    ["/finance/notes", "Credit and debit notes", "credit memo debit memo refund adjustment"],
    ["/finance/reports", "Reports", "all finance reports list"],
    ["/finance/statements", "Financial statements", "profit and loss p&l income statement balance sheet cash flow"],
    ["/finance/budget", "Budget and segments", "budget against actual spending variance product line"],
    ["/finance/tax-forms", "Tax forms (BIR)", "bir filing returns withholding vat"],
    ["/finance/tax-forms?tab=register", "Withholding register", "2307 ewt expanded withholding payee"],
    ["/finance/tax-forms?tab=details", "Company tax details", "tin rdo registered address bir company details"],
    ["/finance/settings", "Settings", "chart of accounts periods closed lock date customize tabs"],
    ["/finance/settings?view=coa", "Chart of accounts", "accounts coa codes"],
    ["/finance/settings?view=periods", "Accounting periods", "closed periods lock date year end"],
  ],
  expenses: [
    ["/expenses", "My claims", "expense claims reimbursement receipts"],
    ["/expenses/new", "New expense claim", "submit claim receipt ocr reimburse"],
    ["/expenses/approvals", "Approvals and team", "approve team expenses claims"],
    ["/expenses/advances", "Advances and petty cash", "cash advance petty cash fund"],
    ["/expenses/review", "Review queue", "audit flagged claims check", "seesAll"],
    ["/expenses/liquidation", "Liquidation", "liquidate advance settle", "seesAll"],
  ],
  hr: [
    ["/hr", "Overview", "people hub overview headcount who is in today flagged clock-ins leave overtime waiting payroll held inputs contracts probations ending"],
    ["/hr/employees", "Employees", "staff people directory records"],
    ["/hr/employees?ending=30", "Contracts and probations ending", "probation end contract end renewal regularisation"],
    ["/hr/org", "Org chart", "organisation reporting lines structure"],
    ["/hr/attendance", "Attendance", "daily board clock in out time late absent"],
    ["/hr/attendance/flagged", "Flagged clock-ins", "flagged clock in outside office area location photo face check"],
    ["/hr/attendance/summary", "Monthly attendance summary", "attendance month report hours"],
    ["/hr/geofences", "Geofences", "office area location fence clock in radius"],
    ["/hr/leave", "Leave and overtime", "vacation sick leave ot requests"],
    ["/hr/payroll", "Payroll runs", "pay run salary 13th month compute approve"],
    ["/hr/payslips", "Payslips", "payslip gross pay deduction net pay contribution employee pay"],
    ["/hr/payslip-items/earnings", "Payslip earnings items", "basic pay overtime allowance commission earnings items default account"],
    ["/hr/payslip-items/deduction", "Payslip deduction items", "sss philhealth pagibig withholding tax deduction items employee share"],
    ["/hr/payslip-items/contribution", "Payslip contribution items", "employer contribution items employer share cost"],
    ["/hr/expense-claims", "Expense claims (People Hub)", "employee expense claims reimbursement payer paid by"],
    ["/hr/payroll-reports", "Payroll reports", "payslip summary employee statement totals by item"],
    ["/hr/payroll-reports/summary-employee", "Payslip summary by employee", "payroll report employee totals gross net per person"],
    ["/hr/payroll-reports/summary-period", "Payslip summary by period", "payroll report period totals"],
    ["/hr/payroll-reports/items", "Payslip totals by item", "payroll report items earnings deductions contributions"],
    ["/hr/skills", "Skills and training", "certifications training matrix"],
    ["/hr/recruitment", "Recruitment", "hiring candidates jobs applicants"],
    ["/hr/assets", "Assets and requests", "company assets laptops equipment admin requests"],
    ["/hr/parallel", "Parallel run", "payroll compare old system tool"],
    ["/hr/statutory", "Statutory reports", "sss philhealth pagibig bir contributions"],
  ],
  kpi: [
    ["/kpi", "Dashboard", "scoreboard kpis targets scores departments"],
    ["/kpi/people", "People", "individual scores team performance"],
    ["/kpi/targets", "KPI targets", "kpi targets goals set"],
    ["/kpi/funnel", "Funnel", "conversion sales funnel"],
    ["/kpi/commissions", "Commissions", "commission runs payouts"],
    ["/kpi/performance", "Performance", "performance review ratings"],
    ["/kpi/incentives", "Incentive report", "incentives bonus print"],
  ],
  intel: [
    ["/intel", "Forecast", "revenue forecast predictions radar"],
    ["/intel/deals", "Closing probability", "win chance deals likelihood"],
    ["/intel/shortfalls", "Shortfalls", "gap to target actions"],
    ["/intel/cross-sell", "Cross-sell", "upsell opportunities leads"],
    ["/intel/competitors", "Competitors", "rivals market watch"],
    ["/intel/comparison", "Comparison", "compare competitors products price"],
    ["/intel/markets", "Markets", "market signals prices feed fx"],
    ["/intel/targets", "Radar targets", "intelligence targets goals"],
    ["/intel/briefs", "Briefs", "daily brief summary report"],
  ],
  marketing: [
    ["/marketing", "Campaigns", "bloom campaigns outreach"],
    ["/marketing/inbound", "Inbound", "website leads incoming inquiries"],
    ["/marketing/leads", "Leads", "possible match attach website bloom"],
    ["/marketing/credits", "Credits and licence", "bloom credits balance licence"],
  ],
  comms: [
    ["/comms", "Inbox", "email messages mail rfq inbound"],
    ["/comms/tasks", "Tasks", "to do todo follow up my tasks"],
  ],
  support: [
    ["/support", "Conversations", "teams chats clients messages"],
    ["/support/tickets", "Client tickets", "client tickets issues"],
    ["/support/knowledge", "Knowledge", "knowledge base answers faq"],
  ],
  service: [
    ["/service", "Service tickets", "service tickets repair faults", "manager"],
    ["/service/map", "Dispatch and map", "dispatch engineers assign map jobs", "manager"],
    ["/service/work-orders", "Work orders", "jobs engineers check in report"],
    ["/service/pm", "PM and contracts", "preventive maintenance schedule contracts", "manager"],
    ["/service/metrics", "Metrics", "sla response time first fix", "manager"],
    ["/service/machines", "Machines", "fleet serial diagnosis installed", "manager"],
    ["/service/assistant", "Service assistant", "ai manuals diagnose help engineer"],
    ["/service/my", "My jobs", "assigned jobs today engineer", "engineer"],
    ["/service/tickets", "Service tickets", "service tickets", "engineer"],
  ],
  admin: [
    ["/admin/users", "Users", "accounts people access invite deactivate"],
    ["/admin/roles", "Roles", "permissions rbac access rights"],
    ["/admin/rules", "Rules and approvals", "authority matrix limits workflows"],
    ["/admin/templates", "Report templates", "templates builder forms fields ziptags report daily activity sop"],
    ["/admin/audit", "Audit trail", "log history who changed"],
    ["/admin/import", "Data import", "upload csv excel load"],
    ["/admin/custom-fields", "Custom fields", "extra fields customers suppliers invoices add column"],
    ["/admin/fx", "Exchange rates", "currency fx rates"],
    ["/admin/jobs", "Jobs", "background scheduled tasks"],
    ["/admin/integrations", "Integrations", "microsoft teams graph bloom connectors keys"],
    ["/admin/ai", "AI usage", "tokens cost models"],
    ["/admin/broadcast", "Announce", "announcement message everyone broadcast"],
  ],
  ai: [
    ["/assistant", "Chat", "ask assistant questions chatbot"],
    ["/ai/reviews", "AI review queue", "approve ai actions pending human review"],
  ],
  approvals: [
    ["/approvals", "Approvals", "sign off requests waiting yes no pending"],
  ],
};

/** The title a module's section tab goes by ("/expenses/approvals" -> "Approvals and team"), for the breadcrumb. */
export function pageTitle(path) {
  for (const items of Object.values(M)) {
    const hit = items.find(([to]) => to === path);
    if (hit) return hit[1];
  }
  return "";
}

// Pages that belong to nobody's module: always available.
const OWN = [
  ["home", "/home", "Home", "feed posts stories today clock composer"],
  ["home", "/home", "Find in feed", "find search filter feed posts customer person tag dates anything about"],
  ["home", "/team/day-check", "Day check", "sop compliance who followed the process itinerary clock in out stories reports managers team day", "dayCheck"],
  ["home", "/team/ranking", "Team ranking", "ranking leaderboard points top performers team scores gamification", "dayCheck"],
  ["home", "/team/matrix", "Sales x Activity matrix", "matrix quota achievers underutilized hard workers target achievement activity points managers", "dayCheck"],
  ["home", "/team/monitoring", "Monitoring sheet", "planned itinerary versus actual activity monitoring sheet export managers team", "dayCheck"],
  ["home", "/templates/grid", "Report grid", "report grid table posts of a template columns export excel csv"],
  ["home", "/templates", "report templates forms daily activity report sales activity service report meeting minutes recently used"],
  ["home", "/itinerary", "Itinerary", "plan my day daily itinerary schedule visits meetings activities submit sop"],
  ["home", "/today", "Today", "my day first screen what needs me numbers shortcuts my department team workload kpis late"],
  ["home", "/today/studio", "Lead studio", "generated dashboard my view build a dashboard summary leads"],
  ["me", "/account/work", "My work", "my space hr my details overview record assets skills"],
  ["me", "/account/work/attendance", "Attendance clock", "clock in out my attendance time"],
  ["me", "/account/work/leave", "Leave", "my leave vacation request"],
  ["me", "/account/work/overtime", "Overtime", "my overtime ot request"],
  ["me", "/account/work/payslips", "Payslips", "my pay payroll salary slip"],
  ["me", "/account/work/requests", "Requests", "my admin requests certificate"],
  ["me", "/account/work/expenses", "My expenses", "my expense claims cash advances reimbursement receipts"],
  ["me", "/account/work/kpis", "My KPIs", "my score targets"],
  ["help", "/help", "Guides", "help center how to documentation"],
  ["help", "/help?welcome=1", "Replay getting started", "onboarding welcome first login setup photo theme permissions two-factor tour start again"],
  ["notifications", "/notifications", "Notifications", "alerts inbox unread bell"],
  ["account", "/account/settings", "Account settings", "settings profile photo password security"],
  ["account", "/account/settings", "Sounds and haptics", "sound blip vibration feedback"],
  ["account", "/account/settings", "Password", "change password sign in security"],
  ["account", "/account/settings", "Passkeys", "passkey face id fingerprint windows hello confirm it's you clock in out"],
  ["account", "/account/settings", "Two-factor sign-in", "mfa 2fa authenticator security"],
  ["account", "/account/settings", "Appearance", "theme dark light mode display"],
  ["account", "/account/settings", "Theme", "dark light auto appearance"],
  ["account", "/account/settings", "Motion and effects", "animation reduce motion glass blur effects off light full auto"],
  ["account", "/account/settings", "Menu", "sidebar compact normal branched navigation"],
  ["account", "/account/settings", "Background", "dot grid ghost fibers admin background"],
  ["account", "/account/settings", "Privacy and location", "clock in photo location notice consent"],
  ["account", "/account/settings", "Linked Microsoft account", "microsoft sign in teams outlook calendar link unlink work account send as me morning brief"],
  ["account", "/account/settings", "Connected apps", "personal access token mcp claude chatgpt cursor connect assistant server address revoke"],
  ["account", "/account/settings", "Notification settings", "email phone alerts push preferences"],
];

const EXTRA_BRAND = {
  notifications: { name: "Notifications", plain: "" },
  account: { name: "Account", plain: "Settings" },
};

const ROLE_CHECKS = {
  seesAll: (c) => c.roles.some((r) => ["finance_manager", "accountant", "super_admin", "ceo"].includes(r)),
  manager: (c) => c.can("service", "approve"),
  engineer: (c) => !c.can("service", "approve"),
  // P25: the server says who may open the Day check (/auth/me `day_check`: HR and department heads)
  dayCheck: (c) => canDayCheck(c.can, c.user),
};

export const canDayCheck = (can, user) => (typeof user?.day_check === "boolean" ? user.day_check
  : can("hr") || ["field", "service", "sales"].some((m) => can(m, "approve")));

const words = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9&]+/g, " ").trim();

/** One searchable entry. `names` are the module's brand and plain names; `keys` the keywords. */
export function makeEntry({ to, title, module, group, keys = "", extra = "", dynamic = false, icon }) {
  const b = module ? brandFor(module, "") : { name: "", plain: "" };
  const brand = EXTRA_BRAND[module] || b;
  const names = [brand.name, brand.plain].filter(Boolean);
  return {
    id: `${to}|${title}`, to, title, module, group, dynamic, icon,
    sub: group === "Modules" ? (brand.plain && brand.plain !== brand.name ? brand.plain : brand.blurb || "") : names.length ? (brand.plain && brand.plain !== brand.name ? `${brand.name} · ${brand.plain}` : brand.name) : "",
    // the module's brand and plain names match only its door entry, else every sub-page would match "payroll" or "marketing"
    tw: words(title), nw: words(group === "Modules" ? names.join(" ") : ""), kw: words(`${keys} ${extra}`),
  };
}

/** The static entries this person may open. */
export function staticEntries({ modules, can, roles, user }) {
  const open = new Set((modules || []).map((m) => m.key));
  const ctx = { can, roles: roles || [], user };
  const out = [];
  Object.entries(M).forEach(([module, items]) => {
    if (module !== "admin" && !open.has(module)) return;
    if (!can(module)) return;
    const brand = brandFor(module, "");
    // the module's own door first, under its brand name
    out.push(makeEntry({ to: items[0][0], title: brand.name || items[0][1], module, group: "Modules", keys: `${brand.plain} ${brand.blurb} ${items[0][2]}`, icon: module }));
    items.forEach(([to, title, keys, when], i) => {
      if (when && !ROLE_CHECKS[when]?.(ctx)) return;
      if (module === "ai" && to === "/assistant") { out.push(makeEntry({ to, title: "JB AI chat", module, group: "Pages", keys, icon: module })); return; }
      out.push(makeEntry({ to, title, module, group: "Pages", keys, icon: module }));
    });
  });
  OWN.forEach(([module, to, title, keys, when]) => (when && !ROLE_CHECKS[when]?.(ctx)) || out.push(makeEntry({ to, title, module, group: module === "me" ? "My work" : "Pages", keys, icon: module })));
  return out;
}

/** Entries made from fetched data. */
export const ruleEntries = (items) => (items || []).map((r) => makeEntry({
  to: `/admin/rules/${r.id}`, title: withoutFeatureIds(r.label) || r.id, module: "admin", group: "Rules", keys: `rule ${r.id.replace(/_/g, " ")} ${r.category || ""} ${withoutFeatureIds(r.description)}`, dynamic: true,
}));

export const guideEntries = (items) => (items || []).map((g) => makeEntry({
  to: `/help/${g.slug}`, title: g.title, module: "help", group: "Help guides", keys: `guide how to ${g.summary || ""}`, dynamic: true,
}));

export function taxEntries(catalog) {
  if (!catalog?.items) return [];
  const today = companyToday();
  const byForm = {};
  catalog.items.forEach((r) => { (byForm[r.form] ||= []).push(r); });
  return (catalog.forms || []).map((f) => {
    const rows = byForm[f.form] || [];
    const next = rows.find((r) => r.status !== "filed" && r.due_date >= today) || rows.find((r) => r.status !== "filed") || rows[rows.length - 1];
    if (!next) return null;
    return makeEntry({
      to: `/finance/tax-forms/${f.form}/${next.period}`, title: `BIR ${f.form}`, module: "finance", group: "Tax forms",
      keys: `${f.title} ${f.what || ""} ${f.who || ""} tax form bir ${f.form}`, extra: next.period_label, dynamic: true,
    });
  }).filter(Boolean);
}

export const accountEntries = (items) => (items || []).slice(0, 300).map((a) => makeEntry({
  to: `/finance/accounts/${a.code}`, title: `${a.code} ${a.name}`, module: "finance", group: "Ledger accounts", keys: "general ledger account transactions", dynamic: true,
}));

/* ---------- ranking ---------- */

function lev(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let best = i;
    for (let j = 1; j <= b.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (cur[j] < best) best = cur[j];
    }
    if (best > max) return max + 1;
    prev = cur;
  }
  return prev[b.length];
}

const isSubsequence = (q, w) => { let i = 0; for (const c of w) if (c === q[i] && ++i === q.length) return true; return false; };

/** How well one query word matches one word, 0 for no match. */
function wordScore(q, w) {
  if (w === q) return 100;
  if (w.startsWith(q)) return 85;
  if (q.length >= 3 && w.includes(q)) return 55;
  if (q.length >= 4) {
    const max = q.length >= 7 ? 2 : 1;
    if (lev(q, w.slice(0, q.length), max) <= max) return 45;
    if (lev(q, w, max) <= max) return 40;
  }
  if (q.length >= 4 && q.length <= w.length && isSubsequence(q, w)) return 18;
  return 0;
}

const best = (q, list) => { let b = 0; for (const w of list) { const s = wordScore(q, w); if (s > b) b = s; if (b === 100) break; } return b; };

// Little words that match half the index ("in" hits "invoice") and say nothing about the page wanted.
const STOP = new Set(["a", "an", "the", "in", "on", "of", "to", "for", "and", "my", "me", "at", "is", "i", "do", "how"]);

/** Rank entries for a query. One or two words must all match; longer queries may miss one word (a typo or a filler).
 * With `scored` the result is [{ e, score }] so callers can order whole sections by their best hit. */
export function rank(entries, query, recent = [], scored = false) {
  const all = words(query);
  if (!all) return [];
  const kept = all.split(" ").filter((w) => !STOP.has(w));
  const qs = kept.length ? kept : all.split(" ");
  const q = qs.join(" ");
  const out = [];
  for (const e of entries) {
    const tw = e.tw.split(" "), nw = e.nw.split(" "), kw = e.kw.split(" ");
    let total = 0;
    let hit = 0;
    for (const t of qs) {
      const s = Math.max(best(t, tw), best(t, nw) * 0.6, best(t, kw) * 0.5);
      if (s) { hit += 1; total += s; }
    }
    // every word matching beats some words matching; a lone stray word ("matrix" for "authority matrix") is not enough
    if (!hit || hit < (qs.length <= 2 ? qs.length : qs.length - 1)) continue;
    let score = total / qs.length + (hit === qs.length ? 100 : 0);
    if (e.dynamic) score -= e.group === "Rules" ? 40 : 16;  // rules and guides sit below the pages people use
    else if (e.group !== "Modules") score += 20;
    if (e.tw.startsWith(q)) score += 30;
    else if (e.tw.includes(q)) score += 15;
    if (e.group === "Modules") score += 6;
    const r = recent.indexOf(e.to);
    if (r >= 0) score += 12 - r;
    out.push({ e, score });
  }
  out.sort((a, b) => b.score - a.score || a.e.title.length - b.e.title.length);
  return scored ? out : out.map((x) => x.e);
}
