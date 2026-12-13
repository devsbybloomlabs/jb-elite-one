// CSX-03 pricing for purchasing and top management: quotations and requests for quotation.
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { useState } from "react";
import { NavLink, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { errorText, portalApi } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { Alert, Button, Input, Select } from "@/components/ui";
import { BackLink, Facts, fmtDate, Header, Pager, Panel, Pill, RowList, TextArea, usePortalApi, PortalNotFound } from "@/pages/portal/ui";

const LIMIT = 20;

function Tabs() {
  const cls = ({ isActive }) => tabClass(isActive);
  return (
    <TabRow plain aria-label="Pricing" className="mb-4">
      <NavLink to="/portal/quotes" end className={cls}>Quotations</NavLink>
      <NavLink to="/portal/quotes/rfqs" className={cls}>My RFQs</NavLink>
    </TabRow>
  );
}

function QuoteList() {
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const [skip, setSkip] = useState(0);
  const { data, error, loading } = usePortalApi("/quotes", { status: status || undefined, limit: LIMIT, skip });
  return (
    <>
      <Header title="Quotes & RFQs" sub="Prices quoted to your company and your requests for quotation"
              actions={<Button onClick={() => nav("/portal/quotes/rfq/new")}><Plus size={15} aria-hidden="true" /> New RFQ</Button>} />
      <Tabs />
      <Select label="Status" className="mb-4 max-w-xs" value={status} onChange={(e) => { setStatus(e.target.value); setSkip(0); }}
              options={[{ value: "", label: "All quotations" }, { value: "sent", label: "Open" }, { value: "accepted", label: "Accepted" },
                        { value: "lost,expired", label: "Declined or expired" }]} />
      <RowList label="Quotations" items={data?.items} loading={loading} error={error} empty="No quotations yet."
        to={(x) => `/portal/quotes/${x.id}`}
        render={(x) => (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="font-semibold text-white">{x.number}</p>
              <p className="text-xs text-white/65">{x.line_count} item{x.line_count === 1 ? "" : "s"}{x.valid_until ? ` · valid until ${fmtDate(x.valid_until)}` : ""}</p>
            </div>
            <div className="ml-auto flex flex-col items-end gap-1">
              <p className="whitespace-nowrap font-semibold tabular-nums text-white">{fmtMoney(x.total_minor, x.currency)}</p>
              <Pill value={x.status} />
            </div>
          </div>
        )} />
      <Pager total={data?.total} skip={skip} limit={LIMIT} onChange={setSkip} />
    </>
  );
}

/** P24 (FLOW-7): accept a sent quotation by giving the PO number; the account manager records it. */
function SendPo({ quote, sent, onSent }) {
  const [f, setF] = useState({ number: "", note: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (sent) {
    return <p className="mt-3 rounded-xl bg-jb/10 px-3 py-2 text-sm text-white/80" role="status">PO {sent.number} sent on {fmtDate(sent.at)}. Your account manager will confirm the order.</p>;
  }
  const submit = async (e) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try { onSent((await portalApi.post(`/quotes/${quote.id}/po`, f)).data.po_sent); } catch (e2) { setErr(errorText(e2)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="mt-4 space-y-3 rounded-xl bg-white/[0.03] p-4" data-testid="portal-send-po">
      <p className="text-sm font-semibold text-white">Accept this quotation</p>
      <p className="text-xs text-white/60">Enter your purchase order number. Your JB Elite account manager confirms the order.</p>
      <Input label="Your PO number" required value={f.number} onChange={(e) => setF({ ...f, number: e.target.value })} />
      <Input label="Note (optional)" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
      <Alert>{err}</Alert>
      <Button type="submit" busy={busy}>Send PO number</Button>
    </form>
  );
}

function QuoteDetail() {
  const { id } = useParams();
  const { data: x, error } = usePortalApi(`/quotes/${id}`);
  const [sent, setSent] = useState(null);
  if (error) return <><BackLink to="/portal/quotes">Back to quotations</BackLink><Alert>{error}</Alert></>;
  if (!x) return null;
  return (
    <>
      <BackLink to="/portal/quotes">Back to quotations</BackLink>
      <Header title={x.number} actions={<Pill value={x.status} />} />
      <div className="space-y-4">
        <Panel>
          <Facts items={[["Total", fmtMoney(x.total_minor, x.currency)], ["Valid until", fmtDate(x.valid_until)],
            ["Sent", fmtDate(x.sent_at)], ["Lead time", x.lead_time_days ? `${x.lead_time_days} days` : "From stock"],
            x.customer_po && ["Your PO", x.customer_po]]} />
        </Panel>
        <Panel title="Items">
          <ul className="divide-y divide-white/[0.06]">
            {x.lines.map((l, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 py-2.5 text-sm">
                <span className="min-w-0">
                  <span className="block text-white">{l.description}</span>
                  <span className="block text-xs text-white/60">{l.sku} · {l.qty} x {fmtMoney(l.unit_price_minor, x.currency)}
                    {l.discount_pct ? ` · ${l.discount_pct}% off` : ""}</span>
                </span>
                <span className="text-right font-semibold tabular-nums text-white">{fmtMoney(l.line_total_minor, x.currency)}</span>
              </li>
            ))}
          </ul>
          {x.status === "sent" && <SendPo quote={x} onSent={setSent} sent={sent || x.po_sent} />}
        </Panel>
      </div>
    </>
  );
}

function RfqList() {
  const nav = useNavigate();
  const [skip, setSkip] = useState(0);
  const { data, error, loading } = usePortalApi("/rfqs", { limit: LIMIT, skip });
  return (
    <>
      <Header title="Quotes & RFQs" sub="Prices quoted to your company and your requests for quotation"
              actions={<Button onClick={() => nav("/portal/quotes/rfq/new")}><Plus size={15} aria-hidden="true" /> New RFQ</Button>} />
      <Tabs />
      <RowList label="Requests for quotation" items={data?.items} loading={loading} error={error}
        empty="No RFQs sent from the portal yet."
        render={(r) => (
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold text-white">{r.title}</p>
              <Pill value={r.status} />
            </div>
            <p className="text-xs text-white/65">{r.number}{r.reference ? ` · your ref ${r.reference}` : ""} · sent {fmtDate(r.created_at)}
              {r.requested_by ? ` by ${r.requested_by}` : ""}</p>
            <p className="mt-1 text-sm text-white/80">{r.items.map((i) => `${i.qty} x ${i.description}`).join(", ")}</p>
            {r.quotes.length > 0 && <p className="mt-1 text-xs text-jb-soft">Quoted: {r.quotes.map((q) => q.number).join(", ")}</p>}
          </div>
        )} />
      <Pager total={data?.total} skip={skip} limit={LIMIT} onChange={setSkip} />
    </>
  );
}

function NewRfq() {
  const nav = useNavigate();
  const [f, setF] = useState({ title: "", reference: "", needed_by: "", notes: "" });
  const [items, setItems] = useState([{ description: "", sku: "", qty: 1 }]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const setItem = (i, k) => (e) => setItems(items.map((it, j) => (j === i ? { ...it, [k]: e.target.value } : it)));
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = { title: f.title, reference: f.reference || null, needed_by: f.needed_by || null, notes: f.notes || null,
        items: items.map((it) => ({ description: it.description, sku: it.sku || null, qty: Number(it.qty) })) };
      const { data } = await portalApi.post("/rfq", body);
      toast.success(`RFQ ${data.number} sent. Your account manager will reply with a quotation.`);
      nav("/portal/quotes/rfqs");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <BackLink to="/portal/quotes/rfqs">Back to RFQs</BackLink>
      <Header title="New request for quotation" sub="Tell us what you need. Your JB Elite account manager replies with a quotation." />
      <form onSubmit={submit} className="space-y-4">
        <Panel className="space-y-4">
          <Input label="What do you need?" required minLength={3} placeholder="Spare parts for line 2" value={f.title} onChange={set("title")} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Your reference" placeholder="Your RFQ or PR number" value={f.reference} onChange={set("reference")} />
            <Input label="Needed by" type="date" value={f.needed_by} onChange={set("needed_by")} />
          </div>
        </Panel>
        <Panel title="Items">
          <div className="space-y-4">
            {items.map((it, i) => (
              <fieldset key={i} className="grid gap-3 rounded-xl border border-white/10 p-3 sm:grid-cols-[1fr_160px_100px_auto] sm:items-end">
                <legend className="sr-only">Item {i + 1}</legend>
                <Input label={`Item ${i + 1} description`} required minLength={2} value={it.description} onChange={setItem(i, "description")} />
                <Input label="Part number (if known)" value={it.sku} onChange={setItem(i, "sku")} />
                <Input label="Quantity" type="number" min={1} required value={it.qty} onChange={setItem(i, "qty")} />
                <Button type="button" variant="ghost" aria-label={`Remove item ${i + 1}`} disabled={items.length === 1}
                        onClick={() => setItems(items.filter((_, j) => j !== i))}><Trash2 size={15} aria-hidden="true" /></Button>
              </fieldset>
            ))}
          </div>
          <Button type="button" variant="ghost" className="mt-3" disabled={items.length >= 50}
                  onClick={() => setItems([...items, { description: "", sku: "", qty: 1 }])}>
            <Plus size={15} aria-hidden="true" /> Add item
          </Button>
        </Panel>
        <Panel>
          <TextArea id="rfq-notes" label="Notes" placeholder="Delivery site, brand preferences, anything else" value={f.notes} onChange={set("notes")} />
        </Panel>
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy} className="w-full sm:w-auto">Send RFQ</Button>
      </form>
    </>
  );
}

export default function Pricing() {
  return (
    <Routes>
      <Route index element={<QuoteList />} />
      <Route path="rfqs" element={<RfqList />} />
      <Route path="rfq/new" element={<NewRfq />} />
      <Route path=":id" element={<QuoteDetail />} />
      <Route path="*" element={<PortalNotFound />} />
    </Routes>
  );
}
