/** Customers, Suppliers and Purchase Invoices tabs: Manager-style lists over the existing records. */
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { localToday } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { DueStatus, MgrList, num, useAcct } from "./components";

function useSearch() {
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") || "");
  return [q, setQ, useDebounced(q)];
}

export function Customers() {
  const { companyId, company } = useAcct();
  const home = (k) => (r) => (r.currency === company?.currency ? r[k] : 0);
  const [q, setQ, dq] = useSearch();
  const { data, error, loading } = useApi("/accounting/customers", { company_id: companyId, ...(dq && { q: dq }) });
  return (
    <MgrList id="customers" title="Customers" search={q} onSearch={setQ} loading={loading} error={error}
      rows={data?.items} newTo="/sales/customers" newLabel="New Customer"
      columns={[
        { key: "name", label: "Name", render: (r) => <Link to={`/sales/customers/${r.code}`}>{r.name}</Link> },
        { key: "code", label: "Code" },
        { key: "currency", label: "Currency" },
        { key: "invoices", label: "Sales invoices", num: true, render: (r) => r.invoices },
        { key: "balance_due_minor", label: "Accounts receivable", num: true, total: home("balance_due_minor"),
          render: (r) => (r.balance_due_minor ? <Link to={`/accounting/sales-invoices?q=${encodeURIComponent(r.code)}`}>{num(r.balance_due_minor)}</Link> : "-") },
        { key: "overdue_minor", label: "Overdue", num: true, total: home("overdue_minor"),
          render: (r) => (r.overdue_minor ? <span style={{ color: "#a12a22" }}>{num(r.overdue_minor)}</span> : "-") },
        { key: "active", label: "Status", hide: true, render: (r) => (r.active ? "Active" : "Inactive") },
      ]} />
  );
}

export function Suppliers() {
  const { companyId, company } = useAcct();
  const home = (k) => (r) => (r.currency === company?.currency ? r[k] : 0);
  const [q, setQ, dq] = useSearch();
  const { data, error, loading } = useApi("/accounting/suppliers", { company_id: companyId, ...(dq && { q: dq }) });
  return (
    <MgrList id="suppliers" title="Suppliers" search={q} onSearch={setQ} loading={loading} error={error} rows={data?.items}
      columns={[
        { key: "name", label: "Name" },
        { key: "code", label: "Code" },
        { key: "currency", label: "Currency" },
        { key: "email", label: "Email", hide: true },
        { key: "invoices", label: "Purchase invoices", num: true, render: (r) => r.invoices },
        { key: "balance_due_minor", label: "Accounts payable", num: true, total: home("balance_due_minor"),
          render: (r) => (r.balance_due_minor ? <Link to={`/accounting/purchase-invoices?q=${encodeURIComponent(r.name)}`}>{num(r.balance_due_minor)}</Link> : "-") },
      ]} />
  );
}

const AP_STATUS = { open: "issued", partially_paid: "partially_paid", paid: "paid", scheduled: "issued" };

export function PurchaseInvoices() {
  const { companyId, company } = useAcct();
  const [q, setQ, dq] = useSearch();
  const { data, error, loading } = useApi("/finance/payables", { company_id: companyId, ...(dq && { q: dq }) });
  const today = localToday();
  const home = company?.currency;
  const rows = data?.items;
  const inHome = (f) => (r) => (r.currency === home ? f(r) : 0);
  return (
    <MgrList id="purchase-invoices" title="Purchase Invoices" search={q} onSearch={setQ} loading={loading} error={error} rows={rows}
      viewTo={(r) => `/finance/payables/${r.id}`}
      tools={data?.awaiting_match > 0 && <span className="mgr-pill yellow">{data.awaiting_match} waiting for PO match</span>}
      columns={[
        { key: "invoice_date", nowrap: true, label: "Issue date" },
        { key: "due", nowrap: true, label: "Due date", render: (r) => r.ap?.due_date },
        { key: "invoice_no", nowrap: true, label: "Reference" },
        { key: "supplier_name", label: "Supplier" },
        { key: "po_number", label: "Purchase order" },
        { key: "currency", label: "Currency" },
        { key: "total_minor", label: "Invoice amount", num: true, total: inHome((r) => r.total_minor) },
        { key: "balance", label: "Balance due", num: true, render: (r) => num(r.ap?.balance_minor), total: inHome((r) => r.ap?.balance_minor || 0) },
        { key: "status", label: "Status", render: (r) => <DueStatus status={AP_STATUS[r.ap?.status] || r.ap?.status}
          dueDate={r.ap?.due_date} daysOverdue={r.days_overdue} today={today} /> },
      ]} />
  );
}
