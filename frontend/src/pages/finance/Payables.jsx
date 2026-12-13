import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, Status, fromMinor, toMinor, useAction } from "@/components/biz";
import { Aging } from "./Receivables";
import { money, rateText, today } from "./common";
import { fmtDay } from "../dayText";
import { DueBadge, useFinance } from "./kit";
import ReleasePayment from "./ReleasePayment";
import CancelPayment from "./CancelPayment";

function PayableDetail({ id }) {
  const { can } = useAuth();
  const { data: p, error, reload } = useApi(`/finance/payables/${id}`);
  const [run, busy] = useAction();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({});
  if (error) return <Alert>{error}</Alert>;
  if (!p) return null;
  const scheduled = (p.payments || []).filter((x) => ["pending_approval", "approved"].includes(x.status)).reduce((s, x) => s + x.amount_minor, 0);
  const schedule = async () => {
    if (await run("s", () => api.post(`/finance/payables/${id}/payments`, { amount_minor: toMinor(f.amount), pay_date: f.date, note: f.note }), "Payment sent for approval")) {
      setOpen(false); reload();
    }
  };
  return (
    <>
      <Link to="/finance/purchase-invoices" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Purchase invoices</Link>
      <PageHeader title={<>{p.supplier_name} · <span className="whitespace-nowrap">{p.invoice_no}</span></>}
        sub={<>Purchase order <Link to="/purchasing/orders" className="text-jb-soft hover:underline">{p.po_number}</Link>, three-way match {p.status.replace(/_/g, " ")}</>}
        actions={p.ap && p.ap.status !== "paid" && p.ap.balance_minor - scheduled > 0 && can("finance", "create") &&
          <Button onClick={() => { setF({ amount: fromMinor(p.ap.balance_minor - scheduled), date: p.ap.due_date < today() ? today() : p.ap.due_date, note: "" }); setOpen(true); }}>Schedule payment</Button>} />
      <section className="card mb-5 p-6">
        <p className="break-words text-3xl font-bold tracking-tight tabular-nums text-white sm:text-4xl">{money(p.ap?.balance_minor ?? p.total_minor, p.currency)}</p>
        <p className="mt-1 text-sm text-white/70">Still to pay of {money(p.total_minor, p.currency)}</p>
        <div className="mt-6"><KeyVals items={[["Invoice date", fmtDay(p.invoice_date)], ["Due", fmtDay(p.ap?.due_date)], ["Status", p.ap ? <Status value={p.ap.status} /> : "Not yet a payable"],
          p.ap?.functional && p.ap.functional.currency !== p.currency && ["Booked at", `${money(p.ap.functional.total_minor, p.ap.functional.currency)} (rate ${rateText(p.ap.functional.rate)})`]]} /></div>
      </section>
      <Card title="Payments">
        {p.payments?.length ? (
          <ul className="space-y-2 text-sm">
            {p.payments.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-white/80">{x.number} · {fmtDay(x.paid_date || x.pay_date)} <Status value={x.status} /></span>
                <span className="flex items-center gap-3">
                  <span className="tabular-nums">{money(x.amount_minor, x.currency)}</span>
                  {x.status === "approved" && can("finance", "edit") && (
                    <ReleasePayment payment={x} payee={p.supplier_name} onDone={reload} />
                  )}
                  {["pending_approval", "approved"].includes(x.status) && can("finance", "create") && <CancelPayment payment={x} onDone={reload} />}
                </span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-white/50">No payments yet. Payments go to the approver in the authority matrix before they can be paid.</p>}
      </Card>
      <FormDialog open={open} onOpenChange={setOpen} title="Schedule payment" busy={busy === "s"} onSubmit={schedule} submitLabel="Send for approval"
        description="Every supplier payment needs a person's approval before it is paid.">
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label={`Amount (${p.currency})`} required inputMode="decimal" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Pay on" type="date" required value={f.date || ""} onChange={(e) => setF({ ...f, date: e.target.value })} />
        </div>
        <Input label="Note for the approver" value={f.note || ""} onChange={(e) => setF({ ...f, note: e.target.value })} />
      </FormDialog>
    </>
  );
}

/** Purchase invoices (P12; was Payables): supplier invoices that passed the three-way match, for the company in focus. */
export default function Payables() {
  const { id } = useParams();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const { companyId } = useFinance();
  // Command Deck's payables figure links here with ?company=&status=open (P21 D); "Unpaid" includes scheduled payments
  const [status, setStatus] = useState(["open", "scheduled", "paid", "all"].includes(sp.get("status")) ? sp.get("status") : "open");
  const [q, setQ] = useState(sp.get("q") || "");
  const dq = useDebounced(q);
  const { data, loading, error } = useApi(id || !companyId ? null : "/finance/payables",
    { company_id: companyId, status: status === "all" ? undefined : status, q: dq || undefined });
  if (id) return <PayableDetail id={id} />;
  return (
    <>
      <PageHeader title="Purchase invoices" sub="Supplier invoices that passed the three-way match, with due dates and payments." />
      <Aging kind="ap" companyId={companyId} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Show" className="w-48" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "open", label: "Unpaid" }, { value: "scheduled", label: "Payment scheduled" }, { value: "paid", label: "Paid" }, { value: "all", label: "All" }]} />
        <Input label="Search" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Invoice, supplier or PO" />
      </div>
      {error && <Alert>{error}</Alert>}
      {data?.awaiting_match > 0 && <p className="mb-3 text-sm text-amber-300">{data.awaiting_match} supplier invoices are waiting on a three-way match in Sourcing before they can be paid.</p>}
      <DataTable rows={data?.items} loading={loading} exportDataset="payables" onRowClick={(r) => nav(`/finance/purchase-invoices/${r.id}`)} empty="No payables match."
        columns={[
          { key: "invoice_date", label: "Issued", className: "whitespace-nowrap", render: (r) => fmtDay(r.invoice_date) },
          { key: "supplier_name", label: "Supplier" }, { key: "invoice_no", label: "Invoice", className: "whitespace-nowrap" }, { key: "po_number", label: "PO", className: "whitespace-nowrap" },
          { key: "due", label: "Due", className: "whitespace-nowrap", render: (r) => fmtDay(r.ap.due_date) },
          { key: "status", label: "Status", className: "whitespace-nowrap", render: (r) => <span className="flex flex-wrap gap-1">
            <DueBadge status={r.ap.status === "paid" ? "paid" : "issued"} dueDate={r.ap.due_date} daysOverdue={r.days_overdue} today={today()} />
            {r.pending_payment && <Status value={r.pending_payment.status} />}</span> },
          { key: "bal", label: "To pay", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.ap.balance_minor, r.currency) },
        ]} />
    </>
  );
}
