import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, SkuPicker, fromMinor, toMinor, useAction } from "@/components/biz";

const blank = () => ({ sku: "", description: "", qty: 1, discount_pct: "", price: "", list: null, available: null });

export default function QuoteBuilder() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const { data: customers } = useApi("/customers", { limit: 500 });
  const [customer, setCustomer] = useState(params.get("customer") || "");
  const [opportunity, setOpportunity] = useState(params.get("opportunity") || "");
  const [contactId, setContactId] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState([blank()]);
  const [detail, setDetail] = useState(null);
  const [run, busy] = useAction();
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!id) return;
    api.get(`/quotations/${id}`).then(({ data: q }) => {
      setCustomer(q.customer_code); setNotes(q.notes || ""); setContactId(q.contact?.id || "");
      setLines(q.lines.map((l) => ({ sku: l.sku, description: l.description, qty: l.qty, list: l.list_price_minor, available: null,
        discount_pct: l.pricing_exception || !l.discount_pct ? "" : String(l.discount_pct),
        price: l.pricing_exception || l.unit_price_minor > l.list_price_minor ? fromMinor(l.unit_price_minor) : "" })));
    });
  }, [id]);
  useEffect(() => {
    if (!customer) { setDetail(null); return; }
    api.get(`/customers/${customer}`).then(({ data }) => {
      setDetail(data);
      if (!id && opportunity) {
        const opp = data.opportunities.find((o) => o.id === opportunity);
        if (opp?.rfq?.items?.length) setLines(opp.rfq.items.map((it) => ({ ...blank(), sku: it.sku, qty: it.qty })));
      }
    }).catch(() => setDetail(null));
  }, [customer]); // eslint-disable-line react-hooks/exhaustive-deps

  const currency = detail?.currency || "PHP";
  const total = useMemo(() => lines.reduce((s, l) => {
    const unit = l.price ? toMinor(l.price) : l.list != null ? Math.round(l.list * (1 - (parseFloat(l.discount_pct) || 0) / 100)) : 0;
    return s + unit * (l.qty || 0);
  }, 0), [lines]);
  const setLine = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const needsApproval = lines.some((l) => (parseFloat(l.discount_pct) || 0) > 0 || (l.price && l.list == null) || (l.price && l.list != null && toMinor(l.price) < l.list));

  const save = async () => {
    setErr("");
    const body = {
      lines: lines.filter((l) => l.sku).map((l) => ({
        sku: l.sku, qty: +l.qty, description: l.description || null,
        discount_pct: l.discount_pct ? parseFloat(l.discount_pct) : null,
        unit_price_minor: l.price ? toMinor(l.price) : null,
      })),
      contact_id: contactId || null, notes: notes || null,
    };
    if (!body.lines.length) { setErr("Add at least one item."); return; }
    const r = await run("save", () => (id ? api.put(`/quotations/${id}`, body)
      : api.post("/quotations", { ...body, customer_code: customer, opportunity_id: opportunity || null })), "Quotation saved, stock reserved");
    if (r) nav(`/sales/quotations/${r.data.id}`);
  };

  return (
    <>
      <PageHeader title={id ? "Edit quotation" : "New quotation"}
        sub="Prices come from the approved list. Stock is reserved as soon as you save, so no one else can promise the same units." />
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <Card>
            <div className="grid gap-3 sm:grid-cols-2">
              <Select label="Customer" value={customer} disabled={!!id} onChange={(e) => { setCustomer(e.target.value); setOpportunity(""); }}
                placeholder="Choose a customer" options={(customers?.items || []).map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))} />
              <Select label="Contact" value={contactId} onChange={(e) => setContactId(e.target.value)} placeholder="Primary contact"
                options={[{ value: "", label: "Primary contact" }, ...(detail?.contacts || []).map((c) => ({ value: c.id, label: `${c.name}${c.title ? `, ${c.title}` : ""}` }))]} />
              {!id && detail?.opportunities?.length > 0 && (
                <Select label="Deal (optional)" value={opportunity} onChange={(e) => setOpportunity(e.target.value)}
                  options={[{ value: "", label: "None" }, ...detail.opportunities.filter((o) => !["won", "lost"].includes(o.stage)).map((o) => ({ value: o.id, label: o.title }))]} />
              )}
            </div>
          </Card>
          <Card title="Items">
            <div className="space-y-3">
              {lines.map((l, i) => (
                <div key={i} className="grid gap-2 rounded-xl bg-black/25 p-3 sm:grid-cols-[1fr_80px_100px_130px_auto] sm:items-end">
                  <div>
                    <p className="mb-1.5 text-xs font-medium text-white/60">Part</p>
                    <SkuPicker value={l.sku} companyId={detail?.company_id} currency={currency} label={`Part for line ${i + 1}`}
                      onChange={(it) => setLine(i, { sku: it.sku, description: it.description, list: it.list_price_minor, available: it.available })} />
                    {l.sku && (
                      <p className="mt-1 text-xs text-white/45">
                        {l.description} · {l.list != null ? `list ${fmtMoney(l.list, currency)}` : <span className="text-amber-300">no list price</span>}
                        {l.available != null && <> · <span className={l.available >= l.qty ? "text-emerald-300" : "text-amber-300"}>{l.available} in stock</span></>}
                      </p>
                    )}
                  </div>
                  <Input label="Qty" type="number" min="1" value={l.qty} onChange={(e) => setLine(i, { qty: +e.target.value })} />
                  <Input label="Discount %" inputMode="decimal" value={l.discount_pct} disabled={!!l.price} onChange={(e) => setLine(i, { discount_pct: e.target.value })} />
                  <Input label={`Price (${currency})`} inputMode="decimal" value={l.price} placeholder={l.list != null ? fromMinor(l.list) : "required"}
                    onChange={(e) => setLine(i, { price: e.target.value })} />
                  <Button type="button" variant="ghost" aria-label={`Remove line ${i + 1}`} onClick={() => setLines(lines.length > 1 ? lines.filter((_, j) => j !== i) : [blank()])}><Trash2 size={14} /></Button>
                </div>
              ))}
              <Button type="button" variant="ghost" onClick={() => setLines([...lines, blank()])}><Plus size={14} /> Add item</Button>
            </div>
          </Card>
          <Card><Input label="Notes for the customer" value={notes} onChange={(e) => setNotes(e.target.value)} /></Card>
        </div>
        <aside className="space-y-4">
          <Card title="Summary" className="lg:sticky lg:top-4">
            <p className="text-xs text-white/45">Estimated total</p>
            <p className="mt-1 text-2xl font-bold tabular-nums">{fmtMoney(total, currency)}</p>
            {needsApproval && <div className="mt-3"><Badge tone="amber">Needs approval before sending</Badge></div>}
            <p className="mt-3 text-xs text-white/45">Lead times and reservations are confirmed when you save.</p>
            <Alert>{err}</Alert>
            <Button className="mt-4 w-full" busy={busy === "save"} disabled={!customer} onClick={save}>{id ? "Save changes" : "Save and reserve stock"}</Button>
          </Card>
        </aside>
      </div>
    </>
  );
}
