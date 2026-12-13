/** P26E: the Manager.io-shaped People Hub screens (payslips, payslip items, expense claims, payroll reports) over the
 * payroll engine and the Expenses API. Manager's structure and flows, the JB Elite look. Payslips are made by approved
 * payroll runs, so these screens read them; nothing here posts to the books. */
import { useState } from "react";
import { Link, Navigate, NavLink, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, usePagedApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import MonthInput from "@/components/ui/MonthInput";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, KeyVals, Status, useAction, LoadError, fromMinor, toMinor } from "@/components/biz";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import TabRow from "@/components/ui/motion/TabRow";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { tabClass } from "@/lib/tabs";
import { cn } from "@/lib/utils";
import { fmtDay } from "../dayText";
import { amt, Panel } from "../finance/kit";
import { CompanySelect, money, thisMonth, useCompanyName } from "./common";

const R = "whitespace-nowrap text-right tabular-nums";
const KIND_TITLE = { earnings: "Payslip earnings items", deduction: "Payslip deduction items", contribution: "Payslip contribution items" };
const KIND_SUB = {
  earnings: "What an employee is paid: basic pay, overtime, allowances, commissions. Every earnings line adds to gross pay.",
  deduction: "What is withheld from gross pay: employee shares of SSS, PhilHealth and Pag-IBIG, withholding tax, advances.",
  contribution: "What the employer pays on top: employer shares of the statutory schemes. They are an employer cost and never change net pay.",
};

/** The five Manager columns for a payslip row. */
const payCols = () => [
  { key: "gross_minor", label: "Gross pay", className: R, render: (s) => amt(s.gross_minor) },
  { key: "deduction_minor", label: "Deduction", className: R, render: (s) => amt(s.deduction_minor, { dash: true }) },
  { key: "net_minor", label: "Net pay", className: R, render: (s) => <span className="text-white">{amt(s.net_minor)}</span> },
  { key: "contribution_minor", label: "Contribution", className: R, render: (s) => amt(s.contribution_minor, { dash: true }) },
];

export function Payslips() {
  const nav = useNavigate();
  const coName = useCompanyName();
  const [company, setCompany] = useState("");
  const [period, setPeriod] = useState("");
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const { data, loading, error, pager } = usePagedApi("/hr/manager/payslips", { company_id: company || undefined, period_from: period || undefined, period_to: period || undefined, q: dq || undefined });
  return (
    <>
      <PageHeader title="Payslips" sub="One payslip per employee per pay run, with gross pay, deductions, net pay and the employer's contributions. They are created when a payroll run is computed and approved."
        actions={<Link to="/hr/payroll"><Button><Plus size={15} /> Go to payroll runs</Button></Link>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <MonthInput label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} />
        <Input label="Search" className="w-56" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Employee or reference" />
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} pager={pager} exportDataset="payslips" onRowClick={(s) => nav(`/hr/payslips/${s.id}`)} empty="No payslips yet. Compute a payroll run to create them."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (s) => fmtDay(s.date) },
          { key: "reference", label: "Reference", className: "whitespace-nowrap" },
          { key: "employee", label: "Employee", render: (s) => <><span className="text-white">{s.employee?.name}</span><span className="block text-xs text-white/45">{coName(s.company_id)}</span></> },
          { key: "description", label: "Description", render: (s) => <span className="text-white/60">{s.description}</span> },
          ...payCols(),
          { key: "status", label: "Status", render: (s) => <Status value={s.status} /> },
        ]} />
    </>
  );
}

/** FLOW3-3: which payslip lines an item covers, picked from the lines that exist (a trailing * is a prefix, like "alw_*"). */
function LineCodePicker({ kind, value, onChange }) {
  const { data } = useApi("/hr/manager/line-codes", { kind });
  const codes = [...new Set([...(data?.items || []).map((c) => c.code), ...value])];
  const label = Object.fromEntries((data?.items || []).map((c) => [c.code, c.label]));
  const toggle = (c) => onChange(value.includes(c) ? value.filter((x) => x !== c) : [...value, c]);
  return (
    <fieldset>
      <legend className="mb-1.5 text-[13px] text-white/60">Matches payslip lines</legend>
      <div className="grid max-h-40 gap-1.5 overflow-y-auto rounded-xl bg-white/[0.04] p-3">
        {codes.map((c) => (
          <label key={c} className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="accent-jb" checked={value.includes(c)} onChange={() => toggle(c)} />
            <span className="text-white">{label[c] || c}</span><span className="text-xs text-white/45">{c}</span>
          </label>
        ))}
        {!codes.length && <p className="text-sm text-white/50">No payslip lines yet. Compute a payroll run first.</p>}
      </div>
      <p className="mt-1 text-xs text-white/50">An item with no lines picked stays at zero: it shows only the lines you map to it.</p>
    </fieldset>
  );
}

const GROUPS = [["earnings", "Earnings"], ["deduction", "Deductions"], ["contribution", "Contributions (employer cost)"]];

export function PayslipForm() {
  const { id } = useParams();
  const { data: s, error } = useApi(`/hr/manager/payslips/${id}`);
  if (error) return <LoadError error={error} to="/hr/payslips" back="Payslips" />;
  if (!s) return <SkeletonRows rows={6} />;
  const cur = s.currency;
  const totals = { earnings: s.gross_minor, deduction: s.deduction_minor, contribution: s.contribution_minor };
  return (
    <>
      <Link to="/hr/payslips" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Payslips</Link>
      <PageHeader title={<>Payslip <span className="whitespace-nowrap">{s.reference}</span></>} sub={`${s.employee?.name} · ${s.department} · ${fmtDay(s.start)} to ${fmtDay(s.end)}`}
        actions={<Link to={`/hr/payroll/${s.run_id}`}><Button variant="ghost">Open the payroll run</Button></Link>} />
      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <div className="space-y-5 lg:col-span-2">
          {GROUPS.map(([k, title]) => (
            <Panel key={k} title={title} aside={<span className="text-[13px] text-white/45">{s.lines[k].length} lines</span>}>
              {s.lines[k].length ? (
                <table className="w-full text-left text-sm">
                  <thead className="text-[13px] text-white/45"><tr><th className="pb-2 font-medium">Item</th><th className="pb-2 font-medium">Description</th><th className="pb-2 font-medium">Account</th><th className={cn("pb-2 font-medium", R)}>Amount</th></tr></thead>
                  <tbody>
                    {s.lines[k].map((ln, i) => (
                      <tr key={ln.code + i} className="align-top">
                        <td className="py-1.5 pr-3 text-white">{ln.item || "Unmapped"}</td>
                        <td className="py-1.5 pr-3 text-white/70">{ln.label}</td>
                        <td className="py-1.5 pr-3 text-white/50">{ln.account || "-"}</td>
                        <td className={cn("py-1.5", R, ln.amount_minor < 0 && "text-red-300")}>{amt(ln.amount_minor)}</td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot><tr><td colSpan={3} className="pt-2 text-right text-white/50">Total</td><td className={cn("pt-2 font-semibold text-white", R)}>{amt(totals[k])}</td></tr></tfoot>
                </table>
              ) : <p className="text-sm text-white/50">None on this payslip.</p>}
            </Panel>
          ))}
        </div>
        <div className="space-y-5">
          <Panel title="Totals">
            <KeyVals narrow items={[["Gross pay", money(s.gross_minor, cur)], ["Deduction", money(s.deduction_minor, cur)], ["Net pay", <b key="n">{money(s.net_minor, cur)}</b>],
              ["Contribution", money(s.contribution_minor, cur)], ["Status", <Status key="st" value={s.status} />]]} />
            <p className="mt-3 text-xs text-white/50">Net pay = gross pay minus deductions. Contributions are paid by the employer and are not part of net pay.</p>
          </Panel>
          <Panel title="Employee"><KeyVals narrow items={[["Name", <Link key="e" className="text-jb-soft hover:underline" to={`/hr/employees/${s.employee_id}`}>{s.employee?.name}</Link>], ["Number", s.employee?.employee_no], ["Pay date", fmtDay(s.date)]]} /></Panel>
        </div>
      </div>
    </>
  );
}

export function PayslipItems() {
  const { kind } = useParams();
  const { can } = useAuth();
  const { data, loading, error, reload } = useApi(KIND_TITLE[kind] ? "/hr/manager/items" : null, { kind });
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  if (!KIND_TITLE[kind]) return <Navigate to="/hr/payslip-items/earnings" replace />;
  const edit = can("hr", "edit");
  const save = async () => {
    const body = { name: f.name, account: f.account || undefined, default_amount_minor: toMinor(f.amount || "0"), match: f.match || [],
      ...(f.id ? { active: f.active ?? true } : {}) };
    const ok = f.id ? await run("s", () => api.patch(`/hr/manager/items/${f.id}`, body), "Saved") : await run("s", () => api.post("/hr/manager/items", { ...body, kind }), "Item added");
    if (ok) { setF(null); reload(); }
  };
  return (
    <>
      <PageHeader title={KIND_TITLE[kind]} sub={KIND_SUB[kind]} actions={edit && <Button onClick={() => setF({ name: "", account: "", amount: "", match: [] })}><Plus size={15} /> New item</Button>} />
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} empty="No items." onRowClick={edit ? (i) => i.system && String(i.id).startsWith("other-") ? null : setF({ id: i.id, name: i.name, account: i.account || "", amount: fromMinor(i.default_amount_minor), system: i.system, match: i.match || [], active: i.active }) : undefined}
        totals={data ? { amount_minor: amt(data.total_minor) } : undefined}
        columns={[
          { key: "name", label: "Name", className: "min-w-[11rem]", render: (i) => <span className="text-white">{i.name}</span> },
          { key: "account", label: "Account", className: "whitespace-nowrap", render: (i) => i.account || "-" },
          { key: "default", label: "Default amount", className: R, render: (i) => amt(i.default_amount_minor, { dash: true }) },
          { key: "payslips", label: "Payslips", className: R },
          { key: "amount_minor", label: "Total", className: R, render: (i) => amt(i.amount_minor) },
          { key: "active", label: "Status", render: (i) => <Badge tone={i.active ? "green" : "neutral"}>{i.active ? "Active" : "Off"}</Badge> },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title={f.id ? `Edit ${f.name}` : "New item"} busy={busy === "s"} onSubmit={save}
          description="The account is where this item posts in the books. Posting itself follows the payroll journal; changing the account here labels the item for reports and the accountant.">
          <Input label="Name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Account code" value={f.account} onChange={(e) => setF({ ...f, account: e.target.value })} placeholder="e.g. 6100" />
            <Input label="Default amount" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} hint="For reference only. Payroll computes each payslip line itself." />
          </div>
          <LineCodePicker kind={kind} value={f.match || []} onChange={(match) => setF({ ...f, match })} />
          {f.id && (
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={f.active ?? true} onCheckedChange={(v) => setF({ ...f, active: !!v })} /> Active
            </label>
          )}
          {f.system && <p className="text-xs text-white/50">Statutory items can be switched off but not deleted.</p>}
        </FormDialog>
      )}
    </>
  );
}

/** Expense Claims as Manager lists them, read from the Expenses module through its own API. Approving and verifying stay in Expenses. */
export function ExpenseClaims() {
  const nav = useNavigate();
  const coName = useCompanyName();
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState("");
  const { data, loading, error, pager } = usePagedApi("/expenses/claims", { company_id: company || undefined, status: status || undefined });
  return (
    <>
      <PageHeader title="Expense claims" sub="Claims employees paid for out of pocket. A claim is approved in Expenses, then reimbursed through payroll as a non-taxable line on the payslip."
        actions={<Link to="/expenses"><Button variant="ghost">Open Expenses</Button></Link>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <TabRow as="div" plain role="group" aria-label="Status" className="min-w-0">
          {[["", "All"], ["submitted", "Submitted"], ["approved", "Approved"], ["in_payroll", "In payroll"], ["reimbursed", "Reimbursed"]].map(([v, l]) => (
            <button key={v} type="button" aria-pressed={status === v} onClick={() => setStatus(v)} className={tabClass(status === v)}>{l}</button>
          ))}
        </TabRow>
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} loading={loading} pager={pager} onRowClick={(c) => nav(`/expenses/claims/${c.id}`)} empty="No claims have reached payroll in your companies yet. This is the Expenses list: HR sees claims once they are approved."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (c) => fmtDay(c.date || c.created_at?.slice(0, 10)) },
          { key: "number", label: "Reference", className: "whitespace-nowrap" },
          { key: "paid_by", label: "Paid by", render: (c) => <>{c.employee?.name}<span className="block text-xs text-white/45">{coName(c.company_id)}</span></> },
          { key: "merchant", label: "Payee" },
          { key: "description", label: "Description", render: (c) => <span className="text-white/60">{c.description || c.category_label || c.category}</span> },
          { key: "amount", label: "Amount", className: R, render: (c) => money(c.amount_minor ?? c.total_minor, c.currency) },
          { key: "status", label: "Status", render: (c) => <Status value={c.status} /> },
        ]} />
    </>
  );
}

const REPORTS = [
  ["summary-employee", "Payslip summary by employee", "Gross pay, deductions, net pay and contributions for each employee."],
  ["summary-period", "Payslip summary by period", "The same four totals for each pay period."],
  ["items", "Payslip totals by item", "How much went through each earnings, deduction and contribution item."],
];

export function PayrollReports() {
  const { kind = "summary-employee" } = useParams();
  const [company, setCompany] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const known = REPORTS.some((r) => r[0] === kind);
  const { data, loading, error } = useApi(known ? `/hr/manager/reports/${kind}` : null, { company_id: company || undefined, period_from: from || undefined, period_to: to || undefined });
  if (!known) return <Navigate to="/hr/payroll-reports" replace />;
  const [, title, sub] = REPORTS.find((r) => r[0] === kind);
  const t = data?.totals;
  const byKey = { summary: [
    { key: "label", label: kind === "summary-period" ? "Period" : "Employee", render: (r) => <><span className="text-white">{kind === "summary-period" ? fmtDay(r.label) : r.label}</span>{r.department && <span className="block text-xs text-white/45">{r.department}</span>}</> },
    { key: "payslips", label: "Payslips", className: R },
    { key: "gross_minor", label: "Gross pay", className: R, render: (r) => amt(r.gross_minor) },
    { key: "deduction_minor", label: "Deduction", className: R, render: (r) => amt(r.deduction_minor, { dash: true }) },
    { key: "net_minor", label: "Net pay", className: R, render: (r) => amt(r.net_minor) },
    { key: "contribution_minor", label: "Contribution", className: R, render: (r) => amt(r.contribution_minor, { dash: true }) },
  ], items: [
    { key: "kind", label: "Type", render: (r) => <span className="capitalize">{r.kind}</span> },
    { key: "name", label: "Item", render: (r) => <span className="text-white">{r.name}</span> },
    { key: "account", label: "Account", render: (r) => r.account || "-" },
    { key: "employees", label: "Employees", className: R },
    { key: "payslips", label: "Payslips", className: R },
    { key: "amount_minor", label: "Total", className: R, render: (r) => amt(r.amount_minor) },
  ] };
  return (
    <>
      <PageHeader title={title} sub={sub} />
      <TabRow aria-label="Payroll reports">
        {REPORTS.map(([k, l]) => (
          <NavLink key={k} to={`/hr/payroll-reports/${k}`} className={({ isActive }) => tabClass(isActive)}>{l}</NavLink>
        ))}
      </TabRow>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <MonthInput label="From period" className="w-44" value={from} onChange={(e) => setFrom(e.target.value)} />
        <MonthInput label="To period" className="w-44" value={to} onChange={(e) => setTo(e.target.value)} max={thisMonth()} />
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.rows} loading={loading} empty="No payslips in this range." rowKey={kind === "items" ? "id" : "key"} columns={kind === "items" ? byKey.items : byKey.summary}
        totals={t ? { payslips: t.payslips, gross_minor: amt(t.gross_minor), deduction_minor: amt(t.deduction_minor), net_minor: amt(t.net_minor), contribution_minor: amt(t.contribution_minor) } : undefined} />
    </>
  );
}

export function PayrollReportsIndex() {
  return <Navigate to="/hr/payroll-reports/summary-employee" replace />;
}
