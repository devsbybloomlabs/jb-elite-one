/** Bank and Cash Accounts, Receipts, Payments, Inter Account Transfers and Bank Reconciliations (Manager tabs). */
import { useState } from "react";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { localToday } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { Box, CashSelect, Field, Loading, MgrButton, MgrList, num, toMinor, useAcct } from "./components";

function useCash() {
  const { companyId } = useAcct();
  return useApi("/accounting/bank-accounts", { company_id: companyId });
}

async function submit(fn, ok) {
  try {
    const r = await fn();
    if (ok) toast.success(typeof ok === "function" ? ok(r.data) : ok);
    return r.data;
  } catch (e) {
    toast.error(errorText(e));
    return null;
  }
}

// ---------- Bank and Cash Accounts ----------

export function BankAccounts() {
  const { data, error, loading } = useCash();
  return (
    <MgrList id="bank-accounts" title="Bank and Cash Accounts" rows={data?.items} loading={loading} error={error}
      tools={<MgrButton to="/finance/bank">Statements and matching</MgrButton>}
      columns={[
        { key: "name", label: "Name" },
        { key: "kind", label: "Type", render: (r) => (r.kind === "bank" ? `Bank${r.bank ? `, ${r.bank}` : ""}` : "Cash") },
        { key: "currency", label: "Currency" },
        { key: "balance", label: "Balance", num: true,
          render: (r) => (r.kind === "cash"
            ? <Link to={`/accounting/accounts/${r.gl_account}`}>{num(r.balance_minor)}</Link>
            : r.statement_balance_minor != null ? <span title={`Statement balance on ${r.statement_date}`}>{num(r.statement_balance_minor)}</span> : "-") },
        { key: "unmatched", label: "Unmatched statement lines", num: true,
          render: (r) => (r.kind === "bank" ? (r.unmatched ? <Link to="/finance/bank">{r.unmatched}</Link> : "0") : "") },
      ]}
      footer={data && (
        <p className="mt-2" style={{ color: "#888", fontSize: 12 }}>
          Bank balances are from the last statement. In the books all bank accounts share account 1010
          (balance <Link to="/accounting/accounts/1010">{num(data.bank_gl_balance_minor)}</Link>) until JB Elite's chart of accounts arrives.
        </p>
      )} />
  );
}

// ---------- Receipts ----------

export function Receipts() {
  return (
    <Routes>
      <Route index element={<ReceiptList />} />
      <Route path="new" element={<ReceiptForm />} />
      <Route path=":id" element={<ReceiptView />} />
    </Routes>
  );
}

function ReceiptList() {
  const { companyId } = useAcct();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, error, loading } = useApi("/accounting/receipts", { company_id: companyId, ...(dq && { q: dq }) });
  return (
    <MgrList id="receipts" title="Receipts" newTo="/accounting/receipts/new" newLabel="New Receipt" search={q} onSearch={setQ}
      rows={data?.items} loading={loading} error={error} viewTo={(r) => `/accounting/receipts/${r.id}`}
      columns={[
        { key: "date", label: "Date", nowrap: true },
        { key: "cleared", label: "Cleared", render: (r) => (r.cleared ? <span className="mgr-pill green">Cleared</span> : <span className="mgr-pill gray">Pending</span>) },
        { key: "reference", label: "Reference", nowrap: true },
        { key: "received_in_name", label: "Received in" },
        { key: "payer", label: "Paid by" },
        { key: "description", label: "Description", render: (r) => r.description || r.lines.filter((l) => l.invoice_number).map((l) => l.invoice_number).join(", ") },
        { key: "accounts", label: "Account", render: (r) => {
          const names = [...new Set(r.lines.map((l) => l.account))];
          return names.length > 1 ? "Split" : names[0];
        } },
        { key: "currency", label: "Currency", hide: true },
        { key: "amount_minor", label: "Amount", num: true, total: (r) => r.amount_minor },
      ]} />
  );
}

function ReceiptForm() {
  const { companyId } = useAcct();
  const nav = useNavigate();
  const cash = useCash();
  const accounts = useApi("/finance/accounts", { company_id: companyId });
  const [f, setF] = useState({ date: localToday(), reference: "", received_in: "", payer_type: "customer", customer: null,
    payer: "", description: "", unallocated: "" });
  const [alloc, setAlloc] = useState({});
  const [acctLines, setAcctLines] = useState([]);
  const [custQ, setCustQ] = useState("");
  const dcq = useDebounced(custQ);
  const custs = useApi(dcq ? "/accounting/customers" : null, { company_id: companyId, q: dcq });
  const open = useApi(f.customer ? `/accounting/customers/${f.customer.code}/open-invoices` : null, { company_id: companyId });
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const usable = (accounts.data?.items || []).filter((a) => a.active !== false && !a.control && !["1010", "1020", "1030"].includes(a.code));
  const total = Object.values(alloc).reduce((s, v) => s + toMinor(v), 0) + acctLines.reduce((s, l) => s + toMinor(l.amount), 0) + toMinor(f.unallocated);

  const save = async () => {
    setBusy(true);
    const lines = [
      ...Object.entries(alloc).filter(([, v]) => toMinor(v) > 0).map(([id, v]) => ({ invoice_id: id, amount_minor: toMinor(v) })),
      ...acctLines.filter((l) => toMinor(l.amount) > 0).map((l) => ({ account: l.account, description: l.description, amount_minor: toMinor(l.amount) })),
    ];
    const r = await submit(() => api.post("/accounting/receipts", {
      company_id: companyId, date: f.date, reference: f.reference || null, received_in: f.received_in,
      customer_code: f.payer_type === "customer" ? f.customer?.code : null, payer: f.payer_type === "other" ? f.payer : null,
      description: f.description || null, lines, unallocated_minor: toMinor(f.unallocated),
    }), (d) => `Receipt ${d.number} recorded`);
    setBusy(false);
    if (r) nav(`/accounting/receipts/${r.id}`);
  };

  return (
    <Box title="New Receipt">
      <div className="grid gap-4" style={{ maxWidth: 900 }}>
        <div className="flex flex-wrap gap-6">
          <Field label="Date" id="rc-date"><input id="rc-date" type="date" max={localToday()} value={f.date} onChange={(e) => set("date", e.target.value)} /></Field>
          <Field label="Reference" id="rc-ref"><input id="rc-ref" type="text" placeholder="Automatic" value={f.reference} onChange={(e) => set("reference", e.target.value)} /></Field>
          <Field label="Received in" id="rc-in"><CashSelect id="rc-in" value={f.received_in} onChange={(v) => set("received_in", v)} accounts={cash.data?.items} /></Field>
        </div>
        <Field label="Paid by" id="rc-payer">
          <div className="flex flex-wrap items-center gap-3">
            <select id="rc-payer" value={f.payer_type} onChange={(e) => { set("payer_type", e.target.value); set("customer", null); setAlloc({}); }}>
              <option value="customer">Customer</option><option value="other">Other</option>
            </select>
            {f.payer_type === "other" && <input type="text" aria-label="Payer name" placeholder="Name" value={f.payer} onChange={(e) => set("payer", e.target.value)} />}
            {f.payer_type === "customer" && (f.customer ? (
              <span><strong>{f.customer.name}</strong> <span style={{ color: "#888" }}>{f.customer.code}</span>{" "}
                <MgrButton small onClick={() => { set("customer", null); setAlloc({}); }}>Change</MgrButton></span>
            ) : (
              <span style={{ position: "relative" }}>
                <input type="search" aria-label="Customer" placeholder="Search customers" value={custQ} onChange={(e) => setCustQ(e.target.value)} style={{ width: 300 }} />
                {(custs.data?.items || []).slice(0, 8).map((c) => (
                  <button key={c.code} type="button" className="mgr-link block py-1 text-left" onClick={() => { set("customer", c); setCustQ(""); }}>
                    {c.name} <span style={{ color: "#888" }}>{c.code} · owes {num(c.balance_due_minor)}</span>
                  </button>
                ))}
              </span>
            ))}
          </div>
        </Field>
        <Field label="Description" id="rc-desc"><input id="rc-desc" type="text" value={f.description} onChange={(e) => set("description", e.target.value)} style={{ width: "100%", maxWidth: 600 }} /></Field>

        {f.customer && (
          <div>
            <strong>Unpaid invoices</strong>
            {!open.data ? <Loading error={open.error} /> : (
              <table className="mgr-table" style={{ marginTop: 6 }}>
                <thead><tr><th>Invoice</th><th>Issue date</th><th>Due date</th><th className="num">Balance due</th><th className="num">Amount received</th></tr></thead>
                <tbody>
                  {open.data.items.map((i) => (
                    <tr key={i.id}>
                      <td>{i.number}</td><td>{i.issue_date}</td><td>{i.due_date}</td><td className="num">{num(i.balance_minor)} {i.currency}</td>
                      <td className="num">
                        <input type="text" inputMode="decimal" aria-label={`Amount for ${i.number}`} style={{ width: 110, textAlign: "right" }}
                          value={alloc[i.id] || ""} onChange={(e) => setAlloc((a) => ({ ...a, [i.id]: e.target.value }))} />{" "}
                        <button type="button" className="mgr-link" onClick={() => setAlloc((a) => ({ ...a, [i.id]: (i.balance_minor / 100).toFixed(2) }))}>Full</button>
                      </td>
                    </tr>
                  ))}
                  {!open.data.items.length && <tr><td colSpan={5} style={{ color: "#888" }}>Nothing unpaid.</td></tr>}
                </tbody>
              </table>
            )}
            {open.data?.items.length > 0 && (
              <div className="mt-2 flex items-center gap-2">
                <label htmlFor="rc-unalloc">Or an amount to pay the oldest invoices first:</label>
                <input id="rc-unalloc" type="text" inputMode="decimal" style={{ width: 120, textAlign: "right" }} value={f.unallocated} onChange={(e) => set("unallocated", e.target.value)} />
              </div>
            )}
          </div>
        )}

        <div>
          <strong>Other lines</strong>
          {acctLines.length > 0 && (
            <table className="mgr-table" style={{ marginTop: 6 }}>
              <thead><tr><th>Account</th><th>Description</th><th className="num">Amount</th><th /></tr></thead>
              <tbody>{acctLines.map((l, i) => (
                <tr key={i}>
                  <td><select aria-label={`Other line ${i + 1} account`} value={l.account} onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, account: e.target.value } : y)))}>
                    {usable.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}</select></td>
                  <td><input type="text" aria-label={`Other line ${i + 1} description`} value={l.description} onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, description: e.target.value } : y)))} /></td>
                  <td className="num"><input type="text" inputMode="decimal" aria-label={`Other line ${i + 1} amount`} style={{ width: 110, textAlign: "right" }} value={l.amount}
                    onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, amount: e.target.value } : y)))} /></td>
                  <td><button type="button" className="mgr-link" aria-label={`Remove other line ${i + 1}`} onClick={() => setAcctLines((x) => x.filter((_, j) => j !== i))}>×</button></td>
                </tr>
              ))}</tbody>
            </table>
          )}
          <MgrButton small className="mt-2" onClick={() => setAcctLines((x) => [...x, { account: usable[0]?.code || "4100", description: "", amount: "" }])}>Add account line</MgrButton>
        </div>

        <div className="flex items-center gap-4">
          <MgrButton primary onClick={save} disabled={busy || !f.received_in || total <= 0} data-testid="rc-create">Create</MgrButton>
          <span>Total <strong className="tabular">{num(total)}</strong></span>
        </div>
      </div>
    </Box>
  );
}

function ReceiptView() {
  const { id } = useParams();
  const { company } = useAcct();
  const { data: r, error } = useApi(`/accounting/receipts/${id}`);
  if (!r) return <Box title="Receipt"><Loading error={error} /></Box>;
  return (
    <Box title="Receipt" tools={<>
      <MgrButton onClick={() => window.print()}>Print</MgrButton>
      <MgrButton onClick={() => window.print()} title="Choose Save as PDF in the print dialog">PDF</MgrButton>
      <span style={{ marginLeft: "auto" }} /><MgrButton to="/accounting/receipts">Back</MgrButton>
    </>}>
      <div className="mgr-sheet" data-testid="receipt-sheet">
        <div className="flex justify-between">
          <div><div className="doc-title" style={{ marginTop: 0 }}>RECEIPT</div><div style={{ marginTop: 10 }}>Received from <strong>{r.payer || "-"}</strong></div></div>
          <div style={{ textAlign: "right" }}><strong>{company?.label}</strong><div>{r.date}</div><div>{r.number}</div></div>
        </div>
        {r.description && <p style={{ marginTop: 14 }}>{r.description}</p>}
        <table className="mgr-report" style={{ marginTop: 16 }}>
          <thead><tr><th>Description</th><th>Amount</th></tr></thead>
          <tbody>
            {r.lines.map((l, i) => (
              <tr key={i}><td>{l.kind === "invoice" ? <>Sales invoice <Link to={`/accounting/sales-invoices/${l.invoice_id}`}>{l.invoice_number}</Link></> : `${l.account} ${l.description || ""}`}</td>
                <td className="num">{num(l.amount_minor)}</td></tr>
            ))}
            <tr className="grand"><td>Total {r.currency}</td><td className="num">{num(r.amount_minor)}</td></tr>
          </tbody>
        </table>
      </div>
    </Box>
  );
}

// ---------- Payments ----------

const PAY_STATUS = {
  pending_approval: ["yellow", "Waiting for approval"], approved: ["blue", "Approved, not paid"], paying: ["blue", "Paying"],
  paid: ["green", "Paid"], rejected: ["red", "Rejected"],
};

export function Payments() {
  return (
    <Routes>
      <Route index element={<PaymentList />} />
      <Route path="new" element={<PaymentForm />} />
    </Routes>
  );
}

function PaymentList() {
  const { companyId } = useAcct();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, error, loading, reload } = useApi("/accounting/payments", { company_id: companyId, ...(dq && { q: dq }) });
  const markPaid = async (p) => {
    if (await submit(() => api.post(`/finance/ap-payments/${p.id}/paid`, {}), `Payment ${p.number} marked paid`)) reload();
  };
  return (
    <MgrList id="payments" title="Payments" newTo="/accounting/payments/new" newLabel="New Payment" search={q} onSearch={setQ}
      rows={data?.items} loading={loading} error={error}
      columns={[
        { key: "date", label: "Date", nowrap: true },
        { key: "number", label: "Reference", nowrap: true },
        { key: "payee", label: "Payee" },
        { key: "description", label: "Description", render: (r) => r.description || (r.invoice_no ? `Invoice ${r.invoice_no}` : "") },
        { key: "account", label: "Account", render: (r) => (r.kind === "direct" ? ([...new Set((r.lines || []).map((l) => l.account))].length > 1 ? "Split" : r.lines?.[0]?.account) : "Accounts payable") },
        { key: "currency", label: "Currency", hide: true },
        { key: "amount_minor", label: "Amount", num: true, total: (r) => (r.status === "rejected" ? 0 : r.amount_minor) },
        { key: "status", label: "Status", render: (r) => {
          const [tone, label] = PAY_STATUS[r.status] || ["gray", r.status];
          return <span className={`mgr-pill ${tone}`}>{label}</span>;
        } },
        { key: "act", label: "", render: (r) => (r.status === "approved"
          ? <MgrButton small onClick={() => markPaid(r)}>Mark paid</MgrButton>
          : r.status === "pending_approval" && r.approval_id ? <Link to={`/approvals/${r.approval_id}`}>Approval</Link> : null) },
      ]} />
  );
}

function PaymentForm() {
  const { companyId } = useAcct();
  const nav = useNavigate();
  const cash = useCash();
  const accounts = useApi("/finance/accounts", { company_id: companyId });
  const sups = useApi("/accounting/suppliers", { company_id: companyId });
  const [f, setF] = useState({ date: localToday(), paid_from: "", payee_type: "supplier", supplier: "", payee: "", description: "" });
  const open = useApi(f.supplier ? `/accounting/suppliers/${f.supplier}/open-invoices` : null, { company_id: companyId });
  const [alloc, setAlloc] = useState({});
  const [acctLines, setAcctLines] = useState([]);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const usable = (accounts.data?.items || []).filter((a) => a.active !== false && !a.control && !["1010", "1020", "1030"].includes(a.code));
  const total = Object.values(alloc).reduce((s, v) => s + toMinor(v), 0) + acctLines.reduce((s, l) => s + toMinor(l.amount), 0);
  const supplierName = (sups.data?.items || []).find((s) => s.code === f.supplier)?.name;

  const save = async () => {
    setBusy(true);
    const r = await submit(() => api.post("/accounting/payments", {
      company_id: companyId, date: f.date, paid_from: f.paid_from, payee: f.payee_type === "supplier" ? supplierName : f.payee,
      description: f.description || null,
      lines: [
        ...Object.entries(alloc).filter(([, v]) => toMinor(v) > 0).map(([id, v]) => ({ supplier_invoice_id: id, amount_minor: toMinor(v) })),
        ...acctLines.filter((l) => toMinor(l.amount) > 0).map((l) => ({ account: l.account, description: l.description, amount_minor: toMinor(l.amount) })),
      ],
    }), (d) => `Payment ${d.number} sent for approval`);
    setBusy(false);
    if (r) nav("/accounting/payments");
  };

  return (
    <Box title="New Payment">
      <div className="grid gap-4" style={{ maxWidth: 900 }}>
        <p style={{ color: "#666" }}>Every payment goes to the approval chain first. Mark it paid once the money has left the bank.</p>
        <div className="flex flex-wrap gap-6">
          <Field label="Date" id="py-date"><input id="py-date" type="date" value={f.date} onChange={(e) => set("date", e.target.value)} /></Field>
          <Field label="Paid from" id="py-from"><CashSelect id="py-from" value={f.paid_from} onChange={(v) => set("paid_from", v)} accounts={cash.data?.items} /></Field>
        </div>
        <Field label="Payee" id="py-payee">
          <div className="flex flex-wrap items-center gap-3">
            <select id="py-payee" value={f.payee_type} onChange={(e) => { set("payee_type", e.target.value); set("supplier", ""); setAlloc({}); }}>
              <option value="supplier">Supplier</option><option value="other">Other</option>
            </select>
            {f.payee_type === "supplier" ? (
              <select aria-label="Supplier" value={f.supplier} onChange={(e) => { set("supplier", e.target.value); setAlloc({}); }}>
                <option value="">Choose a supplier</option>
                {(sups.data?.items || []).map((s) => <option key={s.code} value={s.code}>{s.name} (owes {num(s.balance_due_minor)})</option>)}
              </select>
            ) : <input type="text" aria-label="Payee name" placeholder="Name" value={f.payee} onChange={(e) => set("payee", e.target.value)} />}
          </div>
        </Field>
        <Field label="Description" id="py-desc"><input id="py-desc" type="text" value={f.description} onChange={(e) => set("description", e.target.value)} style={{ width: "100%", maxWidth: 600 }} /></Field>
        {f.supplier && (
          <div>
            <strong>Unpaid purchase invoices</strong>
            {!open.data ? <Loading error={open.error} /> : (
              <table className="mgr-table" style={{ marginTop: 6 }}>
                <thead><tr><th>Invoice</th><th>Due date</th><th className="num">Not yet scheduled</th><th className="num">Amount paid</th></tr></thead>
                <tbody>
                  {open.data.items.map((i) => (
                    <tr key={i.id}><td>{i.invoice_no}</td><td>{i.due_date}</td><td className="num">{num(i.unscheduled_minor)} {i.currency}</td>
                      <td className="num"><input type="text" inputMode="decimal" aria-label={`Amount for ${i.invoice_no}`} style={{ width: 110, textAlign: "right" }}
                        value={alloc[i.id] || ""} onChange={(e) => setAlloc((a) => ({ ...a, [i.id]: e.target.value }))} />{" "}
                        <button type="button" className="mgr-link" onClick={() => setAlloc((a) => ({ ...a, [i.id]: (i.unscheduled_minor / 100).toFixed(2) }))}>Full</button></td></tr>
                  ))}
                  {!open.data.items.length && <tr><td colSpan={4} style={{ color: "#888" }}>Nothing unpaid.</td></tr>}
                </tbody>
              </table>
            )}
          </div>
        )}
        <div>
          <strong>Account lines</strong>
          {acctLines.length > 0 && (
            <table className="mgr-table" style={{ marginTop: 6 }}>
              <thead><tr><th>Account</th><th>Description</th><th className="num">Amount</th><th /></tr></thead>
              <tbody>{acctLines.map((l, i) => (
                <tr key={i}>
                  <td><select aria-label={`Account line ${i + 1} account`} value={l.account} onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, account: e.target.value } : y)))}>
                    {usable.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name}</option>)}</select></td>
                  <td><input type="text" aria-label={`Account line ${i + 1} description`} value={l.description} onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, description: e.target.value } : y)))} /></td>
                  <td className="num"><input type="text" inputMode="decimal" aria-label={`Account line ${i + 1} amount`} style={{ width: 110, textAlign: "right" }} value={l.amount}
                    onChange={(e) => setAcctLines((x) => x.map((y, j) => (j === i ? { ...y, amount: e.target.value } : y)))} /></td>
                  <td><button type="button" className="mgr-link" aria-label={`Remove account line ${i + 1}`} onClick={() => setAcctLines((x) => x.filter((_, j) => j !== i))}>×</button></td>
                </tr>
              ))}</tbody>
            </table>
          )}
          <MgrButton small className="mt-2" onClick={() => setAcctLines((x) => [...x, { account: usable.find((a) => a.type === "expense")?.code || "6700", description: "", amount: "" }])}>Add account line</MgrButton>
        </div>
        <div className="flex items-center gap-4">
          <MgrButton primary onClick={save} disabled={busy || !f.paid_from || total <= 0} data-testid="py-create">Create</MgrButton>
          <span>Total <strong className="tabular">{num(total)}</strong></span>
        </div>
      </div>
    </Box>
  );
}

// ---------- Inter Account Transfers ----------

export function Transfers() {
  const { companyId } = useAcct();
  const cash = useCash();
  const { data, error, loading, reload } = useApi("/accounting/transfers", { company_id: companyId });
  const [f, setF] = useState(null);
  const save = async () => {
    const r = await submit(() => api.post("/accounting/transfers", { company_id: companyId, date: f.date, from_account: f.from,
      to_account: f.to, amount_minor: toMinor(f.amount), description: f.description || null }), (d) => `Transfer ${d.number} recorded`);
    if (r) { setF(null); reload(); }
  };
  return (
    <>
      {f && (
        <Box title="New Inter Account Transfer" className="mb-4">
          <div className="flex flex-wrap items-end gap-4">
            <Field label="Date" id="tr-date"><input id="tr-date" type="date" max={localToday()} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
            <Field label="Paid from" id="tr-from"><CashSelect id="tr-from" value={f.from} onChange={(v) => setF({ ...f, from: v })} accounts={cash.data?.items} exclude={f.to} /></Field>
            <Field label="Received in" id="tr-to"><CashSelect id="tr-to" value={f.to} onChange={(v) => setF({ ...f, to: v })} accounts={cash.data?.items} exclude={f.from} /></Field>
            <Field label="Amount" id="tr-amt"><input id="tr-amt" type="text" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} style={{ width: 130, textAlign: "right" }} /></Field>
            <Field label="Description" id="tr-desc"><input id="tr-desc" type="text" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
            <MgrButton primary onClick={save} disabled={!f.from || !f.to || toMinor(f.amount) <= 0}>Create</MgrButton>
            <MgrButton onClick={() => setF(null)}>Cancel</MgrButton>
          </div>
        </Box>
      )}
      <MgrList id="transfers" title="Inter Account Transfers" rows={data?.items} loading={loading} error={error}
        tools={!f && <MgrButton primary onClick={() => setF({ date: localToday(), from: "", to: "", amount: "", description: "" })}>New Inter Account Transfer</MgrButton>}
        columns={[
          { key: "date", label: "Date", nowrap: true },
          { key: "number", label: "Reference", nowrap: true },
          { key: "from", label: "Paid from", render: (r) => r.from?.name },
          { key: "to", label: "Received in", render: (r) => r.to?.name },
          { key: "description", label: "Description" },
          { key: "amount_minor", label: "Amount", num: true },
        ]} />
    </>
  );
}

// ---------- Bank Reconciliations ----------

export function BankReconciliations() {
  const { companyId } = useAcct();
  const cash = useCash();
  const { data, error, loading, reload } = useApi("/accounting/bank-reconciliations", { company_id: companyId });
  const [f, setF] = useState(null);
  const banks = (cash.data?.items || []).filter((a) => a.kind === "bank");
  const save = async () => {
    const r = await submit(() => api.post("/accounting/bank-reconciliations", { company_id: companyId, bank_account_id: f.bank,
      date: f.date, statement_balance_minor: toMinor(f.balance) }), "Bank reconciliation recorded");
    if (r) { setF(null); reload(); }
  };
  return (
    <>
      {f && (
        <Box title="New Bank Reconciliation" className="mb-4">
          <div className="flex flex-wrap items-end gap-4">
            <Field label="Date" id="br-date"><input id="br-date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
            <Field label="Bank account" id="br-bank"><CashSelect id="br-bank" value={f.bank} onChange={(v) => setF({ ...f, bank: v })} accounts={banks} /></Field>
            <Field label="Statement balance" id="br-bal"><input id="br-bal" type="text" inputMode="decimal" value={f.balance} onChange={(e) => setF({ ...f, balance: e.target.value })} style={{ width: 150, textAlign: "right" }} /></Field>
            <MgrButton primary onClick={save} disabled={!f.bank || f.balance === ""}>Create</MgrButton>
            <MgrButton onClick={() => setF(null)}>Cancel</MgrButton>
          </div>
        </Box>
      )}
      <MgrList id="bank-reconciliations" title="Bank Reconciliations" rows={data?.items} loading={loading} error={error}
        tools={!f && <MgrButton primary onClick={() => setF({ date: localToday(), bank: "", balance: "" })}>New Bank Reconciliation</MgrButton>}
        columns={[
          { key: "date", label: "Date", nowrap: true },
          { key: "bank_name", label: "Bank account" },
          { key: "statement_balance_minor", label: "Statement balance", num: true },
          { key: "book_balance_minor", label: "Book balance", num: true, render: (r) => (r.book_balance_minor == null ? <span title={r.note}>n/a</span> : num(r.book_balance_minor)) },
          { key: "discrepancy_minor", label: "Discrepancy", num: true, render: (r) => (r.discrepancy_minor == null ? "-" : r.discrepancy_minor ? <Link to="/finance/bank" style={{ color: "#a12a22" }}>{num(r.discrepancy_minor)}</Link> : num(0)) },
          { key: "unmatched_lines", label: "Unmatched lines", num: true, render: (r) => (r.unmatched_lines ? <Link to="/finance/bank">{r.unmatched_lines}</Link> : "0") },
          { key: "status", label: "Status", render: (r) => (r.status === "reconciled" ? <span className="mgr-pill green">Reconciled</span> : <span className="mgr-pill red">Not reconciled</span>) },
        ]} />
    </>
  );
}
