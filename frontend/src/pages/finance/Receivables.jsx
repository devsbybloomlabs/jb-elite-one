import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, toMinor, useAction } from "@/components/biz";
import { CompanyPicker, money, php } from "./common";

const BUCKET_LABEL = { current: "Not yet due", "1_30": "1-30 days", "31_60": "31-60 days", "61_90": "61-90 days", over_90: "Over 90 days" };

export function Aging({ kind }) {
  const { data } = useApi("/finance/aging", { kind });
  if (!data) return null;
  const total = data.totals.total_php_minor || 1;
  return (
    <section className="card mb-5 p-5" aria-label={kind === "ar" ? "Receivables by age" : "Payables by age"}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-white">{kind === "ar" ? "Receivables" : "Payables"} by age</h2>
        <p className="text-2xl font-bold tabular-nums text-white">{php(data.totals.total_php_minor)}</p>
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
            <dd className="tabular-nums text-white">{php(data.totals[b])}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function NewInvoice({ open, onOpenChange, onDone }) {
  const [form, setForm] = useState({ company_id: "JBE-PH", customer_code: "", currency: "PHP" });
  const [lines, setLines] = useState([{ description: "", qty: 1, price: "" }]);
  const { data: cust } = useApi(open ? "/finance/customers" : null, { company_id: form.company_id });
  const [run, busy] = useAction();
  const save = async () => {
    const body = { ...form, lines: lines.map((l) => ({ description: l.description, qty: Number(l.qty) || 1, unit_price_minor: toMinor(l.price || 0) })) };
    const r = await run("n", () => api.post("/finance/invoices", body), "Draft invoice created");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  const set = (i, k, v) => setLines(lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New invoice" wide busy={busy === "n"} onSubmit={save} submitLabel="Create draft"
      description="For service work or one-off charges. Order invoices are raised from their billing milestones.">
      <div className="grid gap-3 sm:grid-cols-3">
        <CompanyPicker value={form.company_id} onChange={(v) => setForm({ ...form, company_id: v, customer_code: "" })} className="w-full" />
        <Select label="Customer" value={form.customer_code} onChange={(e) => {
          const c = cust?.items?.find((x) => x.code === e.target.value);
          setForm({ ...form, customer_code: e.target.value, currency: c?.currency || form.currency });
        }} placeholder="Choose customer" options={(cust?.items || []).map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))} />
        <Select label="Currency" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })} options={["PHP", "USD", "THB", "SGD"]} />
      </div>
      <div className="space-y-2">
        {lines.map((l, i) => (
          <div key={i} className="grid grid-cols-[1fr_70px_120px_auto] items-end gap-2">
            <Input label={i === 0 ? "Description" : undefined} aria-label="Description" required value={l.description} onChange={(e) => set(i, "description", e.target.value)} />
            <Input label={i === 0 ? "Qty" : undefined} aria-label="Quantity" type="number" min="1" value={l.qty} onChange={(e) => set(i, "qty", e.target.value)} />
            <Input label={i === 0 ? "Unit price" : undefined} aria-label="Unit price" required inputMode="decimal" value={l.price} onChange={(e) => set(i, "price", e.target.value)} />
            <Button type="button" variant="ghost" aria-label="Remove line" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
          </div>
        ))}
        <Button type="button" variant="ghost" onClick={() => setLines([...lines, { description: "", qty: 1, price: "" }])}><Plus size={14} /> Add line</Button>
      </div>
      <p className="text-xs text-white/50">VAT is added from the company's tax rate; customers in another country are zero-rated.</p>
    </FormDialog>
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
        { key: "customer_name", label: "Customer" }, { key: "so_number", label: "Order" },
        { key: "bank_reference", label: "Reference" }, { key: "received_date", label: "Received" },
        { key: "amt", label: "Amount", className: "text-right", render: (p) => money(p.amount_minor, p.currency) },
        { key: "act", label: "", render: (p) => <Button variant="ghost" onClick={() => setApplying(p)}>Apply</Button> },
      ]} />
      <FormDialog open={!!applying} onOpenChange={(o) => !o && setApplying(null)} title="Apply payment to an invoice" busy={busy === "a"} onSubmit={apply} submitLabel="Apply">
        <Select label="Invoice" value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} placeholder="Choose invoice"
          options={(open?.items || []).filter((i) => i.currency === applying?.currency).map((i) => ({ value: i.id, label: `${i.number} ${i.customer_name} (${money(i.balance_minor, i.currency)} due)` }))} />
      </FormDialog>
    </section>
  );
}

export default function Receivables() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "open";
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const { data, loading, error, reload } = useApi("/finance/invoices", {
    status: status === "overdue" || status === "all" ? undefined : status, overdue: status === "overdue" || undefined, q: q || undefined });
  return (
    <>
      <PageHeader title="Receivables" sub="Customer invoices from billing milestones and manual charges, with what is still owed."
        actions={can("finance", "create") && <Button onClick={() => setCreating(true)}><Plus size={15} /> New invoice</Button>} />
      <Aging kind="ar" />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Show" className="w-48" value={status} onChange={(e) => setParams(e.target.value === "open" ? {} : { status: e.target.value })}
          options={[{ value: "open", label: "Unpaid" }, { value: "overdue", label: "Overdue" }, { value: "draft", label: "Drafts to issue" },
            { value: "paid", label: "Paid" }, { value: "void", label: "Void" }, { value: "all", label: "All" }]} />
        <Input label="Search" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Invoice, customer or order" />
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} exportDataset="invoices" onRowClick={(i) => nav(`/finance/receivables/${i.id}`)}
        empty="No invoices match."
        columns={[
          { key: "number", label: "Invoice", render: (i) => i.number || <span className="text-white/50">Draft</span> },
          { key: "customer_name", label: "Customer" },
          { key: "so_number", label: "Order", render: (i) => i.so_number ? `${i.so_number}${i.milestone ? ` · ${i.milestone.pct}%` : ""}` : "" },
          { key: "due_date", label: "Due", render: (i) => i.due_date ? <span className={i.overdue ? "text-red-300" : ""}>{i.due_date}{i.overdue ? ` (${i.days_overdue}d late)` : ""}</span> : "" },
          { key: "status", label: "Status", render: (i) => <Status value={i.status} /> },
          { key: "total", label: "Total", className: "text-right", render: (i) => money(i.total_minor, i.currency) },
          { key: "balance", label: "Owed", className: "text-right", render: (i) => money(i.balance_minor, i.currency) },
        ]} />
      <Unapplied reload={reload} />
      <NewInvoice open={creating} onOpenChange={setCreating} onDone={(inv) => nav(`/finance/receivables/${inv.id}`)} />
    </>
  );
}
