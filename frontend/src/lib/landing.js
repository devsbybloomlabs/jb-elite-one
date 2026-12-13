/**
 * P21: the one map from role to where the person lands after sign-in and which module the phone's second tab opens.
 * App.js (the index route) and BottomBar both read it, so landing and the phone tab never disagree.
 *
 * LANDING: role -> path. The first role the person holds that is listed wins; a path is used only when the person can
 * open the module behind it (`module`), otherwise they land on Home. Roles get their own first screen as P21 A to D
 * land (rep /today, department heads "My department today", HR the People Hub overview, CEO Command Deck); until then
 * a role stays on Home.
 */

// What each role reaches for first on the phone's bottom bar. A role's own place wins; otherwise the first of
// FIRST_PICKS the person can open.
export const ROLE_FIRST = [
  ["ceo", "dashboard"], ["super_admin", "dashboard"],
  ["finance_manager", "finance"], ["accountant", "finance"],
  ["hr_officer", "hr"],
  ["purchasing_manager", "purchasing"], ["purchasing_officer", "purchasing"],
  ["logistics_manager", "logistics"], ["logistics_officer", "logistics"],
  ["service_manager", "service"], ["service_engineer", "service"],
  ["sales_manager", "sales"], ["sales_rep", "field"],
];
// No role match: the first working module the person can open. Sign-off and The Desk come last because nearly
// everyone can open them, so they would otherwise hide the module the person actually works in.
export const FIRST_PICKS = ["sales", "field", "dashboard", "finance", "hr", "purchasing", "logistics", "service", "inventory", "approvals", "comms"];

// [role, {path, module}]: where the person lands. A role not listed falls through to HOME. Listed in the same order
// as the server's screen priorities (today/registry: CEO 0, department heads 10, HR 20, staff 50), so a person with
// two roles lands where /api/today would show them.
export const LANDING = [
  ["ceo", { path: "/dashboard", module: "dashboard" }],  // P24 (FLOW-1): the CEO opens on Command Deck
  // P21 B: department heads land on "Your department today"; their phone tab stays their module (ROLE_FIRST)
  ["sales_manager", { path: "/today", module: "sales" }],
  ["service_manager", { path: "/today", module: "service" }],
  ["purchasing_manager", { path: "/today", module: "purchasing" }],
  ["logistics_manager", { path: "/today", module: "logistics" }],
  ["finance_manager", { path: "/today", module: "finance" }],
  // P21 C: HR lands on People Hub's Overview
  ["hr_officer", { path: "/hr", module: "hr" }],
  ["sales_rep", { path: "/today" }],  // P21 A: the rep's day
  ["service_engineer", { path: "/today", module: "service" }],  // P27 (FLOW3-4): the engineer's day is their jobs
];
export const HOME = "/home";

/** The module the phone's second tab opens for this person. */
export function primaryModule(modules, roles, can) {
  const keys = new Set((modules || []).map((m) => m.key));
  const own = ROLE_FIRST.find(([r, k]) => (roles || []).includes(r) && keys.has(k));
  if (own) return own[1];
  return FIRST_PICKS.find((k) => keys.has(k) && can(k)) || (modules || []).find((m) => m.key !== "ai" && m.key !== "admin")?.key;
}

/** Where this person lands after sign-in (the index route). A saved Lead studio first screen wins (it shows on /today). */
export function landingPath(roles, can, firstView = false) {
  if (firstView) return "/today";
  const hit = LANDING.find(([r, l]) => (roles || []).includes(r) && (!l.module || can(l.module)));
  return hit ? hit[1].path : HOME;
}
