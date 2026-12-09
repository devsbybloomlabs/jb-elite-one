/**
 * Finance > Books (P13c, Manager.io depth): fixed assets with monthly depreciation and disposal, credit and debit notes,
 * and the lock date. Every action posts one balanced journal entry.
 */
import { useState } from "react";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney, fmtWhole } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Figure, FormDialog, toMinor, useAction } from "@/components/biz";
import { fmtDay } from "../dayText";

const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return d.toISOString().slice(0, 7); };

export function FixedAssets() {
  const { can, user } = useAuth();
  const companies = (user?.company_ids || []).filter((c) => c !== "*");
  const [company, setCompany] = useState(companies[0] || "JBE-PH");
  const { data, loading, error, reload } = useApi("/finance/fixed-assets", { company_id: company });
  const [f, setF] = useState(null);
  const [dep, setDep] = useState(null);
  const [disp, setDisp] = useState(null);
  const [run, busy] = useAction();
  const items = data?.items || [];
  const cost = items.filter((a) => a.status === "active").reduce((s, a) => s + a.cost_minor, 0);
  const book = items.filter((a) => a.status === "active").reduce((s, a) => s + a.book_value_minor, 0);
  const m = (v) => fmtMoney(v, "PHP");
  const save = async () => {
    const r = await run("save", () => api.post("/finance/fixed-assets", { ...f, company_id: company, cost_minor: toMinor(f.cost), salvage_minor: toMinor(f.salvage || "0"),
      life_months: Number(f.life_months) }), "Asset added");
    if (r) { setF(null); reload(); }
  };
  const runDep = async () => {
    const r = await run("dep", () => api.post("/finance/depreciation-runs", { company_id: company, period: dep }), "Depreciation posted");
    if (r) { setDep(null); reload(); }
  };
  const dispose = async () => {
    const r = await run("disp", () => api.post(`/finance/fixed-assets/${disp.id}/dispose`, { on: disp.on, proceeds_minor: toMinor(disp.proceeds || "0"), reason: disp.reason }), "Asset disposed");
    if (r) { setDisp(null); reload(); }
  };
  return (
    <>
      <PageHeader title="Fixed assets" sub="Equipment, demo units and vehicles at cost, depreciated straight-line each month."
        actions={<>
          {can("finance", "approve") && <Button info="Run depreciation" variant="ghost" onClick={() => setDep(lastMonth())}>Run depreciation</Button>}
          {can("finance", "create") && <Button onClick={() => setF({ name: "", category: "equipment", cost: "", salvage: "0", life_months: "60", acquired_on: new Date().toISOString().slice(0, 10), post_acquisition: false })}><Plus size={15} /> New asset</Button>}
        </>} />
      <div className="mb-4 w-44"><Select label="Company" value={company} onChange={(e) => setCompany(e.target.value)} options={companies.length ? companies : ["JBE-PH"]} /></div>
      <section className="card mb-5 grid grid-cols-2 gap-6 p-6 sm:grid-cols-3">
        <Figure size="md" label="Cost of assets in use" value={fmtWhole(cost, "PHP")} title={m(cost)} info="What the active assets cost when bought." />
        <Figure size="md" label="Book value" value={fmtWhole(book, "PHP")} title={m(book)} tone="blue" info="Cost minus the depreciation charged so far." />
        <Figure size="md" label="Assets" value={items.length} info="Assets in the register, active and disposed." />
      </section>
      <DataTable rows={items} loading={loading} error={error} empty="No fixed assets yet."
        columns={[
          { key: "number", label: "No.", className: "whitespace-nowrap" },
          { key: "name", label: "Asset", render: (a) => <span className="text-white">{a.name}</span> },
          { key: "acquired_on", label: "Acquired", className: "whitespace-nowrap", render: (a) => fmtDay(a.acquired_on) },
          { key: "cost", label: "Cost", className: "whitespace-nowrap text-right tabular-nums", render: (a) => m(a.cost_minor) },
          { key: "monthly", label: "Per month", className: "whitespace-nowrap text-right tabular-nums", render: (a) => m(a.monthly_minor) },
          { key: "acc", label: "Depreciated", className: "whitespace-nowrap text-right tabular-nums", render: (a) => m(a.accumulated_minor) },
          { key: "bv", label: "Book value", className: "whitespace-nowrap text-right tabular-nums", render: (a) => m(a.book_value_minor) },
          { key: "status", label: "Status", className: "whitespace-nowrap", render: (a) => (a.status === "disposed" ? `Disposed ${fmtDay(a.disposed_on)}` : "In use") },
          { key: "act", label: "", className: "whitespace-nowrap text-right", render: (a) => a.status === "active" && can("finance", "approve") && (
            <Button variant="ghost" onClick={() => setDisp({ id: a.id, name: a.name, on: new Date().toISOString().slice(0, 10), proceeds: "0", reason: "" })}>Dispose</Button>) },
        ]} />
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title="New fixed asset" busy={busy === "save"} onSubmit={save}>
        {f && <>
          <Input label="Name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Demo test handler TH-5800" />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Cost (PHP)" required value={f.cost} onChange={(e) => setF({ ...f, cost: e.target.value })} />
            <Input label="Salvage value (PHP)" value={f.salvage} onChange={(e) => setF({ ...f, salvage: e.target.value })} />
            <Input label="Useful life (months)" required type="number" min="1" value={f.life_months} onChange={(e) => setF({ ...f, life_months: e.target.value })} />
            <Input label="Acquired on" required type="date" value={f.acquired_on} onChange={(e) => setF({ ...f, acquired_on: e.target.value })} />
          </div>
          <label className="flex items-center gap-2 text-sm text-white/80">
            <input type="checkbox" checked={f.post_acquisition} onChange={(e) => setF({ ...f, post_acquisition: e.target.checked })} className="accent-[#1F99DD]" />
            Post the purchase now (paid from Cash in bank). Leave off if a purchase invoice already recorded it.
          </label>
        </>}
      </FormDialog>
      <FormDialog open={!!dep} onOpenChange={(o) => !o && setDep(null)} title="Run depreciation" submitLabel="Post depreciation" busy={busy === "dep"} onSubmit={runDep}
        description="Posts one entry for all assets in use: depreciation expense against accumulated depreciation. Each month runs once.">
        <Input label="Month" type="month" value={dep || ""} onChange={(e) => setDep(e.target.value)} />
      </FormDialog>
      <FormDialog open={!!disp} onOpenChange={(o) => !o && setDisp(null)} title={disp ? `Dispose of ${disp.name}` : ""} submitLabel="Dispose" busy={busy === "disp"} onSubmit={dispose}>
        {disp && <>
          <Input label="Date" type="date" value={disp.on} onChange={(e) => setDisp({ ...disp, on: e.target.value })} />
          <Input label="Sale proceeds (PHP, 0 if scrapped)" value={disp.proceeds} onChange={(e) => setDisp({ ...disp, proceeds: e.target.value })} />
          <Input label="Reason" required value={disp.reason} onChange={(e) => setDisp({ ...disp, reason: e.target.value })} />
        </>}
      </FormDialog>
    </>
  );
}

export function Notes() {
  const { can, user } = useAuth();
  const [kind, setKind] = useState("credit");
  const cn = useApi("/finance/credit-notes");
  const dn = useApi("/finance/debit-notes");
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const companies = (user?.company_ids || []).filter((c) => c !== "*");
  const lock = useApi("/finance/lock-date", { company_id: companies[0] || "JBE-PH" });
  const [lockDate, setLockDate] = useState(null);
  const data = kind === "credit" ? cn : dn;
  const save = async () => {
    const url = kind === "credit" ? `/finance/invoices/${f.doc}/credit-notes` : `/finance/supplier-invoices/${f.doc}/debit-notes`;
    const r = await run("save", () => api.post(url, { amount_minor: toMinor(f.amount), reason: f.reason }), kind === "credit" ? "Credit note posted" : "Debit note posted");
    if (r) { setF(null); cn.reload(); dn.reload(); }
  };
  const saveLock = async () => {
    const r = await run("lock", () => api.put("/finance/lock-date", { company_id: companies[0] || "JBE-PH", lock_date: lockDate.value || null, reason: lockDate.reason }), "Lock date saved");
    if (r) { setLockDate(null); lock.reload(); }
  };
  return (
    <>
      <PageHeader title="Credit and debit notes" sub="Correct a posted invoice with a credit note, or a supplier bill with a debit note. Invoices are never edited after posting."
        actions={<>
          {can("finance", "approve") && <Button variant="ghost" onClick={() => setLockDate({ value: lock.data?.lock_date || "", reason: "" })}>
            {lock.data?.lock_date ? `Locked to ${fmtDay(lock.data.lock_date)}` : "Set lock date"}</Button>}
          {can("finance", "create") && <Button onClick={() => setF({ doc: "", amount: "", reason: "" })}><Plus size={15} /> New {kind} note</Button>}
        </>} />
      <div className="mb-4 flex flex-wrap gap-2">
        {["credit", "debit"].map((k) => <Button key={k} variant={kind === k ? "primary" : "ghost"} onClick={() => setKind(k)}>{k === "credit" ? "Credit notes (customers)" : "Debit notes (suppliers)"}</Button>)}
      </div>
      <DataTable rows={data.data?.items} loading={data.loading} error={data.error} empty={`No ${kind} notes yet.`}
        columns={[
          { key: "number", label: "No.", className: "whitespace-nowrap" },
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (n) => fmtDay(n.date) },
          { key: "doc", label: kind === "credit" ? "Invoice" : "Supplier bill", className: "whitespace-nowrap", render: (n) => n.invoice_number || n.invoice_no },
          { key: "party", label: kind === "credit" ? "Customer" : "Supplier", render: (n) => n.customer_name || n.supplier_name },
          { key: "amount", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (n) => fmtMoney(n.amount_minor, n.currency) },
          { key: "reason", label: "Reason" },
        ]} />
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title={`New ${kind} note`} busy={busy === "save"} onSubmit={save}>
        {f && <>
          <Input label={kind === "credit" ? "Sales invoice ID" : "Purchase invoice ID"} required value={f.doc} onChange={(e) => setF({ ...f, doc: e.target.value })}
            hint="Open the invoice and copy its ID from the address bar (starts with inv_ or sin_)." />
          <Input label="Amount, tax included" required value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Reason" required value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        </>}
      </FormDialog>
      <FormDialog open={!!lockDate} onOpenChange={(o) => !o && setLockDate(null)} title="Lock date" busy={busy === "lock"} onSubmit={saveLock}
        description="No entry can be dated on or before this date. Clear it to unlock.">
        {lockDate && <>
          <Input label="Locked up to" type="date" value={lockDate.value} onChange={(e) => setLockDate({ ...lockDate, value: e.target.value })} />
          <Input label="Reason" required value={lockDate.reason} onChange={(e) => setLockDate({ ...lockDate, reason: e.target.value })} placeholder="e.g. November closed" />
        </>}
      </FormDialog>
    </>
  );
}

