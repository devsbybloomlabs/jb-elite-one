import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Download, Plus, Printer } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import MonthInput from "@/components/ui/MonthInput";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, Status, useAction, LoadError } from "@/components/biz";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import { toast } from "sonner";
import { CompanySelect, Figure, Figures, Payslip, cycleLabel, inputKind, money, thisMonth, todayIso, useCompanyName } from "./common";
import {
  Dialog, DialogContent, DialogDescription, DialogTitle,
} from "@/components/ui/shadcn/dialog";
import { fmtDay } from "../dayText";
import { downloadPayslipCsv, printPayslip } from "./payslipExport";
import MultiStepLoader, { useSteps } from "@/components/ui/motion/MultiStepLoader";
import { companyToday } from "@/lib/format";
import { SkeletonRows } from "@/components/ui/Skeleton";

const PAY_STEPS = ["Reading attendance and leave", "Adding overtime, allowances and claims", "Working out SSS, PhilHealth and Pag-IBIG", "Withholding tax", "Writing the payslips"];

export function PayslipDialog({ path, onClose }) {
  const { data, error } = useApi(path);
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-h-[90vh] overflow-y-auto border-white/10 bg-ink-800 text-white sm:max-w-lg">
        <DialogTitle>Payslip</DialogTitle>
        <DialogDescription className="sr-only">Earnings, deductions and net pay</DialogDescription>
        {error ? <Alert>{error}</Alert> : <Payslip slip={data} />}
        {data && (
          <div className="flex flex-wrap justify-end gap-2 border-t border-white/10 pt-4">
            <Button variant="ghost" onClick={() => downloadPayslipCsv(data)}><Download size={15} /> Download CSV</Button>
            <Button onClick={() => printPayslip(data)}><Printer size={15} /> Print or save as PDF</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function RunDetail({ id }) {
  const { can } = useAuth();
  const { data: r, error, reload } = useApi(`/hr/payroll/runs/${id}`);
  const [run, busy] = useAction();
  const [steps, track] = useSteps();  // the long compute walks through its steps (Multi Step Loader)
  const [slip, setSlip] = useState(null);
  const [paidOn, setPaidOn] = useState(null);
  const [cancelReason, setCancelReason] = useState(null); // HR-03: cancelling asks for a reason first
  const coName = useCompanyName();
  if (error) return <LoadError error={error} to="/hr/payroll" back="Payroll runs" />;
  if (!r) return null;
  const cur = r.currency;
  const t = r.totals;
  const act = async (key, path, msg, body = {}) => {
    const call = () => api.post(`/hr/payroll/runs/${id}/${path}`, body);
    if (await run(key, path === "compute" ? () => track(PAY_STEPS, call, `Computing ${r.number}`) : call, msg)) reload();
  };
  const edit = can("hr", "edit");
  return (
    <>
      <MultiStepLoader {...steps} />
      <Link to="/hr/payroll" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Payroll runs</Link>
      <PageHeader title={<><span className="whitespace-nowrap">{r.number}</span> · {fmtDay(r.period)}</>} sub={`${coName(r.company_id)} · ${cycleLabel(r)} (${fmtDay(r.start)} to ${fmtDay(r.end)}) · pay date ${fmtDay(r.pay_date)}${r.kind === "partial" ? " · selected employees" : ""}`}
        actions={edit && (
          <>
            {["draft", "computed", "rejected"].includes(r.status) && <Button variant={r.status === "draft" ? "primary" : "ghost"} busy={busy === "c"} onClick={() => act("c", "compute", "Computed")}>{r.status === "draft" ? "Compute" : "Recompute"}</Button>}
            {["computed", "rejected"].includes(r.status) && <Button busy={busy === "s"} onClick={() => act("s", "submit", "Sent for approval")}>Submit for approval</Button>}
            {r.status === "approved" && <Button info="Mark paid" onClick={() => setPaidOn(todayIso())}>Mark paid</Button>}
            {!["approved", "paid", "cancelled"].includes(r.status) && <Button variant="danger" busy={busy === "x"} onClick={() => setCancelReason("")}>Cancel run</Button>}
          </>
        )} />
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        <Status value={r.status} />
        {r.approval_id && <Link to={`/approvals/${r.approval_id}`} className="text-jb-soft hover:underline">Approval</Link>}
        {r.rejected_comment && <span className="text-red-300">Rejected: {r.rejected_comment}</span>}
        {r.status === "cancelled" && r.cancel_reason && <span className="text-white/60">Cancelled: {r.cancel_reason}</span>}
      </div>
      {r.warnings?.length > 0 && (
        <div className="mb-4"><Alert kind="info">{r.warnings.join(" · ")}
          {/* FIN-23: say which inputs, not just how many */}
          {r.warnings.some((w) => w.includes("no employee record")) && <> <Link to="/hr/payroll?held=1" className="font-semibold text-jb-soft hover:underline">See which inputs</Link></>}
        </Alert></div>
      )}
      <Figures label="Run totals">
        {/* FIN-32: exact amounts, the same as the payslip table below */}
        <Figure label="Net pay" value={money(t.net_minor, cur)} tone="blue" note={`${r.employee_count} ${r.employee_count === 1 ? "employee" : "employees"}`} />
        <Figure label="Gross pay" value={money(t.gross_minor, cur)} note="Basic, allowances, overtime" />
        <Figure label="Commissions and reimbursements" value={money(t.commission_minor + t.reimbursement_minor, cur)} note={`${r.inputs.length} queued ${r.inputs.length === 1 ? "input" : "inputs"}`} />
        <Figure label="Statutory and tax" value={money(t.employee_contrib_minor + t.employer_contrib_minor + t.withholding_minor, cur)} note="Employee + employer + withholding" />
      </Figures>
      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="lg:col-span-2">
          <DataTable rows={r.payslips} empty={r.status === "draft" ? "Compute the run to create payslips." : "No payslips."} onRowClick={(s) => setSlip(s.id)}
            exportDataset="payslips"
            columns={[
              { key: "name", label: "Employee", render: (s) => <><span className="text-white">{s.employee.name}</span><span className="block text-xs text-white/45">{s.department}</span></> },
              { key: "gross", label: "Gross", className: "whitespace-nowrap text-right tabular-nums", render: (s) => money(s.gross_minor, cur) },
              { key: "extra", label: "Comm. + reimb.", className: "whitespace-nowrap text-right tabular-nums", render: (s) => money(s.commission_minor + s.reimbursement_minor, cur) },
              { key: "ded", label: "Deductions", className: "whitespace-nowrap text-right tabular-nums", render: (s) => money(s.employee_contrib_minor + s.withholding_minor + s.other_deductions_minor + s.advance_deductions_minor, cur) },
              { key: "net", label: "Net", className: "whitespace-nowrap text-right tabular-nums", render: (s) => <span className={s.net_minor < 0 ? "text-red-300" : "text-white"}>{money(s.net_minor, cur)}</span> },
            ]} />
        </div>
        <div className="space-y-5">
          <Card title="Payroll inputs in this run">
            {r.inputs.length ? (
              <ul className="space-y-2 text-sm">
                {r.inputs.map((i) => (
                  <li key={i.id} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0"><span className="text-white">{i.employee.name}</span><span className="block truncate text-xs text-white/50">{inputKind(i.kind)} · {i.label}</span></span>
                    <span className="shrink-0 tabular-nums">{money(i.amount_minor, i.currency)}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-white/50">No reimbursements, commissions or advance deductions queued.</p>}
          </Card>
          <Card title="General ledger">
            <p className={`mb-2 text-sm ${r.balance.balanced ? "text-emerald-300" : "text-red-300"}`}>
              {r.balance.balanced ? "Totals balance" : "Totals do not balance"}: debits {money(r.balance.debit_minor, cur)}
            </p>
            {r.journals.length ? (
              <ul className="space-y-1 text-sm">
                {r.journals.map((j) => <li key={j.id} className="flex justify-between gap-3"><span className="min-w-0 truncate">{j.number} · {j.memo}</span><span className="shrink-0 tabular-nums">{money(j.debit_minor, cur)}</span></li>)}
              </ul>
            ) : <p className="text-sm text-white/50">Posted automatically when the run is approved, and again when it is paid.</p>}
          </Card>
          {r.by_department && Object.keys(r.by_department).length > 0 && (
            <Card title="By department">
              <KeyVals narrow items={Object.entries(r.by_department).map(([d, v]) => [d, money(v.gross_minor, cur)])} />
            </Card>
          )}
        </div>
      </div>
      {slip && <PayslipDialog path={`/hr/payslips/${slip}`} onClose={() => setSlip(null)} />}
      {cancelReason !== null && (
        <FormDialog open onOpenChange={() => setCancelReason(null)} title={`Cancel ${r.number}?`} busy={busy === "x"} submitLabel="Cancel run" cancelLabel="Keep run"
          description="The payslips are voided and the run's payroll inputs go back to the queue. This can't be undone."
          onSubmit={async () => { if (await run("x", () => api.post(`/hr/payroll/runs/${id}/cancel`, { reason: cancelReason.trim() }), "Cancelled; its inputs are back in the queue")) { setCancelReason(null); reload(); } }}>
          <Input label="Reason" required minLength={3} value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="e.g. Wrong cut-off dates" />
        </FormDialog>
      )}
      {paidOn && (
        <FormDialog open slide onOpenChange={() => setPaidOn(null)} title="Mark payroll paid" busy={busy === "p"} submitLabel="Mark paid"
          description="Posts the payment (salaries payable against the bank) and marks queued reimbursements and commissions paid."
          onSubmit={async () => { if (await run("p", () => api.post(`/hr/payroll/runs/${id}/paid`, { paid_on: paidOn }), "Marked paid")) { setPaidOn(null); reload(); } }}>
          <Input label="Paid on" type="date" value={paidOn} onChange={(e) => setPaidOn(e.target.value)} />
        </FormDialog>
      )}
    </>
  );
}

/** Off-cycle runs: pick the employees to include (the API takes employee_ids). */
function EmployeePicker({ companyId, value, onChange }) {
  const [q, setQ] = useState("");
  const [needle, setNeedle] = useState("");
  useEffect(() => { const t = setTimeout(() => setNeedle(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  // searched on the server: the employee list is too long to load whole
  const { data } = useApi("/hr/employees", { company_id: companyId, status: "active", q: needle || undefined, limit: 200 });
  const shown = data?.items || [];
  const toggle = (id, on) => onChange(on ? [...value, id] : value.filter((x) => x !== id));
  return (
    <div className="space-y-2">
      <Input label="Find employees" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, number or department" />
      <ul role="group" aria-label="Employees for this run" className="max-h-56 space-y-1 overflow-y-auto rounded-xl border border-white/10 p-2 text-sm">
        {shown.map((e) => (
          <li key={e.id}>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 hover:bg-white/[0.04]">
              <Checkbox checked={value.includes(e.id)} onCheckedChange={(v) => toggle(e.id, !!v)} aria-label={e.name} />
              <span className="min-w-0 truncate text-white">{e.name}</span>
              <span className="ml-auto shrink-0 text-xs text-white/45">{e.employee_no} · {e.department}</span>
            </label>
          </li>
        ))}
        {!data && <li className="px-2 py-1"><SkeletonRows rows={3} label="Loading employees" /></li>}
        {data && !shown.length && <li className="px-2 py-1 text-white/50">No active employees match.</li>}
      </ul>
      <p className="text-xs text-white/50">{value.length} selected</p>
    </div>
  );
}

// FIN-33: the company's pay set-up as a sentence
const FREQ = { semi_monthly: "Semi-monthly", monthly: "Monthly", weekly: "Weekly", bi_weekly: "Every two weeks" };
const payBasis = (c) => `${FREQ[c.frequency] || c.frequency} pay, ${c.working_days_per_month} working days a month. Statutory: ${c.statutory.contributions.map((x) => x.label).join(", ")}, and ${c.statutory.withholding.label}.`;

export default function Payroll() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const coName = useCompanyName();
  const [company, setCompany] = useState("");
  const { data, loading, error } = useApi(id ? null : "/hr/payroll/runs", { company_id: company || undefined });
  const pending = useApi(id ? null : "/hr/payroll/inputs", { company_id: company || undefined, status: "pending" });
  const [run, busy] = useAction();
  const [steps, track] = useSteps();
  const [f, setF] = useState(null);
  const [sp] = useSearchParams();
  const showQueued = sp.get("held") === "1";
  const cfg = useApi(f?.company_id ? `/hr/payroll/config/${f.company_id}` : null);
  if (id) return <RunDetail id={id} />;
  const semi = cfg.data?.frequency === "semi_monthly";
  const create = async () => {
    const body = { company_id: f.company_id, period: f.period, cycle: semi ? Number(f.cycle || 1) : 0 };
    if (f.offCycle) {
      if (!f.employee_ids.length) { toast.error("Choose at least one employee for an off-cycle run"); return; }
      body.employee_ids = f.employee_ids;
    }
    // compute at once: a freshly created run with PHP 0 and no payslips looks broken (Recompute stays on the run)
    const r = await run("n", () => track(["Creating the run", ...PAY_STEPS], async () => {
      const made = await api.post("/hr/payroll/runs", body);
      try { await api.post(`/hr/payroll/runs/${made.data.id}/compute`, {}); } catch (e) { toast.error(`Run created but not computed yet: ${errorText(e)}`); }
      return made;
    }, "New payroll run"), "Run created and computed");
    if (r) nav(`/hr/payroll/${r.data.id}`);
  };
  const queued = pending.data?.items || [];
  const held = queued.filter((i) => i.held).length;
  return (
    <>
      <MultiStepLoader {...steps} />
      <PageHeader title="Payroll" sub="Runs per company and period: attendance, leave, overtime, reimbursements and commissions, then approval and the ledger."
        actions={can("hr", "create") && <Button onClick={() => setF({ company_id: company || "JBE-PH", period: thisMonth(), cycle: Number(companyToday().slice(8)) > 15 ? "2" : "1", offCycle: false, employee_ids: [] })}><Plus size={15} /> New payroll run</Button>} />
      <div className="mb-4"><CompanySelect all value={company} onChange={setCompany} /></div>
      {queued.length > 0 && (
        <div className="mb-4" id="queued-inputs">
          {/* FIN-23: the banner is a link to the list (also opened by ?held=1 from the Overview and a run's warning) */}
          <p className="text-sm text-white/70">{queued.length} payroll {queued.length === 1 ? "input" : "inputs"} waiting for the next run
            ({[...new Set(queued.map((i) => inputKind(i.kind).toLowerCase()))].join(", ")}).
            {held > 0 && <span className="text-amber-300 light:text-amber-700"> {held} held back: no run can pay {held === 1 ? "it" : "them"} until the employee record is fixed.</span>}{" "}
            <Link to={showQueued ? "/hr/payroll" : "/hr/payroll?held=1"} replace className="inline-flex min-h-11 items-center font-semibold text-jb-soft hover:underline sm:min-h-0" aria-expanded={showQueued}>{showQueued ? "Hide the list" : "See which"}</Link></p>
          {showQueued && (
            <div className="mt-2">
              <DataTable rows={queued} empty="Nothing queued."
                columns={[
                  { key: "who", label: "Employee", render: (i) => (i.employee_record_id
                    ? <Link to={`/hr/employees/${i.employee_record_id}`} onClick={(e) => e.stopPropagation()} className="text-jb-soft hover:underline">{i.employee?.name || "Employee"}</Link>
                    : <>{i.employee?.name || "-"}{can("hr", "create") && <Link to="/hr/employees" className="block text-xs text-jb-soft hover:underline">Add or link a record</Link>}</>) },
                  { key: "kind", label: "Kind", render: (i) => inputKind(i.kind) },
                  { key: "label", label: "What", render: (i) => i.label },
                  { key: "amount", label: "Amount", className: "whitespace-nowrap text-right tabular-nums", render: (i) => money(i.amount_minor, i.currency) },
                  { key: "why", label: "Why it is held", render: (i) => <span className={i.held ? "text-amber-300 light:text-amber-700" : "text-white/70"}>{i.held_reason}</span> },
                ]} />
            </div>
          )}
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} exportDataset="payroll_runs" onRowClick={(r) => nav(`/hr/payroll/${r.id}`)} empty="No payroll runs yet."
        columns={[
          { key: "number", label: "Run", className: "whitespace-nowrap", render: (r) => <><span className="text-white">{r.number}</span><span className="block text-xs text-white/45">{coName(r.company_id)}</span></> },
          { key: "period", label: "Period", className: "whitespace-nowrap", render: (r) => <>{fmtDay(r.period)}<span className="block text-xs text-white/45">{cycleLabel(r)}</span></> },
          { key: "employee_count", label: "People", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "gross", label: "Gross", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.totals.gross_minor, r.currency) },
          // FIN-16: reimbursements and commissions are paid on top of gross, so net can be more than gross
          { key: "added", label: "Commissions and reimbursements", className: "whitespace-nowrap text-right tabular-nums",
            render: (r) => money((r.totals.commission_minor || 0) + (r.totals.reimbursement_minor || 0), r.currency) },
          { key: "net", label: "Net", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.totals.net_minor, r.currency) },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="New payroll run" busy={busy === "n"} onSubmit={create} submitLabel="Create"
          description={f.offCycle ? "Covers only the employees you choose (off-cycle or a new hire); none of them may already be in a run for this cycle."
            : "Covers every active employee of the company who is not already in a run for this cycle."}>
          <CompanySelect value={f.company_id} onChange={(v) => setF({ ...f, company_id: v, employee_ids: [] })} className="" />
          <div className="grid gap-3 sm:grid-cols-2">
            <MonthInput label="Period" required value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })} />
            {semi && <Select label="Cycle" value={f.cycle} onChange={(e) => setF({ ...f, cycle: e.target.value })}
              options={[{ value: "1", label: "1st to 15th" }, { value: "2", label: "16th to end of month" }]} />}
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={f.offCycle} onCheckedChange={(v) => setF({ ...f, offCycle: !!v })} /> Off-cycle: choose employees
          </label>
          {f.offCycle && <EmployeePicker companyId={f.company_id} value={f.employee_ids} onChange={(ids) => setF({ ...f, employee_ids: ids })} />}
          {cfg.data && <p className="text-xs text-white/50">{payBasis(cfg.data)}</p>}
        </FormDialog>
      )}
    </>
  );
}
