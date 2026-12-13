/** Cash (P12, Manager's tabs): bank and cash accounts, receipts, payments, transfers and reconciliation records,
 * in the JB Elite look. Receipts allocate to invoices or accounts; every payment waits for the approval chain. */
import { useEffect, useState } from "react";
import { Link, Route, Routes, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Plus, Printer, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney, localToday } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import LinkedFilter from "@/components/ui/LinkedFilter";
import { CustomerPicker, FormDialog, toMinor, useAction } from "@/components/biz";
import { amt, Panel, PaperSheet, useFinance } from "./kit";
import { fmtDay } from "../dayText";
import ReleasePayment from "./ReleasePayment";
import CancelPayment from "./CancelPayment";
import { NotFound } from "@/components/layout/RouteNotice";
import "./document.css";

const CASH_CODES = ["1010", "1020", "1030"];
const num = (v) => toMinor(v || 0) || 0;

function useCash() {
  const { companyId } = useFinance();
  return useApi(companyId ? "/accounting/bank-accounts" : null, { company_id: companyId });
}

/** Starts an empty "received in / paid from" on the company's first bank account in its own currency. */
function useDefaultCash(cash, value, set, memory) {
  const { company } = useFinance();
  useEffect(() => {
    if (value || !cash.data) return;
    const last = memory && cash.data.items.find((a) => a.id === localStorage.getItem(`jb_last_${memory}`));
    const first = last || cash.data.items.find((a) => a.kind === "bank" && a.currency === company?.currency) || cash.data.items[0];
    if (first) set(first.id);
  }, [cash.data, value]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (memory && value) localStorage.setItem(`jb_last_${memory}`, value); }, [memory, value]);
}
const cashOptions = (items, exclude) => (items || []).filter((a) => a.id !== exclude)
  .map((a) => ({ value: a.id, label: a.kind === "bank" ? `${a.name} (${a.currency})` : a.name }));

function useAccounts() {
  const { companyId } = useFinance();
  const { data } = useApi(companyId ? "/finance/accounts" : null, { company_id: companyId });
  return (data?.items || []).filter((a) => a.active !== false && !a.control && !CASH_CODES.includes(a.code));
}

function BackLink({ to, label }) {
  return <Link to={to} className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> {label}</Link>;
}

/** Account lines (receipts to income, payments to expenses): account, description, amount. */
function AccountLines({ lines, setLines, accounts, defaultType }) {
  const opts = accounts.map((a) => ({ value: a.code, label: `${a.code} ${a.name}` }));
  const set = (i, k, v) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  return (
    <div className="space-y-2">
      {lines.map((l, i) => (
        <div key={i} className="grid items-end gap-2 md:grid-cols-[minmax(0,1.3fr)_minmax(0,2fr)_150px_auto]">
          <Select label={i === 0 ? "Account" : undefined} aria-label={`Account line ${i + 1}`} value={l.account} options={opts}
            onChange={(e) => set(i, "account", e.target.value)} />
          <Input label={i === 0 ? "Description" : undefined} aria-label={`Account line ${i + 1} description`} value={l.description}
            onChange={(e) => set(i, "description", e.target.value)} />
          <Input label={i === 0 ? "Amount" : undefined} aria-label={`Account line ${i + 1} amount`} inputMode="decimal" value={l.amount}
            onChange={(e) => set(i, "amount", e.target.value)} />
          <Button type="button" variant="ghost" aria-label={`Remove account line ${i + 1}`} onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
        </div>
      ))}
      <Button type="button" variant="ghost" onClick={() => setLines((ls) => [...ls,
        { account: accounts.find((a) => a.type === defaultType)?.code || accounts[0]?.code || "", description: "", amount: "" }])}>
        <Plus size={14} /> Add account line
      </Button>
    </div>
  );
}

/** Open documents with an amount box each and a Full shortcut. `pin` (the invoice "Record receipt" came from) goes first,
 *  so it is on screen even when the customer has more unpaid invoices than one page holds. */
function Allocation({ rows, values, setValues, label, pin }) {
  const ordered = pin ? [...rows.filter((r) => r.id === pin), ...rows.filter((r) => r.id !== pin)] : rows;
  return (
    <DataTable rows={ordered} empty="Nothing unpaid." columns={[
      { key: "ref", label, className: "whitespace-nowrap", render: (r) => r.ref },
      { key: "due", label: "Due", className: "whitespace-nowrap", render: (r) => fmtDay(r.due) },
      { key: "open", label: "Open balance", className: "whitespace-nowrap text-right tabular-nums", render: (r) => fmtMoney(r.open, r.currency) },
      { key: "pay", label: "Amount", className: "w-56 text-right", render: (r) => (
        <span className="flex items-center justify-end gap-2">
          <input aria-label={`Amount for ${r.ref}`} inputMode="decimal" value={values[r.id] || ""}
            onChange={(e) => setValues((v) => ({ ...v, [r.id]: e.target.value }))}
            className="w-32 rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-right text-sm text-white focus:border-jb focus:outline-none" />
          <button type="button" className="text-sm text-jb-soft hover:underline" onClick={() => setValues((v) => ({ ...v, [r.id]: (r.open / 100).toFixed(2) }))}>Full</button>
        </span>
      ) },
    ]} />
  );
}

// ---------- Bank and cash accounts ----------

export function BankAccounts() {
  const { company } = useFinance();
  const { data, error, loading } = useCash();
  const nav = useNavigate();
  return (
    <>
      <PageHeader title="Bank and cash accounts" sub={`Where ${company?.label || "the company"}'s money sits. Open a bank to load and match its statement.`}
        actions={<Button variant="ghost" onClick={() => nav("/finance/transfers")}>Transfer between accounts</Button>} />
      <DataTable rows={data?.items} loading={loading} error={error}
        onRowClick={(r) => nav(r.kind === "bank" ? `/finance/bank-reconciliations?account=${r.id}` : `/finance/accounts/${r.gl_account}`)}
        columns={[
          { key: "name", label: "Account" },
          { key: "kind", label: "Type", render: (r) => (r.kind === "bank" ? `Bank${r.bank ? `, ${r.bank}` : ""}` : "Cash") },
          { key: "currency", label: "Currency" },
          { key: "unmatched", label: "To match", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.kind === "bank" && r.unmatched ? <Badge tone="amber">{r.unmatched} lines</Badge> : "-") },
          { key: "balance", label: "Balance", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.kind === "cash" ? amt(r.balance_minor)
            : r.statement_balance_minor != null ? <span title={`Statement of ${fmtDay(r.statement_date)}`}>{amt(r.statement_balance_minor)}</span> : <span className="text-white/40">-</span>) },
        ]} />
      {data && <p className="mt-3 text-sm text-white/55">Bank balances are from each bank's last statement. In the books every bank shares
        account 1010 (<Link to="/finance/accounts/1010" className="text-jb-soft hover:underline">{amt(data.bank_gl_balance_minor)}</Link>) until JB Elite's chart of accounts is loaded.</p>}
    </>
  );
}

// ---------- Receipts ----------

export function Receipts() {
  return (
    <Routes>
      <Route index element={<ReceiptList />} />
      <Route path="new" element={<ReceiptForm />} />
      <Route path=":id" element={<ReceiptView />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function ReceiptList() {
  const { companyId } = useFinance();
  const { can } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  // Command Deck's collections figure links here with ?company=&date_from=&date_to= (P21 D)
  const [sp, setSp] = useSearchParams();
  const dateFrom = sp.get("date_from") || "", dateTo = sp.get("date_to") || "";
  const { data, error, loading } = useApi(companyId ? "/accounting/receipts" : null, { company_id: companyId, ...(dq && { q: dq }),
    ...(dateFrom && { date_from: dateFrom }), ...(dateTo && { date_to: dateTo }) });
  return (
    <>
      <PageHeader title="Receipts" sub="Money received: against sales invoices, or straight to an account."
        actions={can("finance", "edit") && <Button onClick={() => nav("/finance/receipts/new")}><Plus size={15} /> New receipt</Button>} />
      <Input label="Search" className="mb-4 w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Reference, payer or invoice" />
      <LinkedFilter parts={[(dateFrom || dateTo) && `Dated ${fmtDay(dateFrom)} to ${fmtDay(dateTo)}`]} count={data?.items?.length} noun="receipt"
        onClear={() => setSp({}, { replace: true })} />
      <DataTable rows={data?.items} loading={loading} error={error} empty="No receipts match." onRowClick={(r) => nav(`/finance/receipts/${r.id}`)}
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) },
          { key: "reference", label: "Reference", className: "whitespace-nowrap" },
          { key: "payer", label: "Paid by" },
          { key: "received_in_name", label: "Received in" },
          { key: "for", label: "For", className: "whitespace-nowrap", render: (r) => r.description || r.lines.map((l) => l.invoice_number || l.account).join(", ") },
          { key: "cleared", label: "Bank", render: (r) => (r.cleared ? <Badge tone="green">Cleared</Badge> : <Badge>Pending</Badge>) },
          { key: "amount", label: "Amount", className: "text-right tabular-nums whitespace-nowrap", render: (r) => fmtMoney(r.amount_minor, r.currency) },
        ]} />
    </>
  );
}

function ReceiptForm() {
  const { companyId, company } = useFinance();
  const nav = useNavigate();
  const cash = useCash();
  const accounts = useAccounts();
  const [sp] = useSearchParams();  // from an invoice's "Record receipt": customer and invoice come prefilled
  const preCustomer = sp.get("customer");
  const [f, setF] = useState({ date: localToday(), reference: "", received_in: "", payer_type: "customer", customer: preCustomer ? { code: preCustomer, name: sp.get("name") || preCustomer } : null, payer: "", description: "", rest: "" });
  const [alloc, setAlloc] = useState({});
  const [lines, setLines] = useState([]);
  // FIN-31: both calls need the business; before the picker has one they went out without it (422)
  const open = useApi(f.customer && companyId ? `/accounting/customers/${f.customer.code}/open-invoices` : null, { company_id: companyId });
  const [run, busy] = useAction();
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const preInvoice = sp.get("invoice");
  useEffect(() => {
    const row = preInvoice && open.data?.items?.find((i) => i.id === preInvoice);
    if (row) setAlloc((a) => (a[row.id] ? a : { ...a, [row.id]: (row.balance_minor / 100).toFixed(2) }));
  }, [open.data, preInvoice]);
  useDefaultCash(cash, f.received_in, (v) => set("received_in", v), "received_in");
  const total = Object.values(alloc).reduce((s, v) => s + num(v), 0) + lines.reduce((s, l) => s + num(l.amount), 0) + num(f.rest);
  // A receipt is in one currency: that of the invoices it pays (else the company's), so only matching accounts are offered
  const invs = open.data?.items || [];
  const chosen = invs.find((i) => num(alloc[i.id]) > 0) || (num(f.rest) > 0 ? invs[0] : null);
  const cur = chosen?.currency || company?.currency;
  const accts = cash.data?.items || [];
  const fits = accts.filter((a) => (a.kind === "bank" ? a.currency : company?.currency) === cur);
  const picked = accts.find((a) => a.id === f.received_in);
  const mismatch = picked && cur && fits.every((a) => a.id !== picked.id);
  useEffect(() => {
    if (mismatch && fits[0]) set("received_in", fits[0].id);
  }, [mismatch, cur]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    const body = {
      company_id: companyId, date: f.date, reference: f.reference || null, received_in: f.received_in,
      customer_code: f.payer_type === "customer" ? f.customer?.code : null, payer: f.payer_type === "other" ? f.payer : null,
      description: f.description || null, unallocated_minor: num(f.rest),
      lines: [
        ...Object.entries(alloc).filter(([, v]) => num(v) > 0).map(([id, v]) => ({ invoice_id: id, amount_minor: num(v) })),
        ...lines.filter((l) => num(l.amount) > 0).map((l) => ({ account: l.account, description: l.description || null, amount_minor: num(l.amount) })),
      ],
    };
    const r = await run("save", () => api.post("/accounting/receipts", body), (res) => `Receipt ${res.data.number} recorded`);
    if (r) nav(`/finance/receipts/${r.data.id}`);
  };

  return (
    <>
      <BackLink to="/finance/receipts" label="Receipts" />
      <PageHeader title="New receipt" sub={`${company?.label || ""}. Pay off invoices, part or whole, or record money that isn't for an invoice.`} />
      <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); save(); }}>
        <Panel>
          <div className="grid gap-4 md:grid-cols-3">
            <Input label="Date" type="date" max={localToday()} value={f.date} onChange={(e) => set("date", e.target.value)} />
            <div>
              <Select label="Received in" value={f.received_in} placeholder="Choose an account" options={cashOptions(fits.length ? fits : accts)}
                onChange={(e) => set("received_in", e.target.value)} />
              {chosen && <p className="mt-1.5 text-xs text-white/55">{cur} receipt, so only {cur} accounts are listed.</p>}
            </div>
            <Input label="Reference" value={f.reference} onChange={(e) => set("reference", e.target.value)} placeholder="Given automatically if left empty" />
            <Select label="Paid by" value={f.payer_type} options={[{ value: "customer", label: "A customer" }, { value: "other", label: "Someone else" }]}
              onChange={(e) => { set("payer_type", e.target.value); set("customer", null); setAlloc({}); }} />
            <div className="md:col-span-2">
              {f.payer_type === "customer"
                ? (companyId && <CustomerPicker key={companyId} value={f.customer?.code || ""} onChange={(c) => { set("customer", c); setAlloc({}); }} path="/accounting/customers" params={{ company_id: companyId }} />)
                : <Input label="Name" value={f.payer} onChange={(e) => set("payer", e.target.value)} />}
            </div>
            <Input label="Description" className="md:col-span-3" value={f.description} onChange={(e) => set("description", e.target.value)} />
          </div>
        </Panel>
        {f.customer && (
          <Panel title="Unpaid invoices" bodyClassName="space-y-4 p-5">
            {open.error && <Alert>{open.error}</Alert>}
            <Allocation label="Invoice" values={alloc} setValues={setAlloc} pin={preInvoice}
              rows={(open.data?.items || []).map((i) => ({ id: i.id, ref: i.number, due: i.due_date, open: i.balance_minor, currency: i.currency }))} />
            {open.data?.items?.length > 0 && (
              <Input label="Or an amount for the oldest invoices first" className="w-72" inputMode="decimal" value={f.rest} onChange={(e) => set("rest", e.target.value)} />
            )}
          </Panel>
        )}
        <Panel title="Other money in"><AccountLines lines={lines} setLines={setLines} accounts={accounts} defaultType="income" /></Panel>
        <div className="flex flex-wrap items-center gap-4">
          <Button type="submit" busy={busy === "save"} disabled={!f.received_in || total <= 0 || (cur && fits.length === 0)}>Create</Button>
          <Button type="button" variant="ghost" onClick={() => nav("/finance/receipts")}>Cancel</Button>
          <p className="text-sm text-white/60">Total <span className="ml-1 text-[17px] font-semibold tabular-nums text-white">{cur} {amt(total)}</span></p>
          {cur && fits.length === 0 && <p className="text-sm text-amber-300">There is no {cur} bank or cash account. Add one before recording this receipt.</p>}
          {(!f.received_in || total <= 0) && <p className="text-sm text-white/50">{!f.received_in ? "Choose the account the money went into." : "Pick the invoices it pays, or add an account line."}</p>}
        </div>
      </form>
    </>
  );
}

function ReceiptView() {
  const { id } = useParams();
  const { company } = useFinance();
  const { data: r, error } = useApi(`/accounting/receipts/${id}`);
  if (error) return <Alert>{error}</Alert>;
  if (!r) return null;
  return (
    <>
      <BackLink to="/finance/receipts" label="Receipts" />
      <PageHeader title={<>Receipt <span className="whitespace-nowrap">{r.number}</span></>} sub={`${r.payer || "Payer not named"} · ${fmtDay(r.date)}`}
        actions={<Button variant="ghost" onClick={() => window.print()}><Printer size={14} /> Print or PDF</Button>} />
      <div className="max-w-3xl">
        <PaperSheet label="Receipt document">
          <header className="flex flex-wrap justify-between gap-6">
            <div>
              <p className="text-[26px] font-bold tracking-tight text-neutral-900">Receipt</p>
              <p className="mt-4 text-neutral-500">Received from</p>
              <p className="font-semibold text-neutral-900">{r.payer || "-"}</p>
            </div>
            <dl className="grid grid-cols-[auto_auto] gap-x-6 gap-y-1 self-start text-right">
              <dt className="col-span-2 mb-2 font-semibold text-neutral-900">{company?.label}</dt>
              <dt className="text-neutral-500">Receipt number</dt><dd className="whitespace-nowrap">{r.number}</dd>
              <dt className="text-neutral-500">Date</dt><dd>{fmtDay(r.date)}</dd>
            </dl>
          </header>
          {r.description && <p className="mt-6">{r.description}</p>}
          <table className="mt-8 w-full text-left tabular-nums">
            <thead className="text-[13px] text-neutral-500"><tr><th className="pb-2 font-semibold">For</th><th className="pb-2 text-right font-semibold">Amount</th></tr></thead>
            <tbody>
              {r.lines.map((l, i) => (
                <tr key={i}><td className="py-2">{l.kind === "invoice" ? <>Sales invoice <Link to={`/finance/sales-invoices/${l.invoice_id}`} className="text-jb-deep underline">{l.invoice_number}</Link></> : `${l.account}${l.description ? `, ${l.description}` : ""}`}</td>
                  <td className="py-2 text-right">{amt(l.amount_minor)}</td></tr>
              ))}
            </tbody>
            <tfoot><tr className="text-[16px] font-bold text-neutral-900"><td className="pt-3">Total {r.currency}</td><td className="pt-3 text-right">{amt(r.amount_minor)}</td></tr></tfoot>
          </table>
        </PaperSheet>
      </div>
    </>
  );
}

// ---------- Payments ----------

const PAY_TONE = { pending_approval: "amber", approved: "blue", paying: "blue", paid: "green", rejected: "red" };
const PAY_LABEL = { pending_approval: "Waiting for approval", approved: "Approved, not paid", paying: "Paying", paid: "Paid", rejected: "Rejected" };

export function Payments() {
  return (
    <Routes>
      <Route index element={<PaymentList />} />
      <Route path="new" element={<PaymentForm />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function PaymentList() {
  const { companyId } = useFinance();
  const { can } = useAuth();
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, error, loading, reload } = useApi(companyId ? "/accounting/payments" : null, { company_id: companyId, ...(dq && { q: dq }) });
  return (
    <>
      <PageHeader title="Payments" sub="Money paid out. Every payment goes to its approver first; mark it paid once it has left the bank."
        actions={can("finance", "create") && <Button onClick={() => nav("/finance/payments/new")}><Plus size={15} /> New payment</Button>} />
      <Input label="Search" className="mb-4 w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Reference, payee or invoice" />
      <DataTable rows={data?.items} loading={loading} error={error} empty="No payments match."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) },
          { key: "number", label: "Reference", className: "whitespace-nowrap" },
          { key: "payee", label: "Paid to" },
          { key: "for", label: "For", render: (r) => (r.supplier_invoice_id
            ? <Link to={`/finance/purchase-invoices/${r.supplier_invoice_id}`} className="whitespace-nowrap text-jb-soft hover:underline">Invoice {r.invoice_no}</Link>
            : r.description || (r.lines || []).map((l) => l.account).join(", ")) },
          { key: "status", label: "Status", render: (r) => (r.status === "pending_approval" && r.approval_id
            ? <Link to={`/approvals/${r.approval_id}`}><Badge tone="amber">{PAY_LABEL[r.status]}</Badge></Link>
            : <Badge tone={PAY_TONE[r.status]}>{PAY_LABEL[r.status] || r.status}</Badge>) },
          { key: "amount", label: "Amount", className: "text-right tabular-nums whitespace-nowrap", render: (r) => fmtMoney(r.amount_minor, r.currency) },
          { key: "act", label: "", render: (r) => (
            <span className="flex items-center justify-end gap-1">
              {r.status === "approved" && can("finance", "edit") && <ReleasePayment payment={r} onDone={reload} />}
              {["pending_approval", "approved"].includes(r.status) && r.supplier_invoice_id && can("finance", "create") && <CancelPayment payment={r} onDone={reload} />}
            </span>
          ) },
        ]} />
    </>
  );
}

function PaymentForm() {
  const { companyId, company } = useFinance();
  const nav = useNavigate();
  const cash = useCash();
  const accounts = useAccounts();
  const sups = useApi(companyId ? "/accounting/suppliers" : null, { company_id: companyId });
  const [f, setF] = useState({ date: localToday(), paid_from: "", payee_type: "supplier", supplier: "", payee: "", description: "" });
  const open = useApi(f.supplier ? `/accounting/suppliers/${f.supplier}/open-invoices` : null, { company_id: companyId });
  const [alloc, setAlloc] = useState({});
  const [lines, setLines] = useState([]);
  const [run, busy] = useAction();
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  useDefaultCash(cash, f.paid_from, (v) => set("paid_from", v), "paid_from");
  const total = Object.values(alloc).reduce((s, v) => s + num(v), 0) + lines.reduce((s, l) => s + num(l.amount), 0);
  const supplierName = (sups.data?.items || []).find((s) => s.code === f.supplier)?.name;

  const save = async () => {
    const r = await run("save", () => api.post("/accounting/payments", {
      company_id: companyId, date: f.date, paid_from: f.paid_from, description: f.description || null,
      payee: f.payee_type === "supplier" ? supplierName : f.payee,
      lines: [
        ...Object.entries(alloc).filter(([, v]) => num(v) > 0).map(([id, v]) => ({ supplier_invoice_id: id, amount_minor: num(v) })),
        ...lines.filter((l) => num(l.amount) > 0).map((l) => ({ account: l.account, description: l.description || null, amount_minor: num(l.amount) })),
      ],
    }), (res) => `Payment ${res.data.number} sent for approval`);
    if (r) nav("/finance/payments");
  };

  return (
    <>
      <BackLink to="/finance/payments" label="Payments" />
      <PageHeader title="New payment" sub={`${company?.label || ""}. Goes to its approver first; nothing is posted until it is marked paid.`} />
      <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); save(); }}>
        <Panel>
          <div className="grid gap-4 md:grid-cols-3">
            <Input label="Pay on" type="date" value={f.date} onChange={(e) => set("date", e.target.value)} />
            <Select label="Paid from" value={f.paid_from} placeholder="Choose an account" options={cashOptions(cash.data?.items)}
              onChange={(e) => set("paid_from", e.target.value)} />
            <Select label="Paid to" value={f.payee_type} options={[{ value: "supplier", label: "A supplier" }, { value: "other", label: "Someone else" }]}
              onChange={(e) => { set("payee_type", e.target.value); set("supplier", ""); setAlloc({}); }} />
            {f.payee_type === "supplier"
              ? <Select label="Supplier" className="md:col-span-2" value={f.supplier} placeholder="Choose a supplier"
                  options={(sups.data?.items || []).map((s) => ({ value: s.code, label: `${s.name}${s.balance_due_minor ? `, owed ${fmtMoney(s.balance_due_minor, s.currency)}` : ""}` }))}
                  onChange={(e) => { set("supplier", e.target.value); setAlloc({}); }} />
              : <Input label="Name" className="md:col-span-2" value={f.payee} onChange={(e) => set("payee", e.target.value)} />}
            <Input label="Note for the approver" value={f.description} onChange={(e) => set("description", e.target.value)} />
          </div>
        </Panel>
        {f.supplier && (
          <Panel title="Unpaid purchase invoices" bodyClassName="p-5">
            <Allocation label="Invoice" values={alloc} setValues={setAlloc}
              rows={(open.data?.items || []).map((i) => ({ id: i.id, ref: i.invoice_no, due: i.due_date, open: i.unscheduled_minor, currency: i.currency }))} />
          </Panel>
        )}
        <Panel title="Expenses and other accounts"><AccountLines lines={lines} setLines={setLines} accounts={accounts} defaultType="expense" /></Panel>
        <div className="flex flex-wrap items-center gap-4">
          <Button type="submit" busy={busy === "save"} disabled={!f.paid_from || total <= 0}>Send for approval</Button>
          <Button type="button" variant="ghost" onClick={() => nav("/finance/payments")}>Cancel</Button>
          <p className="text-sm text-white/60">Total <span className="ml-1 text-[17px] font-semibold tabular-nums text-white">{amt(total)}</span></p>
          {(!f.paid_from || total <= 0) && <p className="text-sm text-white/50">{!f.paid_from ? "Choose the account it is paid from." : "Tick an invoice or add an account line to set the amount."}</p>}
        </div>
      </form>
    </>
  );
}

// ---------- Transfers ----------

export function Transfers() {
  const { companyId } = useFinance();
  const { can } = useAuth();
  const cash = useCash();
  const { data, error, loading, reload } = useApi(companyId ? "/accounting/transfers" : null, { company_id: companyId });
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const save = async () => {
    const r = await run("save", () => api.post("/accounting/transfers", { company_id: companyId, date: f.date, from_account: f.from,
      to_account: f.to, amount_minor: num(f.amount), description: f.description || null }), (res) => `Transfer ${res.data.number} recorded`);
    if (r) { setF(null); reload(); }
  };
  return (
    <>
      <PageHeader title="Transfers" sub="Money moved between your own bank and cash accounts."
        actions={can("finance", "edit") && <Button onClick={() => setF({ date: localToday(), from: "", to: "", amount: "", description: "" })}><Plus size={15} /> New transfer</Button>} />
      <DataTable rows={data?.items} loading={loading} error={error} empty="No transfers yet."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) },
          { key: "number", label: "Reference", className: "whitespace-nowrap" },
          { key: "from", label: "From", render: (r) => r.from?.name },
          { key: "to", label: "To", render: (r) => r.to?.name },
          { key: "description", label: "Description", render: (r) => r.description || "" },
          { key: "amount", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (r) => fmtMoney(r.amount_minor, r.currency) },
        ]} />
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title="New transfer" busy={busy === "save"} submitLabel="Record transfer"
        onSubmit={save} submitDisabled={!f?.from || !f?.to || num(f?.amount) <= 0}>
        {f && <div className="grid gap-3 sm:grid-cols-2">
          <Select label="From" value={f.from} placeholder="Choose" options={cashOptions(cash.data?.items, f.to)} onChange={(e) => setF({ ...f, from: e.target.value })} />
          <Select label="To" value={f.to} placeholder="Choose" options={cashOptions(cash.data?.items, f.from)} onChange={(e) => setF({ ...f, to: e.target.value })} />
          <Input label="Amount" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Date" type="date" max={localToday()} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
          <Input label="Description" className="sm:col-span-2" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        </div>}
      </FormDialog>
    </>
  );
}

// ---------- Reconciliation records (shown on the Bank reconciliations page) ----------

export function ReconciliationRecords({ account }) {
  const { companyId } = useFinance();
  const { can } = useAuth();
  const { data, reload } = useApi(companyId ? "/accounting/bank-reconciliations" : null, { company_id: companyId });
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const rows = (data?.items || []).filter((r) => !account || r.bank_account_id === account.id);
  const save = async () => {
    const r = await run("save", () => api.post("/accounting/bank-reconciliations", { company_id: companyId, bank_account_id: account.id,
      date: f.date, statement_balance_minor: num(f.balance) }), "Reconciliation recorded");
    if (r) { setF(null); reload(); }
  };
  if (!account || account.company_id !== companyId) return null;
  return (
    <section className="mt-8" aria-label="Reconciliations">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-white">Reconciliations for {account.name}</h2>
        {can("finance", "edit") && <Button variant="ghost" onClick={() => setF({ date: localToday(), balance: "" })}>Reconcile to a statement balance</Button>}
      </div>
      <DataTable rows={rows} empty="No reconciliations recorded yet." columns={[
        { key: "date", label: "Statement date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) },
        { key: "statement", label: "Statement balance", className: "whitespace-nowrap text-right tabular-nums", render: (r) => amt(r.statement_balance_minor) },
        { key: "book", label: "Books", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.book_balance_minor == null ? <span title={r.note} className="text-white/45">By statement lines</span> : amt(r.book_balance_minor)) },
        { key: "gap", label: "Difference", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.discrepancy_minor ? <span className="text-red-300">{amt(r.discrepancy_minor)}</span> : r.discrepancy_minor === 0 ? amt(0) : "") },
        { key: "lines", label: "Lines to match", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.unmatched_lines || "" },
        { key: "status", label: "Status", className: "whitespace-nowrap", render: (r) => <Badge tone={r.status === "reconciled" ? "green" : "red"}>{r.status === "reconciled" ? "Reconciled" : "Not reconciled"}</Badge> },
      ]} />
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title="Reconcile to a statement balance" busy={busy === "save"} onSubmit={save}
        submitLabel="Record" description="The closing balance printed on the bank statement. The difference against the books is what is left to find.">
        {f && <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Statement date" type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
          <Input label={`Closing balance (${account.currency})`} inputMode="decimal" value={f.balance} onChange={(e) => setF({ ...f, balance: e.target.value })} />
        </div>}
      </FormDialog>
    </section>
  );
}
