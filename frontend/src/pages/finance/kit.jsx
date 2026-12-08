/** Finance shell pieces (P12): the company in focus, the Manager-shaped side list with counts, amounts and badges.
 * Manager.io's structure and flows, in the JB Elite look (P11 taste rules: tone steps, no outlines, one accent). */
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { Badge } from "@/components/ui";
import { useMyCompanies } from "@/lib/companies";
import { useApi } from "@/lib/useApi";
import { cn } from "@/lib/utils";

const FinanceContext = createContext({ companyId: null, company: null, setCompanyId: () => {}, counts: {}, reloadCounts: () => {} });
export const useFinance = () => useContext(FinanceContext);

const COMPANY_KEY = "jb_finance_company";

/** Holds the company the Finance pages work in (remembered per browser) and the record counts for the side list. */
export function FinanceProvider({ children }) {
  const companies = useMyCompanies();
  const [companyId, setCompanyId] = useState(() => {
    try { return localStorage.getItem(COMPANY_KEY); } catch { return null; }
  });
  useEffect(() => {
    if (companies.length && !companies.some((c) => c.value === companyId)) setCompanyId(companies[0].value);
  }, [companies, companyId]);
  useEffect(() => {
    try { if (companyId) localStorage.setItem(COMPANY_KEY, companyId); } catch { /* private mode */ }
  }, [companyId]);
  const tabs = useApi(companyId ? "/accounting/tabs" : null, { company_id: companyId });
  const { pathname } = useLocation();
  // counts move as documents are created; refresh them as the accountant moves around
  useEffect(() => { if (companyId) tabs.reload(); }, [pathname]); // eslint-disable-line react-hooks/exhaustive-deps
  const counts = useMemo(() => Object.fromEntries((tabs.data?.items || []).map((t) => [t.key, t])), [tabs.data]);
  const value = useMemo(() => ({
    companyId, setCompanyId, companies, company: companies.find((c) => c.value === companyId) || null, counts,
    reloadCounts: tabs.reload,
  }), [companyId, companies, counts, tabs.reload]);
  return <FinanceContext.Provider value={value}>{children}</FinanceContext.Provider>;
}

/** Manager's tab list, grouped. `key` matches /api/accounting/tabs for the count and the Customize choice. */
export const FINANCE_NAV = [
  { group: "Overview", items: [
    { to: "/finance", label: "Summary", key: "summary", end: true },
    { to: "/finance/insights", label: "Insights" },
  ] },
  { group: "Cash", items: [
    { to: "/finance/bank-accounts", label: "Bank and cash accounts", key: "bank-accounts", soon: true },
    { to: "/finance/receipts", label: "Receipts", key: "receipts", soon: true },
    { to: "/finance/payments", label: "Payments", key: "payments", soon: true },
    { to: "/finance/transfers", label: "Transfers", key: "transfers", soon: true },
    { to: "/finance/bank-reconciliations", label: "Bank reconciliations", key: "bank-reconciliations" },
  ] },
  { group: "Sales", items: [
    { to: "/finance/customers", label: "Customers", key: "customers", soon: true },
    { to: "/finance/sales-invoices", label: "Sales invoices", key: "sales-invoices" },
  ] },
  { group: "Purchases", items: [
    { to: "/finance/suppliers", label: "Suppliers", key: "suppliers", soon: true },
    { to: "/finance/purchase-invoices", label: "Purchase invoices", key: "purchase-invoices" },
  ] },
  { group: "Books", items: [
    { to: "/finance/journal-entries", label: "Journal entries", key: "journal-entries" },
  ] },
  { group: "Reports", items: [
    { to: "/finance/reports", label: "Reports", key: "reports", soon: true },
    { to: "/finance/statements", label: "Financial statements" },
    { to: "/finance/budget", label: "Budget and segments" },
  ] },
  { group: "Settings", items: [
    { to: "/finance/settings", label: "Settings", key: "settings" },
  ] },
];

// `soon`: the Manager-style screen isn't moved in yet (P12 build order)
const shown = (item, counts) => !item.soon && (!item.key || !counts[item.key] || counts[item.key].enabled);

/** Desktop: grouped side list with counts. Phone: one scrolling row. */
export function FinanceNav() {
  const { companyId, setCompanyId, companies, counts } = useFinance();
  const groups = FINANCE_NAV.map((g) => ({ ...g, items: g.items.filter((i) => shown(i, counts)) })).filter((g) => g.items.length);
  return (
    <>
      <nav aria-label="Finance" className="-mx-1 mb-5 flex gap-1 overflow-x-auto pb-1 lg:hidden">
        {groups.flatMap((g) => g.items).map((i) => (
          <NavLink key={i.to} to={i.to} end={i.end}
            className={({ isActive }) => cn("whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-semibold transition",
              isActive ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white")}>
            {i.label}
          </NavLink>
        ))}
      </nav>
      <aside className="hidden lg:block">
        <div className="sticky top-4 space-y-5">
          {companies.length > 1 && (
            <select aria-label="Company" value={companyId || ""} onChange={(e) => setCompanyId(e.target.value)}
              className="w-full rounded-xl bg-ink-800 px-3 py-2.5 text-sm font-semibold text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-jb">
              {companies.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
          )}
          <nav aria-label="Finance sections" className="space-y-4">
            {groups.map((g) => (
              <div key={g.group}>
                <p className="px-3 pb-1 text-[13px] text-white/40">{g.group}</p>
                <ul className="space-y-0.5">
                  {g.items.map((i) => {
                    const n = i.key ? counts[i.key]?.count : null;
                    return (
                      <li key={i.to}>
                        <NavLink to={i.to} end={i.end}
                          className={({ isActive }) => cn("flex items-center justify-between gap-3 rounded-xl px-3 py-2 text-[14px] transition",
                            isActive ? "bg-white/[0.06] font-semibold text-white" : "text-white/60 hover:bg-white/[0.03] hover:text-white")}>
                          <span className="truncate">{i.label}</span>
                          {n != null && <span className="shrink-0 text-[13px] tabular-nums text-white/40">{n.toLocaleString("en-US")}</span>}
                        </NavLink>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </nav>
        </div>
      </aside>
    </>
  );
}

const nf = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** Accounting amounts: 1,234.56, negatives in brackets, "-" for an empty cell when asked. */
export const amt = (minor, { dash = false } = {}) => {
  const v = Number(minor || 0);
  if (dash && v === 0) return "-";
  const s = nf.format(Math.abs(v) / 100);
  return v < 0 ? `(${s})` : s;
};

/** Paid, due soon or overdue, in the app's badge tones. */
export function DueBadge({ status, dueDate, daysOverdue, today }) {
  if (status === "paid") return <Badge tone="green">Paid</Badge>;
  if (["void", "voiding"].includes(status)) return <Badge>Void</Badge>;
  if (["draft", "issuing"].includes(status)) return <Badge>Draft</Badge>;
  if (daysOverdue > 0) return <Badge tone="red">Overdue {daysOverdue} day{daysOverdue === 1 ? "" : "s"}</Badge>;
  if (!dueDate) return <Badge>{status}</Badge>;
  const days = Math.round((new Date(dueDate) - new Date(today)) / 86400000);
  return <Badge tone="amber">{days <= 0 ? "Due today" : `Due in ${days} day${days === 1 ? "" : "s"}`}</Badge>;
}

/** A panel in the P11 style: ink-800, rounded, no outline. */
export function Panel({ title, aside, children, className, bodyClassName }) {
  return (
    <section className={cn("rounded-[20px] bg-ink-800", className)}>
      {(title || aside) && (
        <div className="flex items-baseline justify-between gap-3 px-5 pt-5">
          {title && <h2 className="text-[17px] font-semibold text-white">{title}</h2>}
          {aside}
        </div>
      )}
      <div className={cn("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}
