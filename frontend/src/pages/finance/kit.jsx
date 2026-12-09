/** Finance shell pieces (P12): the company in focus, the Manager-shaped side list with counts, amounts and badges.
 * Manager.io's structure and flows, in the JB Elite look (P11 taste rules: tone steps, no outlines, one accent). */
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { NavLink, useLocation, useSearchParams } from "react-router-dom";
import { Badge } from "@/components/ui";
import { useMyCompanies } from "@/lib/companies";
import { useApi } from "@/lib/useApi";
import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { fmtDay } from "../dayText";
import NativeSelect from "@/components/ui/NativeSelect";

const FinanceContext = createContext({ companyId: null, company: null, setCompanyId: () => {}, counts: {}, reloadCounts: () => {} });
export const useFinance = () => useContext(FinanceContext);

const COMPANY_KEY = "jb_finance_company";

/** Holds the company the Finance pages work in (remembered per browser) and the record counts for the side list. */
export function FinanceProvider({ children }) {
  const companies = useMyCompanies();
  // P21 D: a Command Deck figure opens a Treasury list for one company with ?company= (the group statements take
  // "consolidated", which is not a business, so it is left to the statements page)
  const [sp] = useSearchParams();
  const linked = sp.get("company");
  const [companyId, setCompanyId] = useState(() => {
    if (linked && linked !== "consolidated") return linked;
    try { return localStorage.getItem(COMPANY_KEY); } catch { return null; }
  });
  useEffect(() => { if (linked && linked !== "consolidated") setCompanyId(linked); }, [linked]);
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
    { to: "/finance/bank-accounts", label: "Bank and cash accounts", key: "bank-accounts" },
    { to: "/finance/receipts", label: "Receipts", key: "receipts" },
    { to: "/finance/payments", label: "Payments", key: "payments" },
    { to: "/finance/transfers", label: "Transfers", key: "transfers" },
    { to: "/finance/bank-reconciliations", label: "Bank reconciliations", key: "bank-reconciliations" },
  ] },
  { group: "Sales", items: [
    { to: "/finance/customers", label: "Customers", key: "customers" },
    { to: "/finance/sales-invoices", label: "Sales invoices", key: "sales-invoices" },
  ] },
  { group: "Purchases", items: [
    { to: "/finance/suppliers", label: "Suppliers", key: "suppliers" },
    { to: "/finance/purchase-invoices", label: "Purchase invoices", key: "purchase-invoices" },
  ] },
  { group: "Books", items: [
    { to: "/finance/journal-entries", label: "Journal entries", key: "journal-entries" },
    { to: "/finance/fixed-assets", label: "Fixed assets" },
    { to: "/finance/notes", label: "Credit and debit notes" },
  ] },
  { group: "Reports", items: [
    { to: "/finance/reports", label: "Reports", key: "reports", also: ["/finance/statements", "/finance/budget"] },
  ] },
  { group: "Tax", items: [
    { to: "/finance/tax-forms", label: "Tax forms (BIR)" },
  ] },
  { group: "Settings", items: [
    { to: "/finance/settings", label: "Settings", key: "settings" },
  ] },
];

// `soon`: the Manager-style screen isn't moved in yet (P12 build order)
const shown = (item, counts) => !item.soon && (!item.key || !counts[item.key] || counts[item.key].enabled);

/** The side list sticks 16px under the top of the window once the page has scrolled, but at the top of the page it
 * starts below the top bar. A fixed max-height therefore pushed its last rows off the bottom of the window while its own
 * scroll (contained) never let the page move: Settings was unreachable. Size it to the room that is really left,
 * re-measured on page scroll and resize. */
function useFitBelow(anchor, gap = 16) {
  const [maxH, setMaxH] = useState(null);
  useEffect(() => {
    let raf = 0;
    const measure = () => {
      raf = 0;
      const top = Math.max(gap, anchor.current?.getBoundingClientRect().top ?? gap);
      setMaxH(Math.max(160, Math.floor(window.innerHeight - top - gap)));
    };
    const queue = () => { if (!raf) raf = requestAnimationFrame(measure); };
    measure();
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", queue); window.removeEventListener("resize", queue); };
  }, [anchor, gap]);
  return maxH;
}

/** Desktop: grouped side list with counts. Phone: one scrolling row. */
export function FinanceNav() {
  const rail = useRef(null);
  const maxH = useFitBelow(rail);
  const { companyId, setCompanyId, companies, counts } = useFinance();
  const groups = FINANCE_NAV.map((g) => ({ ...g, items: g.items.filter((i) => shown(i, counts)) })).filter((g) => g.items.length);
  const { pathname } = useLocation();
  // TabRow brings the current tab into view on a phone and slides the highlight to it
  return (
    <>
      <TabRow aria-label="Finance" className="lg:hidden">
        {groups.flatMap((g) => g.items).map((i) => (
          <NavLink key={i.to} to={i.to} end={i.end}
            className={({ isActive }) => tabClass(isActive || !!i.also?.some((p) => pathname.startsWith(p)))}>
            {i.label}
          </NavLink>
        ))}
      </TabRow>
      <aside ref={rail} className="hidden lg:block">
        <div style={maxH ? { maxHeight: maxH } : undefined} className="sticky top-4 space-y-5 overflow-y-auto overscroll-auto pb-4 pr-1 [scrollbar-gutter:stable] [scrollbar-width:thin]">
          {companies.length > 1 && (
            <NativeSelect aria-label="Business" value={companyId || ""} onChange={(e) => setCompanyId(e.target.value)} className="font-semibold">
              {companies.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </NativeSelect>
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
                            isActive || i.also?.some((p) => pathname.startsWith(p)) ? "bg-white/[0.06] font-semibold text-white" : "text-white/60 hover:bg-white/[0.03] hover:text-white")}>
                          <span className="truncate">{i.label}</span>
                          {n != null && <span aria-hidden className="shrink-0 text-[13px] tabular-nums text-white/40">{n.toLocaleString("en-US")}</span>}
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

/** The printed page of a document (invoice, receipt, report): white on the dark app, the only white surface. */
export function PaperSheet({ children, label }) {
  return (
    <article aria-label={label} className="paper rounded-[6px] bg-[#fff] px-5 py-8 text-[14px] text-neutral-800 sm:px-8 sm:py-10">
      {children}
    </article>
  );
}

const TAX_LABEL = { zero_rated: "Zero rated", exempt: "Exempt" };

/** A sales invoice as it prints: who, when, lines, totals. */
export function InvoicePaper({ inv, companyName }) {
  const disc = inv.lines.some((l) => l.discount_pct);
  const span = disc ? 4 : 3;
  return (
    <PaperSheet label="Invoice document">
      <header className="flex flex-wrap justify-between gap-6">
        <div>
          <p className="text-[26px] font-bold tracking-tight text-neutral-900">{inv.number ? "Sales invoice" : "Draft invoice"}</p>
          <p className="mt-4 font-semibold text-neutral-900">{inv.customer_name}</p>
          <p className="text-neutral-500">{inv.customer_code}</p>
        </div>
        <dl className="grid grid-cols-[auto_auto] gap-x-6 gap-y-1 self-start text-right">
          <dt className="col-span-2 mb-2 font-semibold text-neutral-900">{companyName}</dt>
          <dt className="text-neutral-500">Invoice number</dt><dd className="whitespace-nowrap">{inv.number || "Not issued"}</dd>
          <dt className="text-neutral-500">Issue date</dt><dd className="whitespace-nowrap">{fmtDay(inv.issue_date) || "-"}</dd>
          <dt className="text-neutral-500">Due date</dt><dd className="whitespace-nowrap">{fmtDay(inv.due_date) || `${inv.terms_days} days after issue`}</dd>
          {inv.so_number && <><dt className="text-neutral-500">Order</dt><dd className="whitespace-nowrap">{inv.so_number}</dd></>}
        </dl>
      </header>
      {(inv.description || inv.milestone) && <p className="mt-6 text-neutral-700">{inv.description || inv.milestone.label}</p>}
      <div className="mt-8 overflow-x-auto">
      <table className="w-full min-w-[340px] text-left">
        <thead className="text-[13px] text-neutral-500">
          <tr><th className="pb-2 font-semibold">Description</th><th className="pb-2 text-right font-semibold">Qty</th>
            <th className="pb-2 text-right font-semibold">Unit price</th>{disc && <th className="pb-2 text-right font-semibold">Discount</th>}
            <th className="pb-2 text-right font-semibold">Amount</th></tr>
        </thead>
        <tbody className="tabular-nums">
          {inv.lines.map((l, i) => (
            <tr key={i} className="align-top">
              <td className="py-2 pr-4">{l.description}{TAX_LABEL[l.tax_code] && <span className="text-neutral-500"> ({TAX_LABEL[l.tax_code]})</span>}</td>
              <td className="py-2 text-right">{l.qty}</td>
              <td className="py-2 text-right">{amt(l.unit_price_minor)}</td>
              {disc && <td className="py-2 text-right">{l.discount_pct ? `${l.discount_pct}%` : ""}</td>}
              <td className="py-2 text-right">{amt(l.amount_minor)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="tabular-nums">
          <tr><td colSpan={span} className="pt-5 text-right text-neutral-500">Subtotal</td><td className="pt-5 text-right">{amt(inv.subtotal_minor)}</td></tr>
          <tr><td colSpan={span} className="py-1 text-right text-neutral-500">VAT {inv.tax_rate_pct ? `${inv.tax_rate_pct}%` : ""}</td><td className="py-1 text-right">{amt(inv.tax_minor)}</td></tr>
          <tr className="text-[16px] font-bold text-neutral-900"><td colSpan={span} className="pt-2 text-right">Total {inv.currency}</td><td className="pt-2 text-right">{amt(inv.total_minor)}</td></tr>
          {inv.paid_minor > 0 && <>
            <tr><td colSpan={span} className="pt-3 text-right text-neutral-500">Paid</td><td className="pt-3 text-right">({amt(inv.paid_minor)})</td></tr>
            <tr className="font-semibold text-neutral-900"><td colSpan={span} className="text-right">Balance due</td><td className="text-right">{amt(inv.balance_minor)}</td></tr>
          </>}
        </tfoot>
      </table>
      </div>
    </PaperSheet>
  );
}
