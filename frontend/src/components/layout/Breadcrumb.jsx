import { Link, useLocation } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { MODULE_META, isModuleActive, modulePath, withVirtual } from "@/components/layout/nav";
import { pageTitle } from "@/components/layout/routeIndex";
import { useAuth } from "@/lib/auth";
import { brandName, plainOf } from "@/lib/brand";

const SPECIAL = { me: brandName("me"), help: brandName("help"), account: brandName("me"), notifications: "Notifications", home: brandName("home"), tags: "Tag" };
const SPECIAL_KEY = { me: "me", account: "me", help: "help", home: "home" };
const SUB = {
  work: "My work", settings: "Settings",
  pm: "Preventive maintenance", sla: "SLA", ai: "AI", kpis: "KPIs", rfq: "RFQs", rfqs: "RFQs", fx: "Exchange rates", po: "Purchase orders",
  "cross-sell": "Cross-sell", "lead-times": "Lead times", "work-orders": "Work orders", "bank-accounts": "Bank accounts",
  "bank-reconciliations": "Bank reconciliations", "fixed-assets": "Fixed assets", "journal-entries": "Journal entries",
  "purchase-invoices": "Purchase invoices", "sales-invoices": "Sales invoices", "tax-forms": "Tax forms", map: "Map", my: "Mine",
};
const titleize = (s) => SUB[s] || s.replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase());
// A path segment that holds a record id or number (CUS-0001, a uuid) is not worth a crumb.
const isRecordId = (s) => /\d/.test(s);

// Module > sub-page, from the URL. The sub-page goes by the same title as its section tab (from the search index), so
// the crumb and the tab never disagree. No section crumb: it repeated the module's plain name ("Finance > Treasury (Finance)").
export default function Breadcrumb() {
  const { pathname } = useLocation();
  const { modules } = useAuth();
  const segs = pathname.split("/").filter(Boolean);
  const crumbs = [];

  const mod = withVirtual(modules).find((m) => isModuleActive(m.key, pathname));
  // a module path the person cannot open (the no-access page) still reads by its brand name, never "Hr"
  const lockedKey = !mod && Object.keys(MODULE_META).find((k) => MODULE_META[k].path === `/${segs[0]}`);
  if (mod) {
    const base = modulePath(mod.key);
    crumbs.push({ label: brandName(mod.key, mod.label), plain: plainOf(mod.key), to: base });
    if (segs[0] === "ai") crumbs.push({ label: "Review queue" });  // lives under JB AI but at its own path
    else {
      const sub = pathname.slice(base.length).split("/").filter(Boolean)[0];
      if (sub && !isRecordId(sub)) crumbs.push({ label: pageTitle(`${base}/${sub}`) || titleize(sub) });
    }
  } else if (lockedKey) {
    crumbs.push({ label: brandName(lockedKey), plain: plainOf(lockedKey) });
  } else if (segs[0]) {
    crumbs.push({ label: SPECIAL[segs[0]] || titleize(segs[0]), plain: plainOf(SPECIAL_KEY[segs[0]]) });
    // Account > My work or Settings > the part of My work you are in
    if (segs[0] === "account") segs.slice(1, 3).forEach((s) => crumbs.push({ label: titleize(s) }));
  }
  if (!crumbs.length) return null;

  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm sm:flex">
      {crumbs.map((c, i) => {
        const last = i === crumbs.length - 1;
        return (
          <span key={`${c.label}-${i}`} className="flex min-w-0 items-center gap-1.5">
            {i > 0 && <ChevronRight size={13} className="shrink-0 text-white/25" />}
            {c.to && !last
              ? <Link to={c.to} title={c.plain || undefined} className="truncate text-white/50 transition-colors hover:text-white">{c.label}</Link>
              : <span aria-current={last ? "page" : undefined} title={c.plain || undefined} className={`truncate ${last ? "font-semibold text-white" : "text-white/50"}`}>{c.label}</span>}
            {c.plain && <span className="hidden truncate text-[11px] text-white/35 md:inline">({c.plain})</span>}
          </span>
        );
      })}
    </nav>
  );
}
