import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import MonthInput from "@/components/ui/MonthInput";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, toMinor, useAction, useConfirm } from "@/components/biz";
import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { useSearchParams } from "react-router-dom";
import { money, today } from "./common";
import { fmtDay } from "../dayText";
import { useFinance } from "./kit";
import { localMonth } from "@/lib/format";

const VIEWS = [["journal", "Journal"], ["tb", "Trial balance"], ["coa", "Chart of accounts"], ["adjust", "Manual journals"], ["periods", "Periods"]];
const SOURCES = ["", "invoice", "receipt", "delivery", "goods_receipt", "supplier_invoice", "ap_payment", "bank", "manual", "reversal", "import", "intercompany", "opening",
  "expense_claim", "cash_advance", "petty_cash_fund", "payroll_run", "commission_run"];

function EntryDialog({ entry, onClose, onReversed }) {
  const { can } = useAuth();
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  if (!entry) return null;
  const reversible = entry.source?.type === "manual" && !entry.reversed_by && !entry.reversal_of && can("finance", "approve") && can("finance", "edit");
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} wide title={`${entry.number} · ${fmtDay(entry.date)}`} description={entry.memo}
      submitLabel={reversible ? "Post reversal" : "Close"} busy={busy === "r"}
      onSubmit={async () => { if (!reversible) { onClose(); return; } if (await run("r", () => api.post(`/finance/journals/${entry.id}/reverse`, { reason }), "Reversal posted")) onReversed(); }}>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Entry lines">
        <table className="w-full min-w-[520px] text-sm">
          <thead><tr className="text-left text-white/55"><th className="py-1 font-medium">Account</th><th className="py-1 font-medium">Detail</th><th className="py-1 text-right font-medium">Debit</th><th className="py-1 text-right font-medium">Credit</th></tr></thead>
          <tbody>
            {entry.lines.map((l, i) => (
              <tr key={i} className="text-white/85">
                <td className="py-1.5 pr-3">{l.account} {l.account_name}</td>
                <td className="py-1.5 pr-3 text-white/55">{Object.entries(l.dims || {}).filter(([k]) => k !== "country").map(([, v]) => v).join(" · ")}</td>
                <td className="whitespace-nowrap py-1.5 text-right tabular-nums">{l.debit_minor ? money(l.debit_minor, entry.currency) : ""}</td>
                <td className="whitespace-nowrap py-1.5 pl-3 text-right tabular-nums">{l.credit_minor ? money(l.credit_minor, entry.currency) : ""}</td>
              </tr>
            ))}
            <tr className="font-semibold text-white"><td className="pt-2">Total</td><td /><td className="whitespace-nowrap pt-2 text-right tabular-nums">{money(entry.total_minor, entry.currency)}</td><td className="whitespace-nowrap pt-2 pl-3 text-right tabular-nums">{money(entry.total_minor, entry.currency)}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="text-xs text-white/50">Posted by {entry.posted_by?.name} · source {entry.source?.type}{entry.source?.number ? ` ${entry.source.number}` : ""}{entry.txn ? ` · ${money(entry.txn.amount_minor, entry.txn.currency)} at ${entry.txn.rate}` : ""}.
        Entries can't be edited or deleted; corrections are reversing entries.</p>
      {entry.status === "reversed" && <Alert kind="info">This entry has been reversed.</Alert>}
      {reversible && <Input label="Reason for reversing" required minLength={5} value={reason} onChange={(e) => setReason(e.target.value)} />}
    </FormDialog>
  );
}

function Journal({ company, onNew }) {
  const { can } = useAuth();
  const [source, setSource] = useState("");
  const [q, setQ] = useState(() => new URLSearchParams(window.location.search).get("q") || "");
  const [open, setOpen] = useState(null);
  const dq = useDebounced(q);
  const { data, loading, error, reload } = useApi("/finance/journals", { company_id: company, source: source || undefined, q: dq || undefined });
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Source" className="w-48" value={source} onChange={(e) => setSource(e.target.value)} options={SOURCES.map((s) => ({ value: s, label: s ? s.replace(/_/g, " ") : "All sources" }))} />
        <Input label="Search" className="w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Entry, memo or document" />
        {onNew && can("finance", "create") && <Button className="ml-auto" onClick={onNew}><Plus size={14} /> New journal entry</Button>}
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} exportDataset="journal_entries" onRowClick={setOpen}
        columns={[
          { key: "number", label: "Entry", render: (e) => <span className="whitespace-nowrap">{e.number}</span> },
          { key: "date", label: "Date", render: (e) => <span className="whitespace-nowrap">{fmtDay(e.date)}</span> }, { key: "memo", label: "Memo" },
          { key: "src", label: "Source", className: "min-w-[10rem]", render: (e) => `${(e.source?.type || "").replace(/_/g, " ")}${e.source?.number ? ` ${e.source.number}` : ""}` },
          { key: "status", label: "", render: (e) => e.status === "reversed" ? <Status value="reversed" /> : e.reversal_of ? "reversal" : "" },
          { key: "total", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (e) => money(e.total_minor, e.currency) },
        ]} />
      <EntryDialog entry={open} onClose={() => setOpen(null)} onReversed={() => { setOpen(null); reload(); }} />
    </>
  );
}

function TrialBalance({ company }) {
  const [asOf, setAsOf] = useState(today());
  const { data, error } = useApi("/finance/trial-balance", { company_id: company, as_of: asOf });
  return (
    <>
      <Input label="As of" type="date" className="mb-4 w-48" max={today()} value={asOf} onChange={(e) => setAsOf(e.target.value)} />
      {error && <Alert>{error}</Alert>}
      {data && (
        <>
          <p className={cn("mb-3 text-sm", data.balanced ? "text-emerald-300" : "text-red-300")}>
            {data.balanced ? "Debits equal credits." : "Out of balance: check the nightly drift alert."} {money(data.total_debit_minor, data.currency)}
          </p>
          <DataTable rows={data.items} rowKey="account" columns={[
            { key: "account", label: "Account", render: (r) => `${r.account} ${r.name}` }, { key: "type", label: "Type" },
            { key: "dr", label: "Debit", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.debit_minor ? money(r.debit_minor, data.currency) : "" },
            { key: "cr", label: "Credit", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.credit_minor ? money(r.credit_minor, data.currency) : "" },
          ]} />
        </>
      )}
    </>
  );
}

function Accounts({ company }) {
  const { can } = useAuth();
  const { data, error, reload } = useApi("/finance/accounts", { company_id: company });
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ code: "", name: "", type: "expense", cf: "" });
  const [run, busy] = useAction();
  const save = async () => {
    const body = { company_id: company, code: f.code, name: f.name, type: f.type, cf: ["income", "expense"].includes(f.type) ? null : (f.cf || "operating") };
    if (await run("a", () => api.post("/finance/accounts", body), "Account added")) { setOpen(false); reload(); }
  };
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-white/55">Placeholder chart, shared across companies until JB Elite's chart of accounts arrives.</p>
        {can("finance", "approve") && can("finance", "edit") && <Button variant="ghost" onClick={() => setOpen(true)}><Plus size={14} /> Add account</Button>}
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} columns={[
        { key: "code", label: "Code", className: "whitespace-nowrap tabular-nums" }, { key: "name", label: "Name" }, { key: "type", label: "Type" },
        { key: "cf", label: "Cash flow", render: (a) => a.cf || "" },
        { key: "flags", label: "", render: (a) => [a.intercompany && "intercompany", a.control && "control", !a.active && "inactive"].filter(Boolean).join(", ") },
        { key: "bal", label: "Balance", className: "whitespace-nowrap text-right tabular-nums", render: (a) => money(a.balance_minor, data.currency) },
      ]} />
      <FormDialog open={open} onOpenChange={setOpen} title="Add account" busy={busy === "a"} onSubmit={save}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Code" required pattern="\d{4,6}" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} hint="4 to 6 digits" />
          <Input label="Name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <Select label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} options={["asset", "liability", "equity", "income", "expense"]} />
          {!["income", "expense"].includes(f.type) && <Select label="Cash-flow class" value={f.cf || "operating"} onChange={(e) => setF({ ...f, cf: e.target.value })} options={["cash", "operating", "investing", "financing"]} />}
        </div>
      </FormDialog>
    </>
  );
}

function Adjustments({ company, startOpen }) {
  const { can } = useAuth();
  const { data, reload } = useApi("/finance/journal-requests");
  const { data: accts } = useApi("/finance/accounts", { company_id: company });
  const [open, setOpen] = useState(!!startOpen);
  const blank = { account: "", debit: "", credit: "", department: "" };
  const [f, setF] = useState({ date: today(), memo: "", reason: "", lines: [blank, blank] });
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const { user } = useAuth();
  const mayWithdraw = (r) => r.status === "pending_approval" && can("finance", "create")
    && (r.requested_by?.id === user?.id || (user?.role_ids || []).some((x) => x === "finance_manager" || x === "super_admin"));
  const dr = f.lines.reduce((s, l) => s + (toMinor(l.debit || 0) || 0), 0);
  const cr = f.lines.reduce((s, l) => s + (toMinor(l.credit || 0) || 0), 0);
  const setLine = (i, k, v) => setF({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, [k]: v } : l)) });
  const save = async () => {
    const bad = f.lines.find((l) => !l.account && (l.debit || l.credit));
    if (bad) { toast.error("Choose an account for every line that has an amount"); return; }
    if (f.lines.some((l) => toMinor(l.debit || 0) < 0 || toMinor(l.credit || 0) < 0)) { toast.error("Amounts can't be negative"); return; }
    if (f.lines.filter((l) => l.account).length < 2) { toast.error("A journal needs at least two lines with an account"); return; }
    if (dr !== cr || dr === 0) { toast.error("Debits and credits must be equal and more than zero"); return; }
    const body = { company_id: company, date: f.date, memo: f.memo, reason: f.reason,
      lines: f.lines.filter((l) => l.account).map((l) => ({ account: l.account, debit_minor: toMinor(l.debit || 0) || 0, credit_minor: toMinor(l.credit || 0) || 0, department: l.department || null })) };
    if (await run("j", () => api.post("/finance/journals", body), "Sent for approval")) { setOpen(false); setF({ date: today(), memo: "", reason: "", lines: [blank, blank] }); reload(); }
  };
  const options = [{ value: "", label: "Account" }, ...(accts?.items || []).filter((a) => a.active).map((a) => ({ value: a.code, label: `${a.code} ${a.name}` }))];
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-white/55">A manual journal entry posts to the books only after the approval chain signs off.</p>
        {can("finance", "create") && <Button onClick={() => setOpen(true)}><Plus size={14} /> New journal entry</Button>}
      </div>
      <DataTable rows={data?.items} empty="No manual journals yet." columns={[
        { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "company_id", label: "Company", className: "whitespace-nowrap" }, { key: "memo", label: "Memo" },
        { key: "by", label: "Requested by", render: (r) => r.requested_by?.name },
        { key: "status", label: "Status", className: "whitespace-nowrap", render: (r) => <><Status value={r.status} />{r.entry_number ? ` ${r.entry_number}` : ""}{r.error ? ` ${r.error}` : ""}</> },
        { key: "total", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.total_minor, r.currency) },
        { key: "act", label: "", render: (r) => mayWithdraw(r) && (
          <Button variant="ghost" data-testid="withdraw-journal" busy={busy === `w-${r.id}`}
            onClick={() => ask({ title: "Withdraw this journal?", text: "It has not been posted. It leaves the approvers' queue and the books stay as they are.", action: "Withdraw", keep: "Keep it" },
              async () => { if (await run(`w-${r.id}`, () => api.post(`/finance/journal-requests/${r.id}/withdraw`, {}), "Journal withdrawn")) reload(); })}>Withdraw</Button>
        ) },
      ]} />
      {confirmUi}
      <FormDialog open={open} onOpenChange={setOpen} wide title="New manual journal" busy={busy === "j"} onSubmit={save} submitLabel="Send for approval"
        description={`${company} · amounts in the company's currency`}>
        <div className="grid gap-3 sm:grid-cols-[160px_1fr]">
          <Input label="Date" type="date" required max={today()} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
          <Input label="Memo" required minLength={3} value={f.memo} onChange={(e) => setF({ ...f, memo: e.target.value })} placeholder="e.g. Accrue November rent" />
        </div>
        <div className="space-y-2">
          {f.lines.map((l, i) => (
            <div key={i} className="grid grid-cols-2 items-end gap-2 sm:grid-cols-[1fr_110px_110px_120px_auto]">
              <Select aria-label="Account" className="col-span-2 sm:col-span-1" value={l.account} onChange={(e) => setLine(i, "account", e.target.value)} options={options} />
              <Input aria-label="Debit" placeholder="Debit" inputMode="decimal" value={l.debit} onChange={(e) => setLine(i, "debit", e.target.value)} />
              <Input aria-label="Credit" placeholder="Credit" inputMode="decimal" value={l.credit} onChange={(e) => setLine(i, "credit", e.target.value)} />
              <Input aria-label="Department" placeholder="Department" value={l.department} onChange={(e) => setLine(i, "department", e.target.value)} />
              <Button type="button" variant="ghost" aria-label="Remove line" disabled={f.lines.length <= 2} onClick={() => setF({ ...f, lines: f.lines.filter((_, j) => j !== i) })}><Trash2 size={14} /></Button>
            </div>
          ))}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button type="button" variant="ghost" onClick={() => setF({ ...f, lines: [...f.lines, blank] })}><Plus size={14} /> Add line</Button>
            <p className={cn("text-sm tabular-nums", dr === cr && dr > 0 ? "text-emerald-300" : "text-amber-300")}>
              Debits {(dr / 100).toLocaleString(undefined, { minimumFractionDigits: 2 })} · Credits {(cr / 100).toLocaleString(undefined, { minimumFractionDigits: 2 })}{dr !== cr ? " · not balanced" : ""}
            </p>
          </div>
        </div>
        <Input label="Why is this needed?" required minLength={5} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
      </FormDialog>
    </>
  );
}

function Periods({ company }) {
  const { can } = useAuth();
  const { data, reload } = useApi("/finance/periods", { company_id: company });
  const [period, setPeriod] = useState(() => localMonth(1));
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  const call = async (action) => {
    if (await run(action, () => api.post(`/finance/periods/${action}`, { company_id: company, period, reason: reason || null }), action === "close" ? "Period closed" : "Period reopened")) { setReason(""); reload(); }
  };
  return (
    <>
      <p className="mb-4 text-sm text-white/55">A closed month accepts no manual postings. Automatic postings dated in it move to the next open month.</p>
      {can("finance", "approve") && can("finance", "edit") && (
        <div className="mb-5 flex flex-wrap items-end gap-3">
          <MonthInput label="Month" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} />
          <Input label="Reason (needed to reopen)" className="w-72" value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button busy={busy === "close"} onClick={() => call("close")}>Close month</Button>
          <Button variant="ghost" busy={busy === "reopen"} onClick={() => call("reopen")}>Reopen</Button>
        </div>
      )}
      <DataTable rows={data?.items} empty="Every month is open." columns={[
        { key: "period", label: "Month", render: (p) => fmtDay(p.period) }, { key: "status", label: "Status", render: (p) => <Status value={p.status === "closed" ? "closed" : "open"} /> },
        { key: "by", label: "By", render: (p) => (p.status === "closed" ? p.closed_by?.name : p.reopened_by?.name) },
      ]} />
    </>
  );
}

/** The ledger's views, shown in two Finance places (P12): Journal entries (journal, adjustments, trial balance)
 * and Settings (chart of accounts, periods). The company comes from the Finance side list. */
export default function Ledger({ title = "General ledger", sub = "Every posting from invoices, receipts, deliveries, purchases and the bank, per company.",
  views = VIEWS.map(([k]) => k), children }) {
  const [sp] = useSearchParams();
  const shownViews = VIEWS.filter(([k]) => views.includes(k));
  const [view, setView] = useState(views.includes(sp.get("view")) ? sp.get("view") : views[0]);
  const [startNew, setStartNew] = useState(false);  // "New journal entry" on the Journal tab opens the form on Manual journals
  const { companyId: co } = useFinance();
  return (
    <>
      <PageHeader title={title} sub={sub} />
      {children}
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <TabRow as="div" plain role="tablist" aria-label="Ledger views" className="flex-wrap">
          {shownViews.map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} onClick={() => { setStartNew(false); setView(k); }}
              className={tabClass(view === k)}>{l}</button>
          ))}
        </TabRow>
      </div>
      {co && view === "journal" && <Journal company={co} onNew={views.includes("adjust") ? () => { setStartNew(true); setView("adjust"); } : null} />}
      {co && view === "tb" && <TrialBalance company={co} />}
      {co && view === "coa" && <Accounts company={co} />}
      {co && view === "adjust" && <Adjustments company={co} startOpen={startNew} />}
      {co && view === "periods" && <Periods company={co} />}
    </>
  );
}
