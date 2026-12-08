/** Sales Invoices tab: Manager's list, the New Sales Invoice form (posts on Create) and the paper view. */
import { useMemo, useState } from "react";
import { Link, Route, Routes, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { localToday } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { Box, DueStatus, Loading, MgrButton, MgrList, num, useAcct } from "./components";

export default function SalesInvoices() {
  return (
    <Routes>
      <Route index element={<InvoiceList />} />
      <Route path="new" element={<InvoiceForm />} />
      <Route path=":id" element={<InvoiceView />} />
    </Routes>
  );
}

function InvoiceList() {
  const { companyId, company } = useAcct();
  const [sp] = useSearchParams();
  const [q, setQ] = useState(sp.get("q") || "");
  const dq = useDebounced(q);
  const { data, error, loading } = useApi("/finance/invoices", { company_id: companyId, ...(dq && { q: dq }) });
  const today = localToday();
  const home = company?.currency;
  const rows = (data?.items || []).filter((i) => !["draft", "issuing"].includes(i.status));
  const foreign = rows.some((r) => r.currency !== home);
  const inHome = (k) => (r) => (r.currency === home ? r[k] : 0);
  return (
    <MgrList id="sales-invoices" title="Sales Invoices" newTo="/accounting/sales-invoices/new" newLabel="New Sales Invoice"
      search={q} onSearch={setQ} loading={loading} error={error} rows={rows}
      viewTo={(r) => `/accounting/sales-invoices/${r.id}`}
      columns={[
        { key: "issue_date", nowrap: true, label: "Issue date" },
        { key: "due_date", nowrap: true, label: "Due date" },
        { key: "number", nowrap: true, label: "Reference" },
        { key: "customer_name", label: "Customer", render: (r) => <Link to={`/accounting/customers?q=${encodeURIComponent(r.customer_code)}`}>{r.customer_name}</Link> },
        { key: "description", label: "Description", render: (r) => r.description || r.milestone?.label || r.so_number || "" },
        { key: "currency", label: "Currency", hide: !foreign },
        { key: "total_minor", label: "Invoice amount", num: true, total: inHome("total_minor") },
        { key: "balance_minor", label: "Balance due", num: true, total: inHome("balance_minor") },
        { key: "status", label: "Status", render: (r) => <DueStatus status={r.status} dueDate={r.due_date} daysOverdue={r.days_overdue} today={today} /> },
      ]}
    />
  );
}

const blankLine = () => ({ account: "4100", description: "", qty: 1, unit_price: "", discount_pct: "", tax_code: "vat" });
const toMinor = (v) => Math.round(Number(String(v).replace(/,/g, "")) * 100) || 0;

function InvoiceForm() {
  const { companyId } = useAcct();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const clone = useApi(sp.get("clone") ? `/finance/invoices/${sp.get("clone")}` : null);
  const accounts = useApi("/finance/accounts", { company_id: companyId });
  const income = (accounts.data?.items || []).filter((a) => a.type === "income" && a.active !== false);
  const [custQ, setCustQ] = useState("");
  const dcq = useDebounced(custQ);
  const custs = useApi(dcq ? "/accounting/customers" : null, { company_id: companyId, q: dcq });
  const [f, setF] = useState({ issue_date: localToday(), due: "net", due_days: "", due_date: "", customer: null,
    description: "", lines: [blankLine()] });
  const [busy, setBusy] = useState(false);
  const [seeded, setSeeded] = useState(false);
  if (clone.data && !seeded) {
    setSeeded(true);
    setF((x) => ({ ...x, customer: { code: clone.data.customer_code, name: clone.data.customer_name },
      description: clone.data.description || "",
      lines: clone.data.lines.map((l) => ({ account: l.account || "4100", description: l.description, qty: l.qty,
        unit_price: (l.unit_price_minor / 100).toFixed(2), discount_pct: l.discount_pct || "", tax_code: l.tax_code || "vat" })) }));
  }
  const subtotal = f.lines.reduce((s, l) => s + Math.round(Number(l.qty || 0) * toMinor(l.unit_price) * (1 - Number(l.discount_pct || 0) / 100)), 0);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const setLine = (i, k, v) => setF((x) => ({ ...x, lines: x.lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)) }));

  const create = async () => {
    if (!f.customer) { toast.error("Choose a customer"); return; }
    setBusy(true);
    try {
      const body = { company_id: companyId, customer_code: f.customer.code, issue_date: f.issue_date, due: f.due,
        ...(f.due === "net" && f.due_days !== "" && { due_days: Number(f.due_days) }),
        ...(f.due === "by" && { due_date: f.due_date }), description: f.description || null,
        lines: f.lines.map((l) => ({ account: l.account, description: l.description, qty: Number(l.qty || 0),
          unit_price_minor: toMinor(l.unit_price), discount_pct: Number(l.discount_pct || 0), tax_code: l.tax_code })) };
      const r = await api.post("/accounting/sales-invoices", body);
      toast.success(`Sales invoice ${r.data.number} created`);
      nav(`/accounting/sales-invoices/${r.data.id}`);
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Box title="New Sales Invoice">
      <div className="grid gap-4" style={{ maxWidth: 900 }}>
        <div className="flex flex-wrap gap-6">
          <Field label="Issue date" id="si-issue">
            <input id="si-issue" type="date" value={f.issue_date} max={localToday()} onChange={(e) => set("issue_date", e.target.value)} />
          </Field>
          <Field label="Due date" id="si-due">
            <div className="flex items-center gap-2">
              <select id="si-due" value={f.due} onChange={(e) => set("due", e.target.value)}>
                <option value="immediate">Immediate</option>
                <option value="net">Net</option>
                <option value="by">By</option>
              </select>
              {f.due === "net" && <><input type="number" min="0" aria-label="Days" placeholder="Customer terms" style={{ width: 120 }}
                value={f.due_days} onChange={(e) => set("due_days", e.target.value)} /> days</>}
              {f.due === "by" && <input type="date" aria-label="Due by" value={f.due_date} onChange={(e) => set("due_date", e.target.value)} />}
            </div>
          </Field>
          <Field label="Reference" id="si-ref">
            <input id="si-ref" type="text" value="Automatic" disabled style={{ color: "#888" }} />
          </Field>
        </div>
        <Field label="Customer" id="si-cust">
          {f.customer ? (
            <div className="flex items-center gap-2">
              <strong>{f.customer.name}</strong> <span style={{ color: "#888" }}>{f.customer.code}</span>
              <MgrButton small onClick={() => set("customer", null)}>Change</MgrButton>
            </div>
          ) : (
            <div style={{ maxWidth: 420 }}>
              <input id="si-cust" type="search" placeholder="Search customers by name or code" value={custQ}
                onChange={(e) => setCustQ(e.target.value)} style={{ width: "100%" }} />
              {(custs.data?.items || []).slice(0, 8).map((c) => (
                <button key={c.code} type="button" className="mgr-link block w-full py-1 text-left"
                  onClick={() => { set("customer", c); setCustQ(""); }}>
                  {c.name} <span style={{ color: "#888" }}>{c.code} · {c.currency}</span>
                </button>
              ))}
            </div>
          )}
        </Field>
        <Field label="Description" id="si-desc">
          <input id="si-desc" type="text" value={f.description} onChange={(e) => set("description", e.target.value)} style={{ width: "100%", maxWidth: 600 }} />
        </Field>
        <div className="overflow-x-auto">
          <table className="mgr-table">
            <thead><tr><th>Account</th><th>Description</th><th className="num">Qty</th><th className="num">Unit price</th>
              <th className="num">Discount %</th><th>Tax code</th><th className="num">Amount</th><th /></tr></thead>
            <tbody>
              {f.lines.map((l, i) => {
                const amt = Math.round(Number(l.qty || 0) * toMinor(l.unit_price) * (1 - Number(l.discount_pct || 0) / 100));
                return (
                  <tr key={i}>
                    <td><select aria-label={`Line ${i + 1} account`} value={l.account} onChange={(e) => setLine(i, "account", e.target.value)}>
                      {income.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}
                    </select></td>
                    <td><input type="text" aria-label={`Line ${i + 1} description`} value={l.description} style={{ width: 220 }}
                      onChange={(e) => setLine(i, "description", e.target.value)} /></td>
                    <td className="num"><input type="number" min="0" step="any" aria-label={`Line ${i + 1} quantity`} value={l.qty} style={{ width: 70 }}
                      onChange={(e) => setLine(i, "qty", e.target.value)} /></td>
                    <td className="num"><input type="text" inputMode="decimal" aria-label={`Line ${i + 1} unit price`} value={l.unit_price} style={{ width: 110, textAlign: "right" }}
                      onChange={(e) => setLine(i, "unit_price", e.target.value)} /></td>
                    <td className="num"><input type="number" min="0" max="99" step="any" aria-label={`Line ${i + 1} discount`} value={l.discount_pct} style={{ width: 70 }}
                      onChange={(e) => setLine(i, "discount_pct", e.target.value)} /></td>
                    <td><select aria-label={`Line ${i + 1} tax code`} value={l.tax_code} onChange={(e) => setLine(i, "tax_code", e.target.value)}>
                      <option value="vat">VAT</option><option value="zero_rated">Zero rated</option><option value="exempt">Exempt</option>
                    </select></td>
                    <td className="num">{num(amt)}</td>
                    <td>{f.lines.length > 1 && <button type="button" className="mgr-link" aria-label={`Remove line ${i + 1}`}
                      onClick={() => setF((x) => ({ ...x, lines: x.lines.filter((_, j) => j !== i) }))}>×</button>}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot><tr><td colSpan={6}>Subtotal (tax is added on Create)</td><td className="num">{num(subtotal)}</td><td /></tr></tfoot>
          </table>
          <MgrButton small className="mt-2" onClick={() => setF((x) => ({ ...x, lines: [...x.lines, blankLine()] }))}>Add line</MgrButton>
        </div>
        <div><MgrButton primary onClick={create} disabled={busy} data-testid="si-create">Create</MgrButton></div>
      </div>
    </Box>
  );
}

function Field({ label, id, children }) {
  return <div><label className="mgr-label" htmlFor={id}>{label}</label>{children}</div>;
}

const TAX_LABEL = { vat: "VAT", zero_rated: "Zero rated", exempt: "Exempt" };

function InvoiceView() {
  const { id } = useParams();
  const { company } = useAcct();
  const { data: inv, error } = useApi(`/finance/invoices/${id}`);
  const nav = useNavigate();
  const mail = useMemo(() => inv && `mailto:${inv.customer_email || ""}?subject=${encodeURIComponent(`Sales invoice ${inv.number}`)}&body=${encodeURIComponent(
    `Hello,\n\nPlease find sales invoice ${inv.number} for ${inv.currency} ${num(inv.total_minor)}, due ${inv.due_date}.\n\nThank you.`)}`, [inv]);
  if (!inv) return <Box title="Sales Invoice"><Loading error={error} /></Box>;
  return (
    <Box title="Sales Invoice" tools={<>
      <MgrButton disabled title="Issued invoices are corrected with a credit note">Edit</MgrButton>
      <MgrButton onClick={() => nav(`/accounting/sales-invoices/new?clone=${inv.id}`)}>Clone</MgrButton>
      <MgrButton onClick={() => window.print()}>Print</MgrButton>
      <MgrButton onClick={() => window.print()} title="Choose Save as PDF in the print dialog">PDF</MgrButton>
      <a className="mgr-btn" href={mail}>Email</a>
      <span style={{ marginLeft: "auto" }} />
      <MgrButton to="/accounting/sales-invoices">Back</MgrButton>
    </>}>
      <div className="mgr-sheet" data-testid="invoice-sheet">
        <div className="flex justify-between gap-6">
          <div>
            <div className="doc-title" style={{ marginTop: 0 }}>SALES INVOICE</div>
            <div style={{ marginTop: 12 }}><strong>{inv.customer_name}</strong><br /><span style={{ color: "#666" }}>{inv.customer_code}</span></div>
          </div>
          <div style={{ textAlign: "right" }}>
            <strong>{company?.label}</strong>
            <table style={{ marginTop: 10, marginLeft: "auto" }}>
              <tbody>
                <tr><td style={{ paddingRight: 12, color: "#666" }}>Issue date</td><td>{inv.issue_date}</td></tr>
                <tr><td style={{ paddingRight: 12, color: "#666" }}>Due date</td><td>{inv.due_date}</td></tr>
                <tr><td style={{ paddingRight: 12, color: "#666" }}>Invoice number</td><td>{inv.number}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        {inv.description && <p style={{ marginTop: 16 }}>{inv.description}</p>}
        <table className="mgr-report" style={{ marginTop: 18 }}>
          <thead><tr><th>Description</th><th>Qty</th><th>Unit price</th>{inv.lines.some((l) => l.discount_pct) && <th>Discount</th>}<th>Amount</th></tr></thead>
          <tbody>
            {inv.lines.map((l, i) => (
              <tr key={i} style={{ borderBottom: "1px solid #eee" }}>
                <td>{l.description}{l.tax_code && l.tax_code !== "vat" ? <span style={{ color: "#888" }}> ({TAX_LABEL[l.tax_code]})</span> : null}</td>
                <td className="num">{l.qty}</td><td className="num">{num(l.unit_price_minor)}</td>
                {inv.lines.some((x) => x.discount_pct) && <td className="num">{l.discount_pct ? `${l.discount_pct}%` : ""}</td>}
                <td className="num">{num(l.amount_minor)}</td>
              </tr>
            ))}
            <tr className="total"><td colSpan={inv.lines.some((l) => l.discount_pct) ? 4 : 3}>Subtotal</td><td className="num">{num(inv.subtotal_minor)}</td></tr>
            <tr><td colSpan={inv.lines.some((l) => l.discount_pct) ? 4 : 3}>VAT {inv.tax_rate_pct ? `${inv.tax_rate_pct}%` : ""}</td><td className="num">{num(inv.tax_minor)}</td></tr>
            <tr className="grand"><td colSpan={inv.lines.some((l) => l.discount_pct) ? 4 : 3}>Total {inv.currency}</td><td className="num">{num(inv.total_minor)}</td></tr>
            {inv.paid_minor > 0 && <tr><td colSpan={inv.lines.some((l) => l.discount_pct) ? 4 : 3}>Paid</td><td className="num">({num(inv.paid_minor)})</td></tr>}
            {inv.paid_minor > 0 && <tr className="total"><td colSpan={inv.lines.some((l) => l.discount_pct) ? 4 : 3}>Balance due</td><td className="num">{num(inv.balance_minor)}</td></tr>}
          </tbody>
        </table>
      </div>
      {inv.receipts?.length > 0 && (
        <div className="mgr-noprint" style={{ maxWidth: 820, margin: "18px auto 0" }}>
          <strong>Receipts</strong>
          <table className="mgr-table" style={{ marginTop: 6 }}>
            <thead><tr><th>Date</th><th>Reference</th><th className="num">Amount</th></tr></thead>
            <tbody>{inv.receipts.map((r) => <tr key={r.id}><td>{r.date}</td><td>{r.reference}</td><td className="num">{num(r.amount_minor)}</td></tr>)}</tbody>
          </table>
        </div>
      )}
    </Box>
  );
}
