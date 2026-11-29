import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, KeyVals, Status, TextArea, fromMinor, toMinor, useAction } from "@/components/biz";
import { money, today } from "./common";

function Entries({ entries }) {
  if (!entries?.length) return <p className="text-sm text-white/50">Nothing posted yet. Issuing the invoice posts it to the ledger.</p>;
  return (
    <div className="space-y-4">
      {entries.map((e) => (
        <div key={e.id}>
          <p className="mb-1 text-sm text-white/85"><span className="font-semibold">{e.number}</span> · {e.date} · {e.memo} {e.status === "reversed" && <Status value="reversed" />}</p>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={`Entry ${e.number}`}>
            <table className="w-full min-w-[420px] text-sm">
              <tbody>
                {e.lines.map((l, i) => (
                  <tr key={i} className="text-white/75">
                    <td className="py-1 pr-3">{l.account} {l.account_name}</td>
                    <td className="py-1 text-right tabular-nums">{l.debit_minor ? money(l.debit_minor, e.currency) : ""}</td>
                    <td className="py-1 pl-3 text-right tabular-nums">{l.credit_minor ? money(l.credit_minor, e.currency) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </div>
  );
}

export default function InvoiceDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: inv, error, reload } = useApi(`/finance/invoices/${id}`);
  const [run, busy] = useAction();
  const [dialog, setDialog] = useState(null);
  const [f, setF] = useState({});
  const close = () => { setDialog(null); setF({}); };
  const act = async (key, fn, msg) => { if (await run(key, fn, msg)) { close(); reload(); } };
  if (error) return <Alert>{error}</Alert>;
  if (!inv) return null;
  const open = ["issued", "partially_paid"].includes(inv.status);
  const edit = can("finance", "edit");
  return (
    <>
      <Link to="/finance/receivables" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Receivables</Link>
      <PageHeader title={inv.number ? `Invoice ${inv.number}` : "Draft invoice"} sub={`${inv.customer_name}${inv.so_number ? ` · ${inv.so_number}` : ""}${inv.milestone ? ` · ${inv.milestone.label}` : ""}`}
        actions={<>
          {inv.status === "draft" && edit && <Button busy={busy === "issue"} onClick={() => act("issue", () => api.post(`/finance/invoices/${id}/issue`, {}), "Invoice issued and posted")}>Issue invoice</Button>}
          {open && edit && <Button onClick={() => { setF({ amount: fromMinor(inv.balance_minor), date: today(), method: "bank_transfer", reference: "" }); setDialog("receipt"); }}>Record receipt</Button>}
          {open && edit && !inv.hold && <Button variant="ghost" busy={busy === "remind"} onClick={() => act("remind", () => api.post(`/finance/invoices/${id}/remind`), "Reminder sent")}>Send reminder</Button>}
          {open && edit && <Button variant="ghost" onClick={() => { setF({ reason: "" }); setDialog("hold"); }}>{inv.hold ? "Resume reminders" : "Pause reminders"}</Button>}
          {open && edit && <Button variant="ghost" onClick={() => { setF({ text: "", promise_date: "" }); setDialog("note"); }}>Add note</Button>}
          {["draft", "issued"].includes(inv.status) && !inv.paid_minor && can("finance", "approve") && can("finance", "edit") && <Button variant="danger" onClick={() => { setF({ reason: "" }); setDialog("void"); }}>Void</Button>}
        </>} />
      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-5">
          <section className="card p-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="break-words text-3xl font-bold tracking-tight tabular-nums text-white sm:text-4xl">{money(inv.balance_minor, inv.currency)}</p>
                <p className="mt-1 text-sm text-white/70">{inv.status === "paid" ? "Paid in full" : inv.status === "void" ? "Voided" : `Owed of ${money(inv.total_minor, inv.currency)}`}</p>
              </div>
              <div className="flex items-center gap-2"><Status value={inv.status} />{inv.overdue && <Status value="overdue" />}{inv.hold && <Badge tone="amber">reminders paused</Badge>}</div>
            </div>
            <div className="mt-6">
              <KeyVals items={[["Issued", inv.issue_date], ["Due", inv.due_date ? `${inv.due_date}${inv.overdue ? ` (${inv.days_overdue} days late)` : ""}` : `${inv.terms_days} days after issue`],
                ["Terms", `${inv.terms_days} days`], ["Send to", inv.customer_email], inv.promise_date && ["Promised to pay", inv.promise_date],
                inv.functional && inv.functional.currency !== inv.currency && ["Booked at", `${money(inv.functional.total_minor, inv.functional.currency)} (rate ${inv.functional.rate})`],
                inv.credit_note && ["Credit note", inv.credit_note.number]]} />
            </div>
          </section>
          <Card title="Lines">
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Invoice lines">
              <table className="w-full min-w-[480px] text-sm">
                <tbody>
                  {inv.lines.map((l, i) => (
                    <tr key={i} className="text-white/85">
                      <td className="py-1.5 pr-3">{l.description}</td>
                      <td className="py-1.5 text-right text-white/55">{l.qty} × {money(l.unit_price_minor, inv.currency)}</td>
                      <td className="py-1.5 pl-3 text-right tabular-nums">{money(l.amount_minor, inv.currency)}</td>
                    </tr>
                  ))}
                  <tr className="text-white/60"><td className="pt-3">Subtotal</td><td /><td className="pt-3 text-right tabular-nums">{money(inv.subtotal_minor, inv.currency)}</td></tr>
                  <tr className="text-white/60"><td>Tax {inv.tax_rate_pct}%</td><td /><td className="text-right tabular-nums">{money(inv.tax_minor, inv.currency)}</td></tr>
                  <tr className="font-semibold text-white"><td className="pt-1">Total</td><td /><td className="pt-1 text-right tabular-nums">{money(inv.total_minor, inv.currency)}</td></tr>
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="In the ledger"><Entries entries={inv.entries} /></Card>
        </div>
        <div className="min-w-0 space-y-5">
          <Card title="Receipts">
            {inv.receipts?.length ? (
              <ul className="space-y-2 text-sm">
                {inv.receipts.map((r) => (
                  <li key={r.id} className="flex justify-between gap-2">
                    <span className="text-white/75">{r.date} · {r.reference || r.method}{r.reconciled ? " · reconciled" : ""}</span>
                    <span className="tabular-nums text-emerald-300">{money(r.amount_minor, r.currency)}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-white/50">No money received yet.</p>}
          </Card>
          <Card title="Reminders and notes">
            {[...(inv.reminders || []).map((r) => ({ ...r, k: "r" })), ...(inv.notes || []).map((n) => ({ ...n, k: "n" }))]
              .sort((a, b) => new Date(b.at) - new Date(a.at)).map((x, i) => (
                <div key={i} className="mb-3 text-sm">
                  <div className="text-white/50">{fmtDateTime(x.at)} · {x.k === "r" ? <>Reminder <Status value={x.status} /></> : (x.by?.name || "")}</div>
                  {x.k === "r" ? <details className="text-white/80"><summary className="cursor-pointer">{x.subject}</summary><p className="mt-1 whitespace-pre-line text-white/70">{x.body}</p></details>
                    : <p className="text-white/80">{x.kind === "promise" ? `Promise to pay by ${x.promise_date}: ` : x.kind === "hold" ? "Reminders paused: " : x.kind === "resume" ? "Reminders resumed: " : ""}{x.text}</p>}
                </div>
              ))}
            {!inv.reminders?.length && !inv.notes?.length && <p className="text-sm text-white/50">Reminders go out automatically from 3 days before the due date.</p>}
          </Card>
        </div>
      </div>

      <FormDialog open={dialog === "receipt"} onOpenChange={close} title="Record receipt" busy={busy === "rc"} submitLabel="Record"
        onSubmit={() => {
          if (!(toMinor(f.amount) > 0)) { toast.error("Enter an amount greater than zero"); return; }
          act("rc", () => api.post(`/finance/invoices/${id}/receipts`, { amount_minor: toMinor(f.amount), date: f.date, method: f.method, reference: f.reference }), "Receipt recorded and posted");
        }}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label={`Amount (${inv.currency})`} required inputMode="decimal" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Received on" type="date" required max={today()} value={f.date || ""} onChange={(e) => setF({ ...f, date: e.target.value })} />
          <Select label="Method" value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}
            options={[{ value: "bank_transfer", label: "Bank transfer" }, { value: "usd_wire", label: "USD wire" }, { value: "check", label: "Check" }, { value: "cash", label: "Cash" }, { value: "card", label: "Card" }]} />
          <Input label="Reference" required value={f.reference || ""} onChange={(e) => setF({ ...f, reference: e.target.value })} placeholder="Bank or check reference" />
        </div>
      </FormDialog>
      <FormDialog open={dialog === "hold"} onOpenChange={close} title={inv.hold ? "Resume reminders" : "Pause reminders"} busy={busy === "h"}
        onSubmit={() => act("h", () => api.post(`/finance/invoices/${id}/hold`, { hold: !inv.hold, reason: f.reason }), inv.hold ? "Reminders resumed" : "Reminders paused")}>
        <Input label="Reason" required value={f.reason || ""} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="e.g. Customer disputes the quantity" />
      </FormDialog>
      <FormDialog open={dialog === "note"} onOpenChange={close} title="Add a collection note" busy={busy === "no"}
        onSubmit={() => act("no", () => api.post(`/finance/invoices/${id}/notes`, { text: f.text, promise_date: f.promise_date || null }), "Note saved")}>
        <TextArea label="Note" required value={f.text || ""} onChange={(e) => setF({ ...f, text: e.target.value })} />
        <Input label="Promised payment date (optional)" type="date" min={today()} value={f.promise_date || ""} onChange={(e) => setF({ ...f, promise_date: e.target.value })}
          hint="Reminders wait until this date." />
      </FormDialog>
      <FormDialog open={dialog === "void"} onOpenChange={close} title="Void invoice" busy={busy === "v"} submitLabel="Void invoice"
        description={inv.status === "issued" ? "A credit note reverses the ledger entry. The milestone can then be invoiced again." : "The draft is cancelled."}
        onSubmit={async () => { if (await run("v", () => api.post(`/finance/invoices/${id}/void`, { reason: f.reason }), "Invoice voided")) { close(); nav("/finance/receivables"); } }}>
        <Input label="Reason" required minLength={5} value={f.reason || ""} onChange={(e) => setF({ ...f, reason: e.target.value })} />
      </FormDialog>
    </>
  );
}
