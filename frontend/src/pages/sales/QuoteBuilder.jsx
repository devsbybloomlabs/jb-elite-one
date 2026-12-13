import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { Alert, Badge, Button, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { isClosedStage, stageLabel } from "./deals";
import { Card, CustomerPicker, SkuPicker, fromMinor, toMinor, useAction } from "@/components/biz";

// a discount stays within 0..100 so the summary never shows a negative total
const clampPct = (v) => {
  const cleaned = String(v).replace(/[^\d.]/g, "");
  const n = parseFloat(cleaned);
  return Number.isNaN(n) ? cleaned : n > 100 ? "100" : cleaned;
};
const blank = () => ({ sku: "", description: "", qty: 1, discount_pct: "", price: "", list: null, available: null });

export default function QuoteBuilder() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [customer, setCustomer] = useState(params.get("customer") || "");
  const [opportunity, setOpportunity] = useState(params.get("opportunity") || params.get("deal") || "");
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
    }).catch((e) => setErr(errorText(e, "Could not load this quotation.")));
  }, [id]);
  useEffect(() => {
    if (!customer) { setDetail(null); return; }
    api.get(`/customers/${customer}`).then(({ data }) => {
      setDetail(data);
      if (id) return;
      if (opportunity) { prefill(data.opportunities.find((o) => o.id === opportunity), data); return; }
      // SALES-5: exactly one open RFQ-stage deal is the one being quoted, so preselect it
      const rfqs = (data.opportunities || []).filter((o) => o.stage === "rfq");
      if (rfqs.length === 1) { setOpportunity(rfqs[0].id); prefill(rfqs[0], data); }
    }).catch(() => setDetail(null));
  }, [customer]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Load the deal's RFQ items as quote lines, with description, list price and stock from the catalog. */
  const prefill = async (opp, cust = detail) => {
    const items = opp?.rfq?.items || [];
    if (!items.length) return;
    const cur = cust?.currency || "PHP";
    const rows = await Promise.all(items.map(async (it) => {
      const hit = await api.get("/catalog", { params: { q: it.sku, company_id: cust?.company_id, currency: cur, limit: 10 } })
        .then((r) => r.data.items.find((x) => x.sku === it.sku)).catch(() => null);
      return { ...blank(), sku: it.sku, qty: it.qty, description: hit?.description || "", list: hit?.list_price_minor ?? null, available: hit?.available ?? null };
    }));
    setLines((cur0) => {
      const typed = cur0.filter((l) => l.sku);
      return typed.length ? [...typed, ...rows.filter((r) => !typed.some((l) => l.sku === r.sku))] : rows;
    });
  };
  const pickDeal = (oid) => {
    setOpportunity(oid);
    if (oid) prefill(detail?.opportunities.find((o) => o.id === oid));
  };

  const currency = detail?.currency || "PHP";
  const total = useMemo(() => lines.reduce((s, l) => {
    const unit = l.price ? toMinor(l.price) : l.list != null ? Math.round(l.list * (1 - Math.min(100, Math.max(0, parseFloat(l.discount_pct) || 0)) / 100)) : 0;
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
    <div className="pb-24 lg:pb-0">
      <PageHeader title={id ? "Edit quotation" : "New quotation"}
        sub="Prices come from the approved list. Stock is reserved as soon as you save, so no one else can promise the same units." />
      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-4">
          <Card>
            <div className="grid gap-3 sm:grid-cols-2">
              <CustomerPicker value={customer} disabled={!!id} onChange={(c) => { setCustomer(c.code); setOpportunity(""); setContactId(""); }} />
              <Select label="Contact" value={contactId} onChange={(e) => setContactId(e.target.value)} placeholder="Primary contact"
                options={[{ value: "", label: "Primary contact" }, ...(detail?.contacts || []).filter((c) => c.active !== false || c.id === contactId).map((c) => ({ value: c.id, label: `${c.name}${c.title ? `, ${c.title}` : ""}` }))]} />
              {!id && detail?.opportunities?.length > 0 && (
                <Select label="Deal (optional)" value={opportunity} onChange={(e) => pickDeal(e.target.value)}
                  options={[{ value: "", label: "None" }, ...detail.opportunities.filter((o) => !isClosedStage(o.stage)).map((o) => ({ value: o.id, label: `${o.title} (${stageLabel(o.stage)})` }))]} />
              )}
            </div>
          </Card>
          <Card title="Items">
            <div className="space-y-3">
              {lines.map((l, i) => (
                <div key={i} className="grid gap-2 rounded-xl bg-inset p-3 sm:grid-cols-[1fr_80px_100px_130px_auto] sm:items-end">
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
                  <Input label="Discount %" inputMode="decimal" value={l.discount_pct} disabled={!!l.price} onChange={(e) => setLine(i, { discount_pct: clampPct(e.target.value) })} />
                  <Input label={`Price (${currency})`} inputMode="decimal" value={l.price} placeholder={l.list != null ? fromMinor(l.list) : "required"}
                    onChange={(e) => setLine(i, { price: e.target.value })} />
                  <Button type="button" variant="ghost" aria-label={`Remove line ${i + 1}`} onClick={() => setLines(lines.length > 1 ? lines.filter((_, j) => j !== i) : [blank()])}><Trash2 size={14} /></Button>
                </div>
              ))}
              <Button type="button" variant="ghost" onClick={() => setLines([...lines, blank()])}><Plus size={14} /> Add item</Button>
            </div>
          </Card>
          <Card><Textarea label="Notes for the customer" hint="Printed on the quotation, for example delivery or installation terms." value={notes} onChange={(e) => setNotes(e.target.value)} /></Card>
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
      {/* phones: the total and Save stay in reach above the tab bar instead of sitting at the end of a long form. It drops
          to the screen edge when the tab bar steps aside, and a focused field is scrolled clear of it (SALES-21,
          lib/keepInView.js) */}
      <div style={{ bottom: "var(--bottom-bar-h)" }} data-sticky-bottom data-follow-bar data-testid="quote-total-bar"
           className="fixed inset-x-0 z-30 flex items-center gap-3 bg-ink-800 px-4 py-2.5 lg:hidden">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] text-white/50">{err ? <span role="alert" className="text-red-300">{err}</span> : "Estimated total"}</p>
          <p className="text-[18px] font-bold tabular-nums">{fmtMoney(total, currency)}</p>
        </div>
        <Button busy={busy === "save"} disabled={!customer} onClick={save}>{id ? "Save" : "Save and reserve"}</Button>
      </div>
    </div>
  );
}
