/** New sales invoice (P12, Manager's form): posts on Create, no draft step. Corrections are made with a credit note. */
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { localToday } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { CustomerPicker, toMinor, useAction } from "@/components/biz";
import { amt, Panel, useFinance } from "./kit";

const TAX = [{ value: "vat", label: "12% VAT" }, { value: "zero_rated", label: "Zero-rated" }, { value: "exempt", label: "VAT-exempt" }];
const blank = () => ({ account: "4100", description: "", qty: "1", price: "", discount: "", tax_code: "vat" });
const lineAmount = (l) => Math.round(Number(l.qty || 0) * (toMinor(l.price || 0) || 0) * (1 - Number(l.discount || 0) / 100));

export default function SalesInvoiceForm() {
  const { companyId, company } = useFinance();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const { data: src } = useApi(sp.get("clone") ? `/finance/invoices/${sp.get("clone")}` : null);
  const { data: accts } = useApi(companyId ? "/finance/accounts" : null, { company_id: companyId });
  const income = (accts?.items || []).filter((a) => a.type === "income" && a.active !== false)
    .map((a) => ({ value: a.code, label: `${a.code} ${a.name}` }));
  const [f, setF] = useState({ issue_date: localToday(), due: "net", due_days: "", due_date: "", customer: sp.get("customer") ? { code: sp.get("customer"), name: sp.get("customer") } : null, description: "" });
  const [lines, setLines] = useState([blank()]);
  const [run, busy] = useAction();
  useEffect(() => {
    if (!src) return;
    setF((x) => ({ ...x, customer: { code: src.customer_code, name: src.customer_name }, description: src.description || "" }));
    setLines(src.lines.map((l) => ({ account: l.account || "4100", description: l.description, qty: String(l.qty),
      price: (l.unit_price_minor / 100).toFixed(2), discount: l.discount_pct ? String(l.discount_pct) : "", tax_code: l.tax_code || "vat" })));
  }, [src]);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const setLine = (i, k, v) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  const subtotal = lines.reduce((s, l) => s + lineAmount(l), 0);
  // What Create will post, from the server's own maths (same function as create), so the totals shown are the totals booked
  const [pv, setPv] = useState(null);
  const key = JSON.stringify([f.customer?.code, f.issue_date, lines.map((l) => [l.qty, l.price, l.discount, l.tax_code])]);
  useEffect(() => {
    if (!f.customer?.code || subtotal <= 0) { setPv(null); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api.post("/accounting/sales-invoices/preview", {
        company_id: companyId, customer_code: f.customer.code, issue_date: f.issue_date,
        lines: lines.map((l) => ({ account: l.account, description: l.description || "-", qty: Number(l.qty || 0),
          unit_price_minor: toMinor(l.price || 0) || 0, discount_pct: Number(l.discount || 0), tax_code: l.tax_code })),
      }).then((r) => live && setPv(r.data)).catch(() => live && setPv(null));
    }, 300);
    return () => { live = false; clearTimeout(t); };
  }, [key, companyId]); // eslint-disable-line react-hooks/exhaustive-deps
  const cur = pv?.currency || f.customer?.currency || company?.currency || "";

  const create = async () => {
    const body = {
      company_id: companyId, customer_code: f.customer?.code, issue_date: f.issue_date, due: f.due,
      ...(f.due === "net" && f.due_days !== "" && { due_days: Number(f.due_days) }), ...(f.due === "by" && { due_date: f.due_date }),
      description: f.description || null,
      lines: lines.map((l) => ({ account: l.account, description: l.description, qty: Number(l.qty || 0),
        unit_price_minor: toMinor(l.price || 0) || 0, discount_pct: Number(l.discount || 0), tax_code: l.tax_code })),
    };
    const r = await run("create", () => api.post("/accounting/sales-invoices", body), (res) => `Sales invoice ${res.data.number} created`);
    if (r) nav(`/finance/sales-invoices/${r.data.id}`);
  };

  return (
    <>
      <Link to="/finance/sales-invoices" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Sales invoices</Link>
      <PageHeader title="New sales invoice" sub={`${company?.label || ""}. Posts to the books when you create it; correct it later with a credit note.`} />
      <form onSubmit={(e) => { e.preventDefault(); create(); }} className="space-y-5">
        <Panel>
          <div className="grid gap-4 md:grid-cols-[repeat(3,minmax(0,1fr))]">
            <Input label="Issue date" type="date" max={localToday()} value={f.issue_date} onChange={(e) => set("issue_date", e.target.value)} />
            <div className="flex items-end gap-2">
              <Select label="Due date" className="w-40 shrink-0" value={f.due} onChange={(e) => set("due", e.target.value)}
                options={[{ value: "immediate", label: "Immediately" }, { value: "net", label: "Terms (days)" }, { value: "by", label: "By date" }]} />
              {f.due === "net" && <Input aria-label="Days until due" className="flex-1" type="number" min="0" placeholder="Per terms" title="Payment terms in days. Leave blank to use the customer's payment terms"
                value={f.due_days} onChange={(e) => set("due_days", e.target.value)} />}
              {f.due === "by" && <Input aria-label="Due date" className="flex-1" type="date" min={f.issue_date} value={f.due_date}
                onChange={(e) => set("due_date", e.target.value)} />}
            </div>
            <Input label="Invoice number" value="Given on create" disabled />
            <div className="md:col-span-2">
              <CustomerPicker value={f.customer?.code || ""} onChange={(c) => set("customer", c)}
                path="/accounting/customers" params={{ company_id: companyId }} />
            </div>
            <Input label="Description" className="md:col-span-3" value={f.description} onChange={(e) => set("description", e.target.value)}
              placeholder="Shown on the invoice" />
          </div>
        </Panel>

        <Panel title="Lines" bodyClassName="space-y-3">
          {lines.map((l, i) => (
            <div key={i} className="grid grid-cols-12 items-end gap-x-2 gap-y-3 rounded-xl bg-white/[0.03] p-3">
              <Select label="Account" className="col-span-12 sm:col-span-5" aria-label={`Line ${i + 1} account`} value={l.account} options={income}
                onChange={(e) => setLine(i, "account", e.target.value)} />
              <Input label="Description" className="col-span-12 sm:col-span-7" aria-label={`Line ${i + 1} description`} required value={l.description}
                onChange={(e) => setLine(i, "description", e.target.value)} />
              <Input label="Qty" className="col-span-4 sm:col-span-2" aria-label={`Line ${i + 1} quantity`} type="number" min="0" step="any" value={l.qty}
                onChange={(e) => setLine(i, "qty", e.target.value)} />
              <Input label={cur ? `Unit price (${cur})` : "Unit price"} className="col-span-8 sm:col-span-3" aria-label={`Line ${i + 1} unit price`} inputMode="decimal" required value={l.price}
                onChange={(e) => setLine(i, "price", e.target.value)} />
              <Input label="Discount %" className="col-span-5 sm:col-span-2" aria-label={`Line ${i + 1} discount`} type="number" min="0" max="99" step="any" value={l.discount}
                onChange={(e) => setLine(i, "discount", e.target.value)} />
              <Select label="Tax" className="col-span-7 sm:col-span-3" aria-label={`Line ${i + 1} tax`} value={l.tax_code} options={TAX}
                onChange={(e) => setLine(i, "tax_code", e.target.value)} />
              <div className="col-span-12 flex items-center justify-end gap-3 sm:col-span-2">
                <p className="whitespace-nowrap text-sm font-medium tabular-nums text-white">{amt(lineAmount(l))}</p>
                <Button type="button" variant="ghost" className="min-h-11 min-w-11" aria-label={`Remove line ${i + 1}`} disabled={lines.length === 1}
                  onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
              </div>
            </div>
          ))}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <Button type="button" variant="ghost" onClick={() => setLines((ls) => [...ls, blank()])}><Plus size={14} /> Add line</Button>
            <div className="ml-auto space-y-1 text-sm text-white/60" aria-live="polite">
              <p className="flex justify-between gap-6">Subtotal, before VAT {cur && <span className="text-white/40">({cur})</span>}
                <span className="tabular-nums text-white">{amt(pv?.subtotal_minor ?? subtotal)}</span></p>
              {pv ? (
                <>
                  <p className="flex justify-between gap-6">{pv.vat_rate_pct ? `VAT ${pv.vat_rate_pct}%` : pv.export ? "VAT (export, zero-rated)" : "VAT"}
                    <span className="tabular-nums text-white">{amt(pv.tax_minor)}</span></p>
                  <p className="flex justify-between gap-6 border-t border-white/10 pt-1 text-white">Total to bill
                    <span className="text-[17px] font-semibold tabular-nums">{pv.currency} {amt(pv.total_minor)}</span></p>
                  {pv.currency !== pv.books_currency && (
                    <p className="text-xs text-white/50">Booked as {pv.books_currency} {amt(pv.books_total_minor)} at {Number(pv.fx_rate).toFixed(4)} {pv.books_currency} per {pv.currency}</p>
                  )}
                </>
              ) : <p className="text-xs">VAT and the total show once a customer and a price are entered.</p>}
              <p className="text-xs text-white/50">Unit prices exclude VAT; VAT is added on top.</p>
            </div>
          </div>
        </Panel>

        {!f.customer && <Alert kind="info">Choose the customer to bill.</Alert>}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={busy === "create"} disabled={!f.customer || subtotal <= 0}>Create</Button>
          <Button type="button" variant="ghost" onClick={() => nav("/finance/sales-invoices")}>Cancel</Button>
        </div>
      </form>
    </>
  );
}
