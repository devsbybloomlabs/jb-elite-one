import { useEffect, useState } from "react";
import { Upload, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";
import SearchPicker from "@/components/SearchPicker";
import { useSearchParams } from "react-router-dom";
import { money } from "./common";
import { fmtDay } from "../dayText";
import { ReconciliationRecords } from "./Cash";
import { loadGate } from "@/components/ui/LoadOrError";

function Summary({ accountId, version }) {
  const { data, error, loading, reload } = useApi(`/finance/bank/accounts/${accountId}/reconciliation`);
  useEffect(() => { reload(); }, [version, reload]);
  const gate = loadGate({ data, error, loading, reload }, { rows: 2, card: true });
  if (gate) return gate;
  const cur = data.account.currency;
  return (
    <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:p-6 lg:grid-cols-4 [&>div]:min-w-0" aria-label="Reconciliation">
      <div><p className="break-words text-2xl font-bold tabular-nums sm:text-3xl">{data.unmatched.lines}</p><p className="text-sm text-white/70">Lines to match</p>
        <p className="text-xs text-white/45">{money(data.unmatched.amount_minor, cur)} net</p></div>
      <div><p className="break-words text-2xl font-bold tabular-nums sm:text-3xl text-jb-soft">{data.matched.lines}</p><p className="text-sm text-white/70">Matched</p></div>
      <div><p className="whitespace-nowrap text-2xl font-bold tabular-nums">{data.statement_balance_minor != null ? money(data.statement_balance_minor, cur) : "–"}</p>
        <p className="text-sm text-white/70">{data.statement_balance_minor != null ? "Statement closing balance" : "No balance on the last statement"}</p>
        {data.statement_end && <p className="text-xs text-white/45">Statement to {fmtDay(data.statement_end)}</p>}</div>
      <div><p className="break-words text-2xl font-bold tabular-nums sm:text-3xl">{data.book_receipts_not_on_statement}</p><p className="text-sm text-white/70">Receipts in the books, not yet on a statement</p></div>
    </section>
  );
}

/** FIN-04: any active income or expense account in the line's company's chart of accounts, searchable by code or name. */
function PostingAccount({ companyId, value, onChange, selectedLabel }) {
  const [all, setAll] = useState(null);
  const load = async (q) => {
    let rows = all;
    if (!rows) {
      rows = (await api.get("/finance/accounts", { params: { company_id: companyId } })).data.items
        .filter((a) => ["income", "expense"].includes(a.type) && !a.intercompany && a.active !== false);
      setAll(rows);
    }
    const t = (q || "").trim().toLowerCase();
    return t ? rows.filter((a) => a.code.toLowerCase().includes(t) || a.name.toLowerCase().includes(t)) : rows;
  };
  return (
    <SearchPicker label="Account" value={value} onChange={onChange} load={load} getKey={(a) => a.code}
      getLabel={(a) => `${a.code} ${a.name}`} getSub={(a) => (a.type === "income" ? "Income" : "Expense")}
      selectedLabel={selectedLabel} placeholder="Search account code or name" emptyText="No matching income or expense account." />
  );
}

export default function Bank() {
  const { can } = useAuth();
  const { data: accts, reload: reloadAccts } = useApi("/finance/bank/accounts");
  const [sp] = useSearchParams();
  const [aid, setAid] = useState(sp.get("account") || "");
  const [status, setStatus] = useState("unmatched");
  const [version, setVersion] = useState(0);
  const account = accts?.items?.find((a) => a.id === aid) || accts?.items?.[0];
  const { data, error, loading, reload } = useApi(account ? `/finance/bank/accounts/${account.id}/lines` : null, { status: status || undefined });
  const [run, busy] = useAction();
  const [dialog, setDialog] = useState(null);
  const [f, setF] = useState({});
  const refresh = () => { reload(); reloadAccts(); setVersion((v) => v + 1); };
  const edit = can("finance", "edit");

  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const r = await run("up", () => api.post(`/finance/bank/accounts/${account.id}/import`, fd),
      (res) => `${res.data.lines} lines imported${res.data.duplicates ? `, ${res.data.duplicates} already loaded` : ""}${res.data.auto_matched ? `, ${res.data.auto_matched} matched automatically` : ""}`);
    if (r) refresh();
  };
  const match = async (line, s) => {
    if (!(await run(line.id, () => api.post(`/finance/bank/lines/${line.id}/match`, { type: s.type, id: s.id })))) return;
    refresh();
    toast.success(`Matched to ${s.label}`, { action: { label: "Undo", onClick: async () => {
      try { await api.post(`/finance/bank/lines/${line.id}/unmatch`); refresh(); } catch (e) { toast.error(errorText(e)); }
    } } });
  };
  const submit = async () => {
    const { line, kind } = dialog;
    const call = kind === "post" ? () => api.post(`/finance/bank/lines/${line.id}/post`, { account: f.account, memo: f.memo })
      : () => api.post(`/finance/bank/lines/${line.id}/ignore`, { reason: f.reason });
    if (await run("d", call, kind === "post" ? "Posted to the books" : "Line ignored")) { setDialog(null); setF({}); refresh(); }
  };

  return (
    <>
      <PageHeader title="Bank reconciliations" sub="Load a statement, match each line to what the books hold, post bank-only items, then reconcile to the statement balance."
        actions={account && edit && <>
          <label className={`inline-flex cursor-pointer items-center gap-2 rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-black transition hover:bg-jb-soft ${busy === "up" ? "opacity-60" : ""}`}>
            <Upload size={15} /> Import statement
            <input type="file" className="sr-only" accept=".csv,.xlsx,.ofx,.qfx" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
          </label>
          {account.api && <Button variant="ghost" busy={busy === "sync"} onClick={async () => { if (await run("sync", () => api.post(`/finance/bank/accounts/${account.id}/sync`), "Synced from the bank")) refresh(); }}><RefreshCw size={15} /> Sync from bank</Button>}
        </>} />
      {accts?.items?.length === 0 && <Alert kind="info">No bank accounts yet.</Alert>}
      {account && (
        <>
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <Select label="Account" className="w-full sm:w-[32rem] sm:max-w-full" value={account.id} onChange={(e) => setAid(e.target.value)}
              options={accts.items.map((a) => ({ value: a.id, label: `${a.name} ${a.currency} ··${a.account_last4}${new Set(accts.items.map((x) => x.company_id)).size > 1 ? ` (${a.company_id})` : ""}${a.unmatched ? ` · ${a.unmatched} to match` : ""}` }))} />
            <Select label="Show" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}
              options={[{ value: "unmatched", label: "To match" }, { value: "matched", label: "Matched" }, { value: "ignored", label: "Ignored" }, { value: "", label: "All" }]} />
          </div>
          <p className="mb-4 text-xs text-white/50">Statement columns: date, description, reference, amount (money in positive) or debit and credit, and balance. CSV, Excel or OFX.</p>
          <Summary accountId={account.id} version={version} />
          {error && <Alert>{error}</Alert>}
          <DataTable rows={data?.items} loading={loading} empty={status === "unmatched" ? "Everything on the statements is matched." : "No lines."}
            columns={[
              { key: "date", label: "Date", className: "whitespace-nowrap", render: (l) => fmtDay(l.date) },
              { key: "description", label: "Description", render: (l) => <><p className="text-white/90">{l.description}</p><p className="text-xs text-white/50">{l.reference}</p></> },
              { key: "amount", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (l) => <span className={l.amount_minor > 0 ? "text-emerald-300" : ""}>{money(l.amount_minor, l.currency)}</span> },
              { key: "match", label: "Match", render: (l) => l.status !== "unmatched" ? (
                <span className="text-sm text-white/75"><Status value={l.status} /> {l.match?.label || l.ignore_reason}{l.match?.auto ? " (automatic)" : ""}</span>
              ) : (
                <div className="space-y-1.5">
                  {l.suggestions?.length ? l.suggestions.slice(0, 3).map((s) => (
                    <div key={s.id} className="flex flex-wrap items-center gap-2 text-sm">
                      {edit && <Button variant="ghost" className="px-2.5 py-1 text-xs" aria-label={`Match to ${s.label}`} busy={busy === l.id} onClick={() => match(l, s)}>Accept match</Button>}
                      <span className="text-white/80">{s.label}</span>
                      <span className="text-xs text-white/45">{money(s.amount_minor, l.currency)} · {Math.round(s.score * 100)}% sure</span>
                    </div>
                  )) : <p className="text-sm text-white/50">No match in the books.</p>}
                  {edit && <div className="flex flex-wrap gap-2 pt-1">
                    <Button variant="ghost" className="px-2.5 py-1 text-xs" onClick={() => { setF({ account: l.amount_minor < 0 ? "6600" : "4100", accountName: l.amount_minor < 0 ? "Bank charges" : "Service revenue", memo: l.description }); setDialog({ line: l, kind: "post" }); }}>{l.amount_minor < 0 ? "Create payment" : "Create receipt"}</Button>
                    <Button variant="ghost" className="px-2.5 py-1 text-xs" onClick={() => { setF({ reason: "" }); setDialog({ line: l, kind: "ignore" }); }}>Ignore</Button>
                  </div>}
                </div>
              ) },
            ]} />
          <ReconciliationRecords account={account} />
        </>
      )}
      <FormDialog open={!!dialog} onOpenChange={(o) => !o && setDialog(null)} busy={busy === "d"} onSubmit={submit}
        title={dialog?.kind === "post" ? (dialog?.line.amount_minor < 0 ? "Create a payment from this bank line" : "Create a receipt from this bank line") : "Ignore this line"}
        submitLabel={dialog?.kind === "post" ? "Create" : "Ignore"}
        description={dialog && `${dialog.line.description} · ${money(dialog.line.amount_minor, dialog.line.currency)}`}>
        {dialog?.kind === "post" ? (
          <>
            <PostingAccount companyId={dialog.line.company_id} value={f.account} onChange={(a) => setF({ ...f, account: a.code, accountName: a.name })}
              selectedLabel={f.accountName ? `${f.account} ${f.accountName}` : f.account} />
            <Input label="Memo" required value={f.memo || ""} onChange={(e) => setF({ ...f, memo: e.target.value })} />
          </>
        ) : <Input label="Reason" required value={f.reason || ""} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="e.g. Asked the bank to trace this deposit" />}
      </FormDialog>
    </>
  );
}
