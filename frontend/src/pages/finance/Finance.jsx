import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { SectionTabs } from "@/components/biz";
import Receivables from "./Receivables";
import InvoiceDetail from "./InvoiceDetail";
import Payables from "./Payables";
import Bank from "./Bank";
import Ledger from "./Ledger";

// charts (recharts) only load on the pages that draw them
const Overview = lazy(() => import("./Overview"));
const Statements = lazy(() => import("./Statements"));
const Budget = lazy(() => import("./Budget"));

export default function Finance() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/finance", label: "Overview", end: true },
        { to: "/finance/receivables", label: "Receivables" },
        { to: "/finance/payables", label: "Payables" },
        { to: "/finance/bank", label: "Bank" },
        { to: "/finance/ledger", label: "Ledger" },
        { to: "/finance/statements", label: "Statements" },
        { to: "/finance/budget", label: "Budget and segments" },
      ]} />
      <Suspense fallback={null}>
        <Routes>
          <Route index element={<Overview />} />
          <Route path="receivables" element={<Receivables />} />
          <Route path="receivables/:id" element={<InvoiceDetail />} />
          <Route path="payables" element={<Payables />} />
          <Route path="payables/:id" element={<Payables />} />
          <Route path="bank" element={<Bank />} />
          <Route path="ledger" element={<Ledger />} />
          <Route path="statements" element={<Statements />} />
          <Route path="budget" element={<Budget />} />
        </Routes>
      </Suspense>
    </>
  );
}
