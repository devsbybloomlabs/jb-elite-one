import {
  BarChart3, Bot, Boxes, CheckSquare, CircleDollarSign, Coins, Ellipsis, Gauge, Headset, Inbox, LayoutGrid, Lightbulb, MapPin, Megaphone, Package,
  Receipt, Settings, Shield, ShoppingCart, Target, TrendingUp, Truck, Users, Wrench,
} from "lucide-react";
import BloomMark from "@/components/bloom/BloomMark";

export const MODULE_META = {
  dashboard: { icon: LayoutGrid, path: "/dashboard" },
  sales: { icon: BarChart3, path: "/sales" },
  field: { icon: MapPin, path: "/field" },
  inventory: { icon: Boxes, path: "/inventory" },
  purchasing: { icon: ShoppingCart, path: "/purchasing" },
  logistics: { icon: Truck, path: "/logistics" },
  finance: { icon: Coins, path: "/finance" },
  expenses: { icon: Receipt, path: "/expenses" },
  hr: { icon: Users, path: "/hr" },
  kpi: { icon: Target, path: "/kpi" },
  service: { icon: Wrench, path: "/service" },
  intel: { icon: Lightbulb, path: "/intel" },
  marketing: { icon: Megaphone, path: "/marketing" },
  connect: { icon: BloomMark, path: "/connect" }, // not an RBAC module: BloomConnect, shown with sales or marketing
  comms: { icon: Inbox, path: "/comms" },
  support: { icon: Headset, path: "/support" },
  ai: { icon: Bot, path: "/assistant" },
  approvals: { icon: CheckSquare, path: "/approvals" },
  admin: { icon: Shield, path: "/admin" },
};

export const modulePath = (key) => MODULE_META[key]?.path || "/home";

// Sidebar sections. Each groups modules; a section renders only when the user can open one of them.
export const NAV_SECTIONS = [
  { key: "overview", label: "Overview", icon: Gauge, modules: ["dashboard", "kpi", "intel", "approvals", "ai"] },
  { key: "sales", label: "Sales", icon: TrendingUp, modules: ["sales", "field", "marketing", "connect"] },
  { key: "communication", label: "Communication", icon: Inbox, modules: ["comms", "support"] },
  { key: "operations", label: "Operations", icon: Package, modules: ["inventory", "purchasing", "logistics", "service"] },
  { key: "finance", label: "Finance", icon: CircleDollarSign, modules: ["finance", "expenses"] },
  { key: "people", label: "People", icon: Users, modules: ["hr"] },
  { key: "system", label: "System", icon: Settings, modules: ["admin"] },
];

/** The person's modules plus the pages that ride on them: BloomConnect for anyone with Deal Room or Spotlight. */
export function withVirtual(modules) {
  const list = modules || [];
  const has = (k) => list.some((m) => m.key === k);
  return (has("sales") || has("marketing")) && !has("connect") ? [...list, { key: "connect", label: "BloomConnect" }] : list;
}

// Builds the sections for this user's modules ({key, label} from /auth). Modules no section lists go under "More".
export function buildSections(modules) {
  const byKey = Object.fromEntries(withVirtual(modules).map((m) => [m.key, m]));
  const listed = new Set(NAV_SECTIONS.flatMap((s) => s.modules));
  const sections = NAV_SECTIONS
    .map((s) => ({ ...s, items: s.modules.filter((k) => byKey[k]).map((k) => byKey[k]) }))
    .filter((s) => s.items.length);
  const rest = (modules || []).filter((m) => !listed.has(m.key));
  if (rest.length) sections.push({ key: "more", label: "More", icon: Ellipsis, modules: rest.map((m) => m.key), items: rest });
  return sections;
}

// True when pathname is inside a module's area.
export function isModuleActive(key, pathname) {
  const p = modulePath(key);
  if (key === "ai" && (pathname === "/ai" || pathname.startsWith("/ai/"))) return true; // the review queue lives under JB AI
  return pathname === p || pathname.startsWith(`${p}/`);
}
