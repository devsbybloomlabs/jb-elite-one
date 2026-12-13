import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { usePhone } from "@/components/feed/phone";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";
import { localToday } from "@/lib/format";
import { money } from "./common";
import { fmtDay } from "../dayText";
import { DueBadge, useFinance } from "./kit";
import { loadGate } from "@/components/ui/LoadOrError";

const BUCKET_LABEL = { current: "Not yet due", "1_30": "1-30 days", "31_60": "31-60 days", "61_90": "61-90 days", over_90: "Over 90 days" };

export function Aging({ kind, companyId }) {
  const { data, error, loading, reload } = useApi("/finance/aging", { kind, ...(companyId && { company_id: companyId }) });
  const phone = usePhone();
  const [more, setMore] = useState(false);  // on a phone the age split is one tap away so the list stays in view
  const gate = loadGate({ data, error, loading, reload }, { rows: 3, card: true });
  if (gate) return gate;
  const total = data.totals.total_php_minor || 1;
  const title = `${kind === "ar" ? "Receivables" : "Payables"} by age`;
  const amt = (m) => money(m, data.currency || "PHP");  // exact, so it can be ticked against the Summary
  // FIN-9: say why this can be read against the books (and when it can't: several companies at today's rate)
  const basis = companyId
    ? `At the rates the documents were booked at, so the total matches Accounts ${kind === "ar" ? "receivable" : "payable"} on the Summary.`
    : "All companies in PHP at today's BSP rate, so the total can differ from each company's books by the rate move on foreign-currency documents.";
  if (phone && !more) {
    return (
      <button type="button" aria-label={title} aria-expanded="false" onClick={() => setMore(true)}
        className="card mb-4 flex w-full items-center justify-between gap-2 px-4 py-3 text-left">
        <span className="text-sm text-white/70">{title}</span>
        <span className="flex items-center gap-2 font-semibold tabular-nums text-white">{amt(data.totals.total_php_minor)}<ChevronDown size={15} className="text-white/50" /></span>
      </button>
    );
  }
  return (
    <section className="card mb-5 p-5" aria-label={title}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-white">{title}</h2>
        <p className="text-2xl font-bold tabular-nums text-white">{amt(data.totals.total_php_minor)}</p>
      </div>
      <div className="flex h-3 overflow-hidden rounded-full bg-white/[0.06]" aria-hidden>
        {data.buckets.map((b, i) => (
          <div key={b} style={{ width: `${(100 * data.totals[b]) / total}%` }}
            className={["bg-jb", "bg-amber-300/70", "bg-amber-400", "bg-red-400/80", "bg-red-500"][i]} />
        ))}
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-5">
        {data.buckets.map((b) => (
          <div key={b}>
            <dt className="text-white/55">{BUCKET_LABEL[b]}</dt>
            <dd className="tabular-nums text-white">{amt(data.totals[b])}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-xs text-white/45" data-testid="aging-basis">{basis}</p>
    </section>
  );
}

function Unapplied({ reload: reloadList }) {
  const { data, reload } = useApi("/finance/unapplied");
  const [applying, setApplying] = useState(null);
  const [invoiceId, setInvoiceId] = useState("");
  const { data: open } = useApi(applying ? "/finance/invoices" : null, { status: "open", company_id: applying?.company_id });
  const [run, busy] = useAction();
  if (!data?.items?.length) return null;
  const apply = async () => {
    if (await run("a", () => api.post(`/finance/unapplied/${applying.id}/apply`, { invoice_id: invoiceId }), "Payment applied")) {
      setApplying(null); setInvoiceId(""); reload(); reloadList();
    }
  };
  return (
    <section className="mt-6">
      <h2 className="mb-2 text-lg font-semibold">Payments not yet applied</h2>
      <DataTable rows={data.items} columns={[
        { key: "customer_name", label: "Customer" }, { key: "so_number", label: "Order", className: "whitespace-nowrap" },
        { key: "bank_reference", label: "Reference", className: "whitespace-nowrap" }, { key: "received_date", label: "Received", className: "whitespace-nowrap", render: (p) => fmtDay(p.received_date) },
        { key: "amt", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (p) => money(p.amount_minor, p.currency) },
        { key: "act", label: "", render: (p) => <Button variant="ghost" onClick={() => setApplying(p)}>Apply</Button> },
      ]} />
      <FormDialog open={!!applying} onOpenChange={(o) => !o && setApplying(null)} title="Apply payment to an invoice" busy={busy === "a"} onSubmit={apply} submitLabel="Apply">
        <Select label="Invoice" value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} placeholder="Choose invoice"
          options={(open?.items || []).filter((i) => i.currency === applying?.currency).map((i) => ({ value: i.id, label: `${i.number} ${i.customer_name} (${money(i.balance_minor, i.currency)} due)` }))} />
      </FormDialog>
    </section>
  );
}

/** Sales invoices (P12; was Receivables): Manager's list for the company in focus, with the aging bar and the
 * payments still waiting to be applied. New opens Manager's invoice form. */
export default function Receivables() {
  const nav = useNavigate();
  const { can } = useAuth();
  const { companyId } = useFinance();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "open";
  const [q, setQ] = useState(params.get("q") || "");
  const { data, loading, error, reload } = useApi(companyId ? "/finance/invoices" : null, { company_id: companyId,
    status: status === "overdue" || status === "all" ? undefined : status, overdue: status === "overdue" || undefined, q: q || undefined });
  return (
    <>
      <PageHeader title="Sales invoices" sub="Invoices from billing milestones and one-off charges, with what each customer still owes."
        actions={can("finance", "edit") && <Button onClick={() => nav("/finance/sales-invoices/new")}><Plus size={15} /> New sales invoice</Button>} />
      <Aging kind="ar" companyId={companyId} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Show" className="w-48" value={status} onChange={(e) => setParams(e.target.value === "open" ? {} : { status: e.target.value })}
          options={[{ value: "open", label: "Unpaid" }, { value: "overdue", label: "Overdue" }, { value: "draft", label: "Drafts to issue" },
            { value: "paid", label: "Paid" }, { value: "void", label: "Void" }, { value: "all", label: "All" }]} />
        <Input label="Search" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Invoice, customer or order" />
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} exportDataset="invoices" onRowClick={(i) => nav(`/finance/sales-invoices/${i.id}`)}
        empty="No invoices match."
        columns={[
          { key: "number", label: "Invoice", className: "whitespace-nowrap", render: (i) => (
            <span className="block">{i.number || <span className="text-white/50">Draft</span>}
              <span className="block text-xs text-white/50">Issued {fmtDay(i.issue_date)}</span></span>) },
          { key: "customer_name", label: "Customer", className: "min-w-[10rem]" },
          { key: "status", label: "Status and due", className: "whitespace-nowrap", render: (i) => (
            <span className="flex flex-col items-start gap-1">
              {i.status === "partially_paid" && !i.overdue
                ? <Status value={i.status} /> : <DueBadge status={i.status} dueDate={i.due_date} daysOverdue={i.days_overdue} today={localToday()} />}
              {i.due_date && <span className="text-xs text-white/50">Due {fmtDay(i.due_date)}</span>}
            </span>) },
          { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (i) => money(i.total_minor, i.currency) },
          { key: "balance", label: "Owed", className: "whitespace-nowrap text-right tabular-nums", render: (i) => money(i.balance_minor, i.currency) },
        ]} />
      <Unapplied reload={reload} />
    </>
  );
}
