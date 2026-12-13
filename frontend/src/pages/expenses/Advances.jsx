import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import SearchPicker from "@/components/SearchPicker";
import { toast } from "sonner";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FormDialog, KeyVals, Status, TextArea, fromMinor, toMinor, useAction, useConfirm, LoadError } from "@/components/biz";
import { ApprovalChain, Figure, money, today, useRoles } from "./common";
import { DecideButtons } from "./ClaimDetail";
import { useMyCompanies } from "@/lib/companies";
import { fmtDay } from "../dayText";
import { SkeletonRows } from "@/components/ui/Skeleton";

function AdvanceRow({ a, showWho }) {
  return (
    <li>
      <Link to={`/expenses/advances/${a.id}`} className="flex items-center gap-3 rounded-xl px-3 py-3 transition hover:bg-white/[0.04]">
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-white">{a.purpose}</p>
          <p className="truncate text-xs text-white/50">{a.number}{showWho ? ` · ${a.employee?.name}` : ""}{a.due_on ? ` · liquidate by ${a.due_on}` : ` · needed ${a.needed_on}`}</p>
        </div>
        <div className="shrink-0 text-right">
          <p className="text-sm font-semibold tabular-nums text-white">{money(a.amount_minor, a.currency)}</p>
          <Status value={a.status} />
        </div>
        <ChevronRight size={16} className="shrink-0 text-white/30" />
      </Link>
    </li>
  );
}

function Funds() {
  const { finance, user } = useRoles();
  const { can } = useAuth();
  const { data, reload } = useApi("/expenses/funds");
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const [f, setF] = useState({});
  const allCos = useMyCompanies();
  const companies = allCos.map((c) => c.value);
  if (!data?.items?.length && !finance) return null;
  const submit = async () => {
    const calls = {
      new: () => api.post("/expenses/funds", { name: f.name, company_id: f.company_id, department: f.department || null, custodian_user_id: f.custodian, float_minor: toMinor(f.amount) }),
      replenish: () => api.post(`/expenses/funds/${dlg.fund.id}/replenish`, { amount_minor: toMinor(f.amount) }),
      count: () => api.post(`/expenses/funds/${dlg.fund.id}/count`, { counted_minor: toMinor(f.amount), note: f.note }),
    };
    if (dlg.kind === "new" && !f.custodian) return toast.error("Choose who holds the cash (the custodian).");
    if (await run("f", calls[dlg.kind], dlg.kind === "count" ? "Count recorded" : dlg.kind === "new" ? "Fund opened" : "Fund replenished")) { setDlg(null); reload(); }
  };
  return (
    <Card title="Petty cash funds" className="mt-5"
      actions={finance && <Button variant="ghost" onClick={() => { setF({ company_id: companies[0] || "JBE-PH" }); setDlg({ kind: "new" }); }}>Open a fund</Button>}>
      {!data?.items?.length && <p className="text-sm text-white/50">No petty cash funds yet.</p>}
      <div className="grid gap-4 md:grid-cols-2">
        {data?.items?.map((x) => (
          <div key={x.id} className="min-w-0 rounded-xl border border-white/[0.08] p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold text-white">{x.name}</p>
                <p className="text-xs text-white/50">{x.company_id}{x.department ? `, ${x.department}` : ""} · custodian {x.custodian?.name}</p>
              </div>
              {x.low && <Badge tone="amber">replenish</Badge>}
            </div>
            <p className="mt-3 text-3xl font-bold tabular-nums text-white">{money(x.balance_minor, x.currency)}</p>
            <p className="text-sm text-white/60">on hand of a {money(x.float_minor, x.currency)} float</p>
            {x.last_count && <p className="mt-1 text-xs text-white/45">Last count {x.last_count.on}: {x.last_count.variance_minor ? `variance ${money(x.last_count.variance_minor, x.currency)}` : "balanced"}</p>}
            <ul className="mt-3 space-y-1 text-xs text-white/60">
              {(x.movements || []).slice(-4).reverse().map((m, i) => (
                <li key={i} className="flex justify-between gap-2"><span className="min-w-0 truncate">{m.on} · {m.kind.replace(/_/g, " ")} {m.ref?.startsWith("rpl") ? "" : m.ref}</span>
                  <span className={`shrink-0 tabular-nums ${m.amount_minor < 0 ? "text-white/70" : "text-emerald-300"}`}>{money(m.amount_minor, x.currency)}</span></li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap gap-2">
              {finance && <Button variant="ghost" onClick={() => { setF({ amount: fromMinor(x.float_minor - x.balance_minor) }); setDlg({ kind: "replenish", fund: x }); }}>Replenish</Button>}
              {/* only the fund's custodian or Finance may count it (the API refuses anyone else) */}
              {(finance || x.custodian?.id === user?.id) && can("expenses", "edit") && (
                <Button variant="ghost" onClick={() => { setF({ amount: fromMinor(x.balance_minor) }); setDlg({ kind: "count", fund: x }); }}>Count cash</Button>
              )}
            </div>
          </div>
        ))}
      </div>
      {/* P21 H2: a replenishment draws cash from the bank into the fund, so it is slid */}
      <FormDialog open={!!dlg} onOpenChange={() => setDlg(null)} busy={busy === "f"} onSubmit={submit}
        slide={dlg?.kind === "replenish"} submitLabel={dlg?.kind === "replenish" ? "Replenish" : undefined}
        title={dlg?.kind === "new" ? "Open a petty cash fund" : dlg?.kind === "count" ? `Count ${dlg?.fund?.name}` : `Replenish ${dlg?.fund?.name}`}
        description={dlg?.kind === "count" ? "Count the cash on hand. A difference from the book balance is sent to the finance manager." : dlg?.kind === "replenish" ? "Tops the fund up from the bank and posts the journal." : "The float is drawn from the bank."}>
        {dlg?.kind === "new" && <>
          <Input label="Name" required value={f.name || ""} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Company" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })} options={allCos} />
            <Input label="Department" value={f.department || ""} onChange={(e) => setF({ ...f, department: e.target.value })} />
          </div>
          <SearchPicker label="Custodian" value={f.custodian} selectedLabel={f.custodianName} placeholder="Search staff by name, email or department"
            emptyText="No matching staff." getSub={(p) => [p.email, p.department].filter(Boolean).join(" · ")}
            load={(q) => api.get("/expenses/people", { params: { q: q || undefined, company_id: f.company_id } }).then((r) => r.data.items)}
            onChange={(p) => setF({ ...f, custodian: p.id, custodianName: p.name })} />
        </>}
        <Input label={dlg?.kind === "count" ? "Cash counted" : "Amount"} required inputMode="decimal" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} />
        {dlg?.kind === "count" && <Input label="Note" value={f.note || ""} onChange={(e) => setF({ ...f, note: e.target.value })} />}
      </FormDialog>
    </Card>
  );
}

export default function Advances() {
  const { finance, user } = useRoles();
  const mine = useApi("/expenses/advances", { scope: "mine" });
  const release = useApi(finance ? "/expenses/advances" : null, { status: "approved" });
  const [run, busy] = useAction();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({});
  const companies = (user?.company_ids || []).filter((c) => c !== "*");
  const submit = async () => {
    if (await run("req", () => api.post("/expenses/advances", { company_id: f.company_id, purpose: f.purpose, amount_minor: toMinor(f.amount), needed_on: f.needed_on }), "Advance requested")) {
      setOpen(false); mine.reload();
    }
  };
  return (
    <>
      <PageHeader title="Advances and petty cash" sub="Request cash before a trip, then liquidate it with receipts by month end. The hard cutoff is the 3rd of the next month."
        actions={<Button disabled={mine.data?.blocked} onClick={() => { setF({ company_id: companies[0] || "JBE-PH", needed_on: today() }); setOpen(true); }}>Request advance</Button>} />
      {mine.data?.blocked && <div className="mb-4"><Alert kind="warning">You have an overdue cash advance. Liquidate it before requesting a new one.</Alert></div>}
      {finance && release.data?.items?.length > 0 && (
        <Card title={`Approved, waiting to be released (${release.data.items.length})`} className="mb-5">
          <ul className="-mx-2 divide-y divide-white/[0.05]">{release.data.items.map((a) => <AdvanceRow key={a.id} a={a} showWho />)}</ul>
        </Card>
      )}
      <Card title="My cash advances">
        {mine.data?.items?.length ? <ul className="-mx-2 divide-y divide-white/[0.05]">{mine.data.items.map((a) => <AdvanceRow key={a.id} a={a} />)}</ul>
          : (mine.data ? <p className="text-sm text-white/50">No cash advances.</p> : <SkeletonRows rows={3} />)}
      </Card>
      <Funds />
      <FormDialog open={open} onOpenChange={setOpen} title="Request a cash advance" busy={busy === "req"} onSubmit={submit} submitLabel="Send for approval"
        description="Liquidate it with receipts by the end of the month it is released.">
        {companies.length > 1 && <Select label="Company" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })} options={companies} />}
        <TextArea label="Purpose" rows={2} required value={f.purpose || ""} onChange={(e) => setF({ ...f, purpose: e.target.value })} />
        <div className="grid grid-cols-2 gap-3">
          <Input label="Amount" required inputMode="decimal" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Needed on" type="date" value={f.needed_on || ""} onChange={(e) => setF({ ...f, needed_on: e.target.value })} />
        </div>
      </FormDialog>
    </>
  );
}

export function AdvanceDetail() {
  const { id } = useParams();
  const { finance } = useRoles();
  const { user } = useAuth();
  const { data: a, error, reload } = useApi(`/expenses/advances/${id}`);
  const { data: funds } = useApi(a && finance && a.status === "approved" ? "/expenses/funds/options" : null, { company_id: a?.company_id });
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const [dlg, setDlg] = useState(null);
  const [f, setF] = useState({});
  if (error) return <LoadError error={error} to="/expenses/advances" back="Advances" />;
  if (!a) return null;
  const t = a.totals || {};
  const submit = async () => {
    const call = dlg === "release"
      ? () => api.post(`/expenses/advances/${id}/release`, { source: f.source, fund_id: f.source === "petty_cash" ? f.fund_id : null })
      : () => api.post(`/expenses/advances/${id}/return`, { amount_minor: toMinor(f.amount), reference: f.reference });
    if (await run("d", call, dlg === "release" ? "Released and posted" : "Return recorded and posted")) { setDlg(null); reload(); }
  };
  const open = ["released", "liquidating", "overdue"].includes(a.status);
  return (
    <>
      <Link to="/expenses/advances" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Advances</Link>
      <PageHeader title={<>Cash advance <span className="whitespace-nowrap">{a.number}</span></>} sub={`${a.employee?.name}${a.department ? `, ${a.department}` : ""} · ${a.company_id}`}
        actions={<>
          {finance && a.status === "approved" && <Button onClick={() => { setF({ source: "bank" }); setDlg("release"); }}>Release cash</Button>}
          {["requested", "approved"].includes(a.status) && (finance || a.employee?.id === user?.id) && <Button variant="ghost" data-testid="withdraw-advance" busy={busy === "wd"}
            onClick={() => ask({ title: "Withdraw this advance?", text: "Nothing has been paid. It leaves the approvers' and Finance's queues.", action: "Withdraw", keep: "Keep it" },
              async () => { if (await run("wd", () => api.post(`/expenses/advances/${id}/withdraw`, {}), "Advance withdrawn")) reload(); })}>Withdraw</Button>}
          {finance && open && t.available_minor > 0 && <Button variant="ghost" onClick={() => { setF({ amount: fromMinor(t.available_minor) }); setDlg("return"); }}>Record cash returned</Button>}
          <DecideButtons approval={a.approval} onDone={reload} />
        </>} />
      {a.status === "overdue" && <div className="mb-4"><Alert kind="warning">Past the {a.cutoff_on} cutoff. New advances are blocked{a.deduction ? ` and ${money(a.deduction.amount_minor, a.currency)} is queued as a payroll deduction (${a.deduction.status})` : ""}.</Alert></div>}
      <section className="card mb-5 p-6">
        <div className="grid grid-cols-2 gap-6 sm:grid-cols-4">
          <Figure value={money(a.amount_minor, a.currency)} name="Advanced" />
          <Figure value={money(t.spent_minor, a.currency)} name="Liquidated with receipts" />
          <Figure value={money(t.returned_minor + t.deducted_minor, a.currency)} name="Returned or deducted" />
          <Figure value={money(t.outstanding_minor, a.currency)} name="Still to liquidate" tone={a.status === "overdue" ? "red" : t.outstanding_minor ? "amber" : undefined} />
        </div>
        <div className="mt-6"><KeyVals items={[["Status", <Status value={a.status} />], ["Purpose", a.purpose], ["Needed on", fmtDay(a.needed_on)],
          a.released_on && ["Released", `${a.released_on} from ${a.source === "petty_cash" ? "petty cash" : "the bank"}`], a.due_on && ["Liquidate by", a.due_on], a.cutoff_on && ["Hard cutoff", a.cutoff_on]]} /></div>
      </section>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Receipts against this advance">
          {a.claims?.length ? (
            <ul className="space-y-2 text-sm">{a.claims.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3">
                <Link className="min-w-0 truncate text-jb-soft hover:underline" to={`/expenses/claims/${c.id}`}>{c.number} · {c.merchant}</Link>
                <span className="flex shrink-0 items-center gap-2"><span className="tabular-nums">{money(c.amount_minor, c.currency)}</span><Status value={c.status} /></span>
              </li>))}</ul>
          ) : <p className="text-sm text-white/50">No receipts yet. File a claim and choose this advance under "Paid with".</p>}
          {(a.returns || []).length > 0 && <p className="mt-3 text-xs text-white/50">Cash returned: {a.returns.map((r) => `${r.on} ${money(r.amount_minor, a.currency)}`).join(", ")}</p>}
        </Card>
        <ApprovalChain approval={a.approval} />
      </div>
      {confirmUi}
      {/* P21 H2: releasing the cash is a payout (from the bank or a petty cash fund), so it is slid */}
      <FormDialog open={!!dlg} onOpenChange={() => setDlg(null)} busy={busy === "d"} onSubmit={submit} slide={dlg === "release"}
        title={dlg === "release" ? "Release cash advance" : "Record cash returned"} submitLabel={dlg === "release" ? "Release" : "Record"}
        description={dlg === "release" ? "Posts Dr employee advances, Cr bank or petty cash." : "Unspent cash handed back. Posts Dr bank or petty cash, Cr employee advances."}>
        {dlg === "release" ? <>
          <Select label="Paid from" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} options={[{ value: "bank", label: "Bank" }, { value: "petty_cash", label: "Petty cash fund" }]} />
          {f.source === "petty_cash" && <Select label="Fund" value={f.fund_id || ""} onChange={(e) => setF({ ...f, fund_id: e.target.value })}
            options={[{ value: "", label: "Choose" }, ...(funds?.items || []).map((x) => ({ value: x.id, label: `${x.name} (${money(x.balance_minor, x.currency)})` }))]} />}
        </> : <>
          <Input label={`Amount (${a.currency})`} required inputMode="decimal" value={f.amount || ""} onChange={(e) => setF({ ...f, amount: e.target.value })} />
          <Input label="Reference" value={f.reference || ""} onChange={(e) => setF({ ...f, reference: e.target.value })} placeholder="OR number or deposit slip" />
        </>}
      </FormDialog>
    </>
  );
}
