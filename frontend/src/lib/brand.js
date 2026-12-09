/**
 * JB Elite One's own names for its parts (P14A). One mapping: module key -> { name, plain, blurb }.
 * `name` is what the sidebar, breadcrumb, command palette and page titles show; `plain` is the ordinary name kept as a
 * small subtitle or tooltip so nobody gets lost; `blurb` is one line on what it is for.
 * The backend labels in backend/app/core/rbac.py (MODULES) carry the same names; keep the two in step.
 * Keys are the module keys from /auth, plus the app pages that are not RBAC modules: home, me, help.
 */
export const BRAND = {
  home: { name: "Home Base", plain: "Home", blurb: "Your day in one place: clock in, today's list and what the team posted." },
  dashboard: { name: "Command Deck", plain: "CEO Dashboard", blurb: "The CEO's live view of sales, cash, operations and people." },
  kpi: { name: "Scoreboard", plain: "KPI & Commissions", blurb: "Targets, scores, incentives and commission runs." },
  intel: { name: "Radar", plain: "Intelligence", blurb: "Forecasts, cross-sell leads, competitors and market signals." },
  approvals: { name: "Sign-off Desk", plain: "Approvals", blurb: "Requests waiting for your yes or no." },
  ai: { name: "JB AI", plain: "AI Assistant", blurb: "The AI's work that a person has to confirm." },
  sales: { name: "Deal Room", plain: "Sales & CRM", blurb: "Customers, pipeline, pricing and quotations." },
  field: { name: "Fieldwork", plain: "Field Sales", blurb: "Visits, check-ins, minutes and the territory map." },
  marketing: { name: "Spotlight", plain: "Marketing", blurb: "Leads, campaigns and Bloom credits." },
  comms: { name: "The Desk", plain: "Inbox & Tasks", blurb: "Every email and message, sorted, plus your tasks." },
  support: { name: "Care Line", plain: "Client Support", blurb: "Client chats on Teams and the tickets they open." },
  service: { name: "Service Bay", plain: "Service", blurb: "Tickets, dispatch, work orders and preventive maintenance." },
  inventory: { name: "Stockroom", plain: "Inventory", blurb: "Stock levels, reservations and movements." },
  purchasing: { name: "Sourcing", plain: "Purchasing", blurb: "Suppliers, purchase orders and receiving." },
  logistics: { name: "Freight Hub", plain: "Logistics", blurb: "Orders, shipments and delivery dates." },
  finance: { name: "Treasury", plain: "Finance", blurb: "Invoices, payments, bank, books and reports." },
  expenses: { name: "Expenses", plain: "Expenses", blurb: "Claims, cash advances and petty cash." },
  hr: { name: "People Hub", plain: "HR & Payroll", blurb: "Employees, attendance, leave and payroll." },
  me: { name: "Account", plain: "Account", blurb: "Your own attendance, leave, payslips and details, plus your account settings." },
  admin: { name: "Control Room", plain: "Super Admin", blurb: "Users, roles, rules, jobs and the audit trail." },
  help: { name: "Help Desk", plain: "Help", blurb: "Step-by-step guides and answers." },
};

/** The brand entry for a module key, or a neutral one built from the fallback label. */
export const brandFor = (key, fallback = "") => BRAND[key] || { name: fallback, plain: fallback, blurb: "" };

/** The name to show for a module key. */
export const brandName = (key, fallback = "") => brandFor(key, fallback).name;

/** The plain name only when it differs from the brand name (so "Expenses" gets no subtitle). */
export const plainOf = (key) => {
  const b = BRAND[key];
  return b && b.plain !== b.name ? b.plain : "";
};

/** "Command Deck (CEO Dashboard)" for places with no room for a subtitle. */
export const brandWithPlain = (key, fallback = "") => {
  const p = plainOf(key);
  return p ? `${brandName(key, fallback)} (${p})` : brandName(key, fallback);
};
