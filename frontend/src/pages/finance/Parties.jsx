/** Customers and Suppliers (P12, Manager's tabs): who owes us and whom we owe, for the company in focus.
 * Names open the customer's own page in Sales; balances open the matching invoices here. */
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { useApi, useDebounced } from "@/lib/useApi";
import { amt, useFinance } from "./kit";

function useSearch() {
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") || "");
  return [q, setQ, useDebounced(q)];
}

/** Sums a column over the rows in the company's own currency (foreign rows would mix currencies). */
const homeTotal = (rows, currency, key) => amt((rows || []).reduce((s, r) => s + (r.currency === currency ? r[key] || 0 : 0), 0));

export function Customers() {
  const { companyId, company } = useFinance();
  const [q, setQ, dq] = useSearch();
  const { data, error, loading } = useApi(companyId ? "/accounting/customers" : null, { company_id: companyId, ...(dq && { q: dq }) });
  const cur = company?.currency;
  return (
    <>
      <PageHeader title="Customers" sub={`What each customer owes ${company?.label || ""}. Totals count ${cur || "home currency"} customers.`} />
      <Input label="Search" className="mb-4 w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or code" />
      <DataTable rows={data?.items} loading={loading} error={error} rowKey="code" empty="No customers match."
        totals={data && { balance: homeTotal(data.items, cur, "balance_due_minor"), overdue: homeTotal(data.items, cur, "overdue_minor") }}
        columns={[
          { key: "name", label: "Customer", className: "min-w-[14rem]", render: (r) => <Link to={`/sales/customers/${r.code}`} className="text-white hover:text-jb-soft">{r.name}</Link> },
          { key: "code", label: "Code", className: "whitespace-nowrap" },
          { key: "currency", label: "Currency", className: "whitespace-nowrap" },
          { key: "invoices", label: "Invoices", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.invoices ? r.invoices.toLocaleString("en-US") : "") },
          { key: "balance", label: "Owes us", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.balance_due_minor
            ? <Link to={`/finance/sales-invoices?q=${encodeURIComponent(r.name)}`} className="text-jb-soft hover:underline">{amt(r.balance_due_minor)}</Link> : "") },
          { key: "overdue", label: "Overdue", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.overdue_minor
            ? <span className="text-red-300">{amt(r.overdue_minor)}</span> : "") },
        ]} />
    </>
  );
}

export function Suppliers() {
  const { companyId, company } = useFinance();
  const [q, setQ, dq] = useSearch();
  const { data, error, loading } = useApi(companyId ? "/accounting/suppliers" : null, { company_id: companyId, ...(dq && { q: dq }) });
  const cur = company?.currency;
  return (
    <>
      <PageHeader title="Suppliers" sub={`What ${company?.label || "the company"} owes each supplier on matched purchase invoices.`} />
      <Input label="Search" className="mb-4 w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or code" />
      <DataTable rows={data?.items} loading={loading} error={error} rowKey="code" empty="No suppliers match."
        totals={data && { balance: homeTotal(data.items, cur, "balance_due_minor") }}
        columns={[
          { key: "name", label: "Supplier", className: "min-w-[12rem]" },
          { key: "code", label: "Code", className: "whitespace-nowrap" },
          { key: "currency", label: "Currency", className: "whitespace-nowrap" },
          { key: "email", label: "Email", render: (r) => r.email || "" },
          { key: "invoices", label: "Invoices", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.invoices ? r.invoices.toLocaleString("en-US") : "") },
          { key: "balance", label: "We owe", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.balance_due_minor
            ? <Link to={`/finance/purchase-invoices?q=${encodeURIComponent(r.name)}`} className="text-jb-soft hover:underline">{amt(r.balance_due_minor)}</Link> : "") },
        ]} />
    </>
  );
}
