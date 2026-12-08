/** P12 accounting area: Manager.io's business panel with the left tab list (counts) and the tab content.
 * JB Elite's accountants already use Manager, so this area copies its layout; see docs/plan/phase-12-manager-accounting.md. */
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  ArrowLeftRight, BarChart3, BookOpen, Boxes, Building2, Calculator, CircleMinus, CirclePlus, Contact,
  FileMinus, FilePlus, FileText, Landmark, LayoutDashboard, ListChecks, Settings, ShoppingCart, TrendingDown, Truck, Users, Wallet,
} from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useMyCompanies } from "@/lib/companies";
import { useAuth } from "@/lib/auth";
import { toast } from "sonner";
import { AcctContext, Box, Loading, MgrButton, useAcct } from "./components";
import "./manager.css";

const Summary = lazy(() => import("./Summary"));
const AccountTransactions = lazy(() => import("./AccountTransactions"));
const SalesInvoices = lazy(() => import("./SalesInvoices"));
const Customers = lazy(() => import("./Parties").then((m) => ({ default: m.Customers })));
const Suppliers = lazy(() => import("./Parties").then((m) => ({ default: m.Suppliers })));
const PurchaseInvoices = lazy(() => import("./Parties").then((m) => ({ default: m.PurchaseInvoices })));
const cash = (name) => lazy(() => import("./Cash").then((m) => ({ default: m[name] })));
const BankAccounts = cash("BankAccounts");
const Receipts = cash("Receipts");
const Payments = cash("Payments");
const Transfers = cash("Transfers");
const BankReconciliations = cash("BankReconciliations");

// Tabs rebuilt in the Manager style; the rest still point at the existing screens (NotYet)
const BUILT = {
  "sales-invoices": SalesInvoices, customers: Customers, suppliers: Suppliers, "purchase-invoices": PurchaseInvoices,
  "bank-accounts": BankAccounts, receipts: Receipts, payments: Payments, transfers: Transfers,
  "bank-reconciliations": BankReconciliations,
};

const ICONS = {
  summary: LayoutDashboard, "bank-accounts": Landmark, receipts: CirclePlus, payments: CircleMinus,
  transfers: ArrowLeftRight, "bank-reconciliations": ListChecks, customers: Contact, "sales-quotes": FileText,
  "sales-invoices": FileText, "credit-notes": FileMinus, suppliers: Building2, "purchase-orders": ShoppingCart,
  "purchase-invoices": FileText, "debit-notes": FilePlus, "inventory-items": Boxes, employees: Users,
  payslips: Wallet, "fixed-assets": Truck, "depreciation-entries": TrendingDown, "journal-entries": BookOpen,
  reports: BarChart3, settings: Settings,
};

// Tabs not rebuilt in the Manager style yet open the existing screen for that record type.
const EXISTING = {
  "bank-accounts": "/finance/bank", receipts: "/finance/receivables", payments: "/finance/payables",
  "bank-reconciliations": "/finance/bank", customers: "/sales/customers", "sales-quotes": "/sales/quotations",
  "sales-invoices": "/finance/receivables", suppliers: "/purchasing", "purchase-orders": "/purchasing/orders",
  "purchase-invoices": "/finance/payables", "inventory-items": "/inventory", employees: "/hr/employees",
  payslips: "/hr/payroll", "journal-entries": "/finance/ledger", reports: "/finance/statements", settings: "/finance/ledger",
};

const COMPANY_KEY = "jb_acct_company";

export default function AccountingShell() {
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
  const company = companies.find((c) => c.value === companyId) || null;
  const tabs = useApi(companyId ? "/accounting/tabs" : null, { company_id: companyId });
  const { pathname } = useLocation();
  // counts change as documents are created; refresh them when the accountant moves between tabs
  useEffect(() => { if (companyId) tabs.reload(); }, [pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  const ctx = useMemo(() => ({ companyId, company, reloadTabs: tabs.reload }), [companyId, company, tabs.reload]);
  const items = tabs.data?.items || [];

  return (
    <AcctContext.Provider value={ctx}>
      <div className="mgr" data-testid="accounting">
        <div className="mgr-panel">
          <div className="mgr-business">
            <Link to="/home" className="mgr-x" title="Close" aria-label="Close accounting">×</Link>
            <h1>{company?.label || "Accounting"}</h1>
            {companies.length > 1 && (
              <select aria-label="Business" value={companyId || ""} onChange={(e) => setCompanyId(e.target.value)}
                style={{ marginLeft: "auto" }}>
                {companies.map((c) => <option key={c.value} value={c.value}>{c.label} ({c.currency})</option>)}
              </select>
            )}
          </div>
          <div className="mgr-body">
            <nav className="mgr-tabs" aria-label="Accounting tabs">
              <ul>
                {items.filter((t) => t.enabled).map((t) => {
                  const Icon = ICONS[t.key] || Calculator;
                  const to = t.key === "summary" ? "/accounting" : `/accounting/${t.key}`;
                  const active = t.key === "summary"
                    ? pathname === "/accounting" || pathname.startsWith("/accounting/accounts/")
                    : pathname === to || pathname.startsWith(`${to}/`);
                  return (
                    <li key={t.key} className={active ? "mgr-tab active" : "mgr-tab"}>
                      <Icon aria-hidden />
                      <NavLink to={to} end className="mgr-tab-label">{t.label}</NavLink>
                      {t.count != null && <span className="mgr-count tabular" aria-label={`${t.count} ${t.label}`}>
                        {t.count.toLocaleString("en-US")}</span>}
                    </li>
                  );
                })}
              </ul>
              {tabs.error && <p className="p-3" style={{ color: "#a12a22" }}>{tabs.error}</p>}
              <Link to="/accounting/customize" className="mgr-customize">Customize</Link>
            </nav>
            <main className="mgr-main">
              {!companyId ? <Loading /> : (
                <Suspense fallback={<Loading />}>
                  <Routes>
                    <Route index element={<Summary />} />
                    <Route path="accounts/:code" element={<AccountTransactions />} />
                    <Route path="customize" element={<Customize items={items} onSaved={tabs.reload} />} />
                    {items.filter((t) => t.key !== "summary").map((t) => {
                      const Page = BUILT[t.key];
                      return <Route key={t.key} path={`${t.key}/*`} element={Page ? <Page /> : <NotYet tab={t} />} />;
                    })}
                    <Route path="*" element={<Summary />} />
                  </Routes>
                </Suspense>
              )}
            </main>
          </div>
        </div>
      </div>
    </AcctContext.Provider>
  );
}

/** A tab whose Manager-style screen isn't built yet: send the accountant to the existing screen. */
function NotYet({ tab }) {
  const to = EXISTING[tab.key];
  return (
    <Box title={tab.label}>
      <p style={{ color: "#666" }}>
        {to ? <>This tab still opens the existing screen. <Link to={to}>Open {tab.label}</Link></>
          : "This tab is on its way."}
      </p>
    </Box>
  );
}

/** Customize: tick the tabs this company uses (Manager keeps unused ones out of the list). */
function Customize({ items, onSaved }) {
  const { can } = useAuth();
  const [on, setOn] = useState(() => new Set(items.filter((t) => t.enabled).map((t) => t.key)));
  const [busy, setBusy] = useState(false);
  const { companyId, company } = useAcct();
  useEffect(() => { setOn(new Set(items.filter((t) => t.enabled).map((t) => t.key))); }, [items]);
  const editable = can("finance", "approve");

  const save = async () => {
    setBusy(true);
    try {
      await api.put("/accounting/tabs", { company_id: companyId, tabs: [...on] });
      toast.success("Tabs updated");
      onSaved();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Box title="Customize" tools={<span style={{ color: "#888" }}>Tabs shown for {company?.label}</span>}>
      <ul className="grid gap-1 sm:grid-cols-2" style={{ maxWidth: 640 }}>
        {items.map((t) => (
          <li key={t.key}>
            <label className="flex items-center gap-2 py-1">
              <input type="checkbox" checked={on.has(t.key)} disabled={t.locked || !editable}
                onChange={(e) => {
                  const next = new Set(on);
                  e.target.checked ? next.add(t.key) : next.delete(t.key);
                  setOn(next);
                }} />
              <span>{t.label}</span>
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex items-center gap-3">
        <MgrButton primary onClick={save} disabled={busy || !editable}>Update</MgrButton>
        {!editable && <span style={{ color: "#888" }}>Only finance managers can change the tabs.</span>}
      </div>
    </Box>
  );
}
