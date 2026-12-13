import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import LinkedFilter from "@/components/ui/LinkedFilter";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtCalendar, fmtDateTime, localMonth } from "@/lib/format";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, Status, TextArea, label as human, toMinor, useAction, useConfirm } from "@/components/biz";
import { cn } from "@/lib/utils";
import { Figure, Loading, lastMonth, money, pct } from "./common";
import { fmtDay } from "../dayText";
import { useCompanyName } from "../hr/common";

// FIN-27: the rates stay placeholders until the client confirms them, but people see it in plain words
const TBC_LONG = "Rates to be confirmed by JB Elite";
const sentence = (s) => { const t = human(s || ""); return t ? t[0].toUpperCase() + t.slice(1) : ""; };

function monthOptions() {
  return Array.from({ length: 12 }, (_, i) => {
    const v = localMonth(i);
    return { value: v, label: fmtCalendar(`${v}-01`, { month: "long", year: "numeric" }) };
  });
}

function NewRun({ open, onOpenChange, onDone }) {
  const { data: meta } = useApi(open ? "/kpi/meta" : null);
  const [form, setForm] = useState({ company_id: "", period: lastMonth() });
  const [run, busy] = useAction();
  const cos = meta?.companies || [];
  const company = form.company_id || cos[0]?.id || "";
  const save = async () => {
    const r = await run("n", () => api.post("/kpi/commissions/runs", { ...form, company_id: company }), "Commission run computed");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New commission run" busy={busy === "n"} onSubmit={save} submitLabel="Compute"
      description="Takes every worked and windfall deal of the month that no other run has commissioned, and applies the commission rules.">
      <Select label="Company" value={company} onChange={(e) => setForm({ ...form, company_id: e.target.value })}
        options={cos.map((c) => ({ value: c.id, label: `${c.name} (${c.currency})` }))} />
      <Select label="Month" value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} options={monthOptions()} />
    </FormDialog>
  );
}

/** KPI-04 commission runs per company and month. */
export default function Commissions() {
  const nav = useNavigate();
  const { can } = useAuth();
  const coName = useCompanyName();
  // Command Deck's commission figures link here with ?status= (several, comma separated), ?period_from=, ?period_to=
  // and ?company_id= (P21 D)
  const [sp, setSp] = useSearchParams();
  const [status, setStatus] = useState(sp.get("status") || "");
  const [company, setCompany] = useState(sp.get("company_id") || "");
  const pFrom = sp.get("period_from") || "", pTo = sp.get("period_to") || "";
  const { data: meta } = useApi("/kpi/meta");
  const [creating, setCreating] = useState(false);
  const { data, error, loading } = useApi("/kpi/commissions/runs", { company_id: company || undefined, status: status || undefined,
    period_from: pFrom || undefined, period_to: pTo || undefined });
  const linked = sp.toString() ? [status && status.split(",").map((s) => human(s)).join(", "), (pFrom || pTo) && (pFrom === pTo ? fmtDay(pFrom) : `${fmtDay(pFrom)} to ${fmtDay(pTo)}`), company && coName(company)] : [];
  const { data: pol } = useApi("/kpi/commissions/policy");
  return (
    <>
      <PageHeader title="Commission runs" sub="One run per company per month. Approved runs post to the ledger and go to the next payroll."
        actions={can("kpi", "create") && <Button onClick={() => setCreating(true)}><Plus size={15} /> New run</Button>} />
      {pol && (
        <section className="card mb-5 flex flex-wrap items-center gap-x-8 gap-y-3 p-5 text-sm">
          <div><p className="text-2xl font-bold tabular-nums text-jb-soft">{pol.rate_pct}%</p><p className="text-white/60">Standard rate (worked deals)</p></div>
          <div><p className="text-2xl font-bold tabular-nums">{+(pol.rate_pct * pol.windfall_multiplier).toFixed(4)}%</p><p className="text-white/60">Windfall rate ({pol.rate_pct}% x {pol.windfall_multiplier})</p></div>
          <div><p className="text-2xl font-bold">{pol.basis === "collected" ? "When collected" : "On PO value"}</p><p className="text-white/60">Basis</p></div>
          {pol.accelerator?.enabled && <div><p className="text-2xl font-bold tabular-nums">x{pol.accelerator.multiplier}</p><p className="text-white/60">Worked, at {pol.accelerator.threshold_pct}% of target</p></div>}
          {pol.placeholder && <Badge tone="amber">{TBC_LONG}</Badge>}
        </section>
      )}
      <div className="mb-4 grid grid-cols-2 gap-3 sm:flex sm:flex-wrap sm:items-end">
        {meta?.companies?.length > 1 && (
          <Select label="Company" className="sm:w-56" value={company} onChange={(e) => setCompany(e.target.value)}
            options={[{ value: "", label: "All companies" }, ...meta.companies.map((c) => ({ value: c.id, label: c.name }))]} />
        )}
        <Select label="Status" className="sm:w-48" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "All" }, { value: "approved,in_payroll,paid", label: "Earned" }, { value: "draft,submitted", label: "Waiting for approval" },
            ...["draft", "submitted", "approved", "in_payroll", "paid", "rejected", "cancelled"].map((s) => ({ value: s, label: human(s) }))]} />
      </div>
      <LinkedFilter parts={linked} count={data?.items?.length} noun="run" onClear={() => { setSp({}, { replace: true }); setStatus(""); setCompany(""); }} />
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} exportDataset={can("kpi", "export") ? "commission_runs" : undefined} onRowClick={(r) => nav(`/kpi/commissions/${r.id}`)}
        empty="No commission runs yet."
        columns={[
          { key: "number", label: "Run", render: (r) => <span className="font-medium text-white">{r.number}{r.supplementary ? <span className="ml-1 text-xs text-white/45">supplementary</span> : null}</span> },
          { key: "company_id", label: "Company", render: (r) => coName(r.company_id) },
          { key: "period", label: "Month", className: "whitespace-nowrap", render: (r) => fmtDay(r.period) },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "deals", label: "Deals", className: "text-right" },
          { key: "reps", label: "Reps", className: "text-right" },
          { key: "total", label: "Commission", className: "text-right", render: (r) => money(r.total_minor, r.currency) },
        ]} />
      <NewRun open={creating} onOpenChange={setCreating} onDone={(r) => nav(`/kpi/commissions/${r.id}`)} />
    </>
  );
}

function Adjust({ run, open, onOpenChange, onDone }) {
  const { data: people } = useApi(open ? "/kpi/people" : null, { company_id: run.company_id, period: run.period });
  const [form, setForm] = useState({ user_id: "", amount: "", reason: "" });
  const [go, busy] = useAction();
  const save = async () => {
    const r = await go("a", () => api.post(`/kpi/commissions/runs/${run.id}/adjustments`,
      { user_id: form.user_id, amount_minor: toMinor(form.amount), reason: form.reason }), "Adjustment added");
    if (r) { onOpenChange(false); setForm({ user_id: "", amount: "", reason: "" }); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Manual adjustment" busy={busy === "a"} onSubmit={save} submitLabel="Add"
      description="An incentive or correction on top of the computed commission. Use a negative amount to take some off. Every adjustment is audited.">
      <Select label="Person" value={form.user_id} onChange={(e) => setForm({ ...form, user_id: e.target.value })} placeholder="Choose person"
        options={(people?.items || []).map((p) => ({ value: p.id, label: `${p.name} (${p.department})` }))} />
      <Input label={`Amount (${run.currency})`} inputMode="decimal" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="e.g. 5000 or -1200" />
      <TextArea label="Reason" rows={3} required minLength={5} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
    </FormDialog>
  );
}

function RepLine({ ln, run, canEdit, onRemove, busy }) {
  const cur = run.currency;
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to={`/kpi/people/${ln.employee.id}`} className="text-lg font-semibold text-white hover:underline">{ln.employee.name}</Link>
          <p className="text-sm text-white/55">{ln.department} · {ln.deals.length} deals · attainment {ln.attainment_pct == null ? "n/a" : pct(ln.attainment_pct)}{ln.accelerated ? " · accelerator applied" : ""}</p>
        </div>
        <p className="text-2xl font-bold tabular-nums">{money(ln.amount_minor, cur)}</p>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><dt className="text-white/50">Worked</dt><dd className="tabular-nums text-emerald-300">{money(ln.worked_minor, cur)}</dd><dd className="text-xs text-white/40">on {money(ln.worked_base_minor, cur)}</dd></div>
        <div><dt className="text-white/50">Windfall</dt><dd className="tabular-nums text-amber-300">{money(ln.windfall_minor, cur)}</dd><dd className="text-xs text-white/40">on {money(ln.windfall_base_minor, cur)}</dd></div>
        <div><dt className="text-white/50">Accelerator</dt><dd className="tabular-nums">{money(ln.accelerator_minor, cur)}</dd></div>
        <div><dt className="text-white/50">Adjustments</dt><dd className="tabular-nums">{money(ln.adjustments_minor, cur)}</dd></div>
      </dl>
      {ln.adjustments.length > 0 && (
        <ul className="mt-3 space-y-1.5 text-sm">
          {ln.adjustments.map((a) => (
            <li key={a.id} className="flex items-start justify-between gap-3 rounded-lg bg-white/[0.03] px-3 py-2">
              <span className="min-w-0"><span className="text-white/85">{a.reason}</span><span className="block text-xs text-white/45">{a.by?.name} · {fmtDateTime(a.at)}</span></span>
              <span className="flex shrink-0 items-center gap-2 tabular-nums">{money(a.amount_minor, cur)}
                {canEdit && <Button variant="ghost" aria-label="Remove adjustment" busy={busy === a.id} onClick={() => onRemove(a)} className="px-2 py-1"><Trash2 size={13} /></Button>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {ln.deals.length > 0 && (
        <details className="mt-4 group" open={ln.deals.length <= 8}>
          <summary className="cursor-pointer text-sm font-semibold text-jb-soft">Deal breakdown</summary>
          <ul className="mt-2 divide-y divide-white/[0.05]">
            {ln.deals.map((d) => (
              <li key={d.so_id} className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 py-2.5 text-sm sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.2fr)_auto]">
                <span className="min-w-0 break-words"><span className="whitespace-nowrap font-medium text-white">{d.number}</span> <span className="text-white/50">{d.customer_name}</span></span>
                <span className="text-right font-semibold tabular-nums sm:order-last">{money(d.commission_minor, cur)}</span>
                <span className="flex items-center gap-2 text-white/60"><Status value={d.type} />{d.override && <span className="text-xs text-white/40">type set by hand</span>}<span className="text-xs">PO {fmtDay(d.po_date)}</span></span>
                <span className="text-xs text-white/55 sm:text-sm">{money(d.base_minor, cur)} · {d.treatment}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

export function RunDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const coName = useCompanyName();
  const { data: r, error, reload } = useApi(`/kpi/commissions/runs/${id}`);
  const [go, busy] = useAction();
  const [adjusting, setAdjusting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const canEdit = can("kpi", "edit") && r?.status === "draft";
  const act = async (key, path, msg, body) => { if (await go(key, () => api.post(`/kpi/commissions/runs/${id}/${path}`, body), msg)) reload(); };
  const [confirmUi, ask] = useConfirm();
  const remove = (a) => ask({ title: "Remove this adjustment?", text: "The rep's total goes back to the computed figure.", action: "Remove", hold: true },
    async () => { if (await go(a.id, () => api.delete(`/kpi/commissions/runs/${id}/adjustments/${a.id}`), "Adjustment removed")) reload(); });
  return (
    <>
      {confirmUi}
      <Link to="/kpi/commissions" className="mb-3 inline-flex items-center gap-1.5 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Commission runs</Link>
      <Loading data={r} error={error} />
      {r && (
        <>
          <PageHeader title={`${r.number} · ${fmtDay(r.period)}`} sub={`${coName(r.company_id)}, in ${r.currency}${r.supplementary ? ". Supplementary run: deals the first run of the month did not cover." : ""}`}
            actions={canEdit && r.status === "rejected" ? (
              <Button data-testid="reopen-run" busy={busy === "ro"} onClick={() => act("ro", "reopen", "Reopened as a draft. Fix it and submit again.")}>Edit and resubmit</Button>
            ) : canEdit && (
              <>
                <Button variant="ghost" busy={busy === "rc"} onClick={() => act("rc", "recompute", "Recomputed from the current rules")}>Recompute</Button>
                <Button variant="ghost" onClick={() => setAdjusting(true)}>Add adjustment</Button>
                <Button variant="danger" onClick={() => setCancelling(true)}>Cancel run</Button>
                <Button busy={busy === "sub"} onClick={() => act("sub", "submit", "Sent for approval")}>Submit for approval</Button>
              </>
            )} />
          <section className="card mb-5 p-6">
            <div className="mb-4 flex flex-wrap items-center gap-2"><Status value={r.status} />
              {r.policy?.placeholder && <Badge tone="amber">{TBC_LONG}</Badge>}
              <span className="text-sm text-white/55">{r.policy ? `${r.policy.rate_pct}% standard, windfall x ${r.policy.windfall_multiplier}, ${r.policy.basis === "collected" ? "when collected" : "on PO value"}` : ""}</span>
            </div>
            <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              <Figure label="Commission" value={money(r.total_minor, r.currency)} tone="blue" />
              <Figure label="On worked deals" value={money(r.worked_minor, r.currency)} />
              <Figure label="On windfall deals" value={money(r.windfall_minor, r.currency)} />
              <Figure label="Deals / reps" value={`${r.deals ?? 0} / ${r.reps ?? 0}`} />
            </div>
          </section>
          <div className="mb-5 grid gap-5 lg:grid-cols-3">
            <Card title="Approval">
              {!r.approval && <p className="text-sm text-white/55">{r.status === "draft" ? "Not submitted yet." : "No approval on record."}</p>}
              {r.approval && (
                <ol className="space-y-2 text-sm">
                  {r.approval.steps.map((s, i) => (
                    <li key={i} className="flex items-center justify-between gap-3">
                      <span className="capitalize text-white/80">{human(s.role)}</span>
                      <span className="text-right text-white/60"><Status value={s.status} />{s.decided_by ? <span className="ml-2 text-xs">{s.decided_by.name}</span> : null}</span>
                    </li>
                  ))}
                </ol>
              )}
              {r.approval && <Link to={`/approvals/${r.approval.id}`} className="mt-3 inline-block text-sm text-jb-soft hover:underline">Open in Approvals</Link>}
            </Card>
            <Card title="Books">
              {r.journal ? <p className="text-sm text-white/80">Posted as {r.journal.number} on {fmtDay(r.journal.date)}: Dr Sales commissions, Cr Commissions payable.</p>
                : <p className="text-sm text-white/55">Posts to the ledger when approved.</p>}
            </Card>
            <Card title="Payroll">
              {r.payroll_inputs.length === 0 && <p className="text-sm text-white/55">Goes to the next payroll once approved.</p>}
              <ul className="space-y-1 text-sm">
                {r.payroll_inputs.map((p) => (
                  <li key={p.id} className="flex justify-between gap-3"><span className="min-w-0 truncate text-white/80">{p.employee.name}</span>
                    <span className="shrink-0 tabular-nums text-white/60">{money(p.amount_minor, r.currency)} · {human(p.status)}</span></li>
                ))}
              </ul>
            </Card>
          </div>
          <div className="space-y-4">
            {r.lines.length === 0 && <p className="card p-6 text-sm text-white/55">No worked or windfall deals were left to commission this month.</p>}
            {r.lines.map((ln) => <RepLine key={ln.employee.id} ln={ln} run={r} canEdit={canEdit} onRemove={remove} busy={busy} />)}
          </div>
          {r.events?.length > 0 && (
            <Card title="History" className="mt-5">
              <ul className="space-y-1 text-sm text-white/70">
                {[...r.events].reverse().map((e, i) => (
                  <li key={i} className={cn("flex flex-wrap gap-x-2")}><span className="text-white/45">{fmtDateTime(e.at)}</span><span>{sentence(e.type)}</span>{e.by && <span className="text-white/50">by {e.by}</span>}{e.note && <span className="text-white/50">({e.note})</span>}</li>
                ))}
              </ul>
            </Card>
          )}
          <Adjust run={r} open={adjusting} onOpenChange={setAdjusting} onDone={reload} />
          <FormDialog open={cancelling} onOpenChange={setCancelling} title="Cancel this run?" busy={busy === "c"} submitLabel="Cancel run"
            description="Its deals go back to the pool and can be commissioned in another run."
            onSubmit={async () => { await act("c", "cancel", "Run cancelled", { reason: reason || null }); setCancelling(false); }}>
            <TextArea label="Reason (optional)" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </FormDialog>
        </>
      )}
    </>
  );
}

