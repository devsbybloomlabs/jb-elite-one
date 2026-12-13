/** Finance (P4, reshaped in P12 after Manager.io, which JB Elite's accountants already use): a grouped side list of
 * Manager's tabs beside the page. Old paths (receivables, payables, ledger, bank, /accounting) redirect. */
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import Receivables from "./Receivables";
import InvoiceDetail from "./InvoiceDetail";
import Payables from "./Payables";
import Bank from "./Bank";
import Ledger from "./Ledger";
import { FixedAssets, Notes } from "./Books";
import { FinanceNav, FinanceProvider } from "./kit";
import RouteFallback from "@/components/ui/RouteFallback";

// charts (recharts) only load on the pages that draw them
const Overview = lazy(() => import("./Overview"));
const Statements = lazy(() => import("./Statements"));
const Budget = lazy(() => import("./Budget"));
const Summary = lazy(() => import("./Summary"));
const AccountTransactions = lazy(() => import("./AccountTransactions"));
const SalesInvoiceForm = lazy(() => import("./SalesInvoiceForm"));
const Customers = lazy(() => import("./Parties").then((m) => ({ default: m.Customers })));
const Suppliers = lazy(() => import("./Parties").then((m) => ({ default: m.Suppliers })));
const cash = (name) => lazy(() => import("./Cash").then((m) => ({ default: m[name] })));
const BankAccounts = cash("BankAccounts");
const Receipts = cash("Receipts");
const Payments = cash("Payments");
const Transfers = cash("Transfers");
const TaxForms = lazy(() => import("./TaxForms").then((m) => ({ default: m.TaxForms })));
const TaxForm = lazy(() => import("./TaxForms").then((m) => ({ default: m.TaxForm })));
const Reports = lazy(() => import("./Reports"));
const Settings = lazy(() => import("./Reports").then((m) => ({ default: m.Settings })));

/** Old Finance paths, kept working for saved links and notifications. */
function Moved({ to }) {
  const { id } = useParams();
  const { search } = useLocation();
  return <Navigate to={`/finance/${to}${id ? `/${id}` : ""}${search}`} replace />;
}

export default function Finance() {
  return (
    <FinanceProvider>
      <div className="lg:grid lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-8">
        <FinanceNav />
        <div className="min-w-0">
          <Suspense fallback={<RouteFallback />}>
            <Routes>
              <Route index element={<Summary />} />
              <Route path="insights" element={<Overview />} />
              <Route path="accounts/:code" element={<AccountTransactions />} />
              <Route path="sales-invoices" element={<Receivables />} />
              <Route path="sales-invoices/new" element={<SalesInvoiceForm />} />
              <Route path="sales-invoices/:id" element={<InvoiceDetail />} />
              <Route path="customers" element={<Customers />} />
              <Route path="suppliers" element={<Suppliers />} />
              <Route path="purchase-invoices" element={<Payables />} />
              <Route path="purchase-invoices/:id" element={<Payables />} />
              <Route path="bank-accounts" element={<BankAccounts />} />
              <Route path="receipts/*" element={<Receipts />} />
              <Route path="payments/*" element={<Payments />} />
              <Route path="transfers" element={<Transfers />} />
              <Route path="bank-reconciliations" element={<Bank />} />
              <Route path="journal-entries" element={<Ledger title="Journal entries" views={["journal", "adjust", "tb"]}
                sub="Every posting from invoices, receipts, deliveries, purchases and the bank. Adjustments go to an approver first." />} />
              <Route path="fixed-assets" element={<FixedAssets />} />
              <Route path="notes" element={<Notes />} />
              <Route path="tax-forms" element={<TaxForms />} />
              <Route path="tax-forms/:form/:period" element={<TaxForm />} />
              <Route path="reports" element={<Reports />} />
              <Route path="settings" element={<Settings />} />
              <Route path="statements" element={<Statements />} />
              <Route path="budget" element={<Budget />} />
              <Route path="receivables" element={<Moved to="sales-invoices" />} />
              <Route path="receivables/:id" element={<Moved to="sales-invoices" />} />
              <Route path="payables" element={<Moved to="purchase-invoices" />} />
              <Route path="payables/:id" element={<Moved to="purchase-invoices" />} />
              <Route path="ledger" element={<Moved to="journal-entries" />} />
              <Route path="bank" element={<Moved to="bank-reconciliations" />} />
              <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
            </Routes>
          </Suspense>
        </div>
      </div>
    </FinanceProvider>
  );
}
