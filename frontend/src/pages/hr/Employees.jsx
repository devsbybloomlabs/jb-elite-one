import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ChevronRight, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, fromMinor, toMinor, useAction, LoadError } from "@/components/biz";
import { CompanySelect, money, useCompanyName } from "./common";
import { fmtDay } from "../dayText";
import { amt } from "../finance/kit";

// FIN-24: stored keys in words
const ID_LABEL = { tin: "TIN", sss: "SSS", philhealth: "PhilHealth", pagibig: "Pag-IBIG", hdmf: "Pag-IBIG", umid: "UMID" };
const BANK_LABEL = { bank_name: "Bank", account_no: "Account number", account_name: "Account name", branch: "Branch" };
const words = (k) => (k ? k[0].toUpperCase() + k.slice(1).replace(/_/g, " ") : "");
const typeText = (t) => ({ project_based: "Project-based", part_time: "Part-time" }[t] || words(t));

const TYPES = ["regular", "probationary", "contractual", "part_time"].map((v) => ({ value: v, label: typeText(v) }));

function useDepartments(companyId) {
  const { data } = useApi(companyId ? "/hr/departments" : null, { company_id: companyId });
  return (data?.items || []).map((d) => d.name);
}

function EmployeeForm({ f, setF, isNew }) {
  const deps = useDepartments(f.company_id);
  const { data: emps } = useApi("/hr/employees", { company_id: undefined, limit: 500 });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Full name" required value={f.name || ""} onChange={set("name")} />
        <Input label="Work email" type="email" value={f.email || ""} onChange={set("email")} />
        {isNew && <CompanySelect value={f.company_id} onChange={(v) => setF({ ...f, company_id: v, department: "" })} className="" />}
        <Select label="Department" value={f.department || ""} onChange={set("department")} options={[{ value: "", label: "Choose" }, ...deps]} />
        <Input label="Position" value={f.position || ""} onChange={set("position")} />
        <Select label="Manager" value={f.manager_id || ""} onChange={set("manager_id")}
          options={[{ value: "", label: "None" }, ...(emps?.items || []).filter((e) => e.id !== f.id).map((e) => ({ value: e.id, label: `${e.name} (${e.company_id})` }))]} />
        <Input label="Hire date" type="date" value={f.hire_date || ""} onChange={set("hire_date")} />
        <Select label="Employment type" value={f.employment_type || "regular"} onChange={set("employment_type")} options={TYPES} />
        <Select label="Pay basis" value={f.basis || "monthly"} onChange={set("basis")} options={[{ value: "monthly", label: "Monthly" }, { value: "daily", label: "Daily" }]} />
        <Input label={f.basis === "daily" ? "Daily rate" : "Monthly base pay"} inputMode="decimal" value={f.base || ""} onChange={set("base")} />
        {/* P21 C: blank probation end = hire date + the probation length rule, for probationary staff */}
        <Input label="Probation ends" type="date" min={f.hire_date || undefined} value={f.probation_end || ""} onChange={set("probation_end")}
          hint={f.probation_end ? undefined : f.employment_type === "probationary"
            ? (f.default_probation_end ? `Blank: ${fmtDay(f.default_probation_end)}, from the hire date and the probation rule.` : "Blank: the hire date plus the probation length in the rules.")
            : "For probationary staff."} />
        <Input label="Contract ends" type="date" min={f.hire_date || undefined} value={f.contract_end || ""} onChange={set("contract_end")}
          hint={f.contract_end ? undefined : "For fixed-term or project contracts."} />
      </div>
      <fieldset className="grid gap-3 rounded-xl border border-white/10 p-3 sm:grid-cols-2">
        <legend className="px-1 text-xs text-white/50">Encrypted at rest. Leave blank to keep what is stored.</legend>
        <Input label="Tax ID (TIN)" value={f.tin || ""} onChange={set("tin")} autoComplete="off" />
        <Input label="Social security no." value={f.sss || ""} onChange={set("sss")} autoComplete="off" />
        <Input label="Bank" value={f.bank_name || ""} onChange={set("bank_name")} autoComplete="off" />
        <Input label="Bank account no." value={f.account_no || ""} onChange={set("account_no")} autoComplete="off" />
      </fieldset>
    </>
  );
}

// The probation and contract end dates go only when they changed ("" clears one): an untouched default probation
// end keeps following the hire date, and HR editing their own record never trips the "not your own dates" guard.
const ENDS = ["probation_end", "contract_end"];

function body(f, orig = {}) {
  const clean = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v));
  const b = {
    name: f.name, email: f.email || undefined, department: f.department || undefined, position: f.position || undefined,
    manager_id: f.manager_id || undefined, hire_date: f.hire_date || undefined, employment_type: f.employment_type || "regular",
    gov_ids: clean({ tin: f.tin, sss: f.sss }), bank: clean({ bank_name: f.bank_name, account_no: f.account_no }),
  };
  for (const k of ENDS) if ((f[k] || "") !== (orig[k] || "")) b[k] = f[k] || "";
  if (f.base) b.pay = { basis: f.basis || "monthly", base_minor: toMinor(f.base), allowances: f.allowances || [] };
  return b;
}

/** The form starts with the stored dates; a probation end that is still the rule's default shows as blank. */
const formEnds = (e) => ({ probation_end: e.probation_end_default ? "" : (e.probation_end || ""), contract_end: e.contract_end || "",
  default_probation_end: e.probation_end_default ? e.probation_end : null });

function EmployeeDetail({ id }) {
  const { can } = useAuth();
  const { data: e, error, reload } = useApi(`/hr/employees/${id}`);
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  const [link, setLink] = useState(null);  // P25 (FLOW2-1): the login email to connect this record to
  const coName = useCompanyName();
  if (error) return <LoadError error={error} to="/hr/employees" back="Employees" />;
  if (!e) return null;
  const save = async () => {
    if (await run("s", () => api.patch(`/hr/employees/${id}`, body(f, formEnds(e))), "Saved")) { setF(null); reload(); }
  };
  const edit = () => setF({ ...e, ...formEnds(e), basis: e.pay?.basis, base: fromMinor(e.pay?.base_minor), allowances: e.pay?.allowances });
  const ends = [e.probation_end && ["Probation ends", `${fmtDay(e.probation_end)}${e.probation_end_default ? " (from the probation rule)" : ""}`],
    e.contract_end && ["Contract ends", fmtDay(e.contract_end)]].filter(Boolean);
  return (
    <>
      <Link to="/hr/employees" className="mb-3 inline-flex items-center gap-1 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> Employees</Link>
      <PageHeader title={e.name} sub={`${e.employee_no} · ${e.position || "No position"} · ${e.department} · ${coName(e.company_id)}`}
        actions={can("hr", "edit") && <Button onClick={edit}>Edit</Button>} />
      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <Card title="Employment" className="lg:col-span-2">
          <KeyVals items={[["Status", <Badge key="s" tone={e.status === "active" ? "green" : "neutral"}>{e.status}</Badge>], ["Type", typeText(e.employment_type)], ["Hire date", fmtDay(e.hire_date)], ...ends,
            ["Manager", e.manager?.name], ["Email", e.email], ["Phone", e.phone], ["Country", e.country],
            ["Pay", e.pay ? `${money(e.pay.base_minor, e.pay.currency)} ${e.pay.basis === "daily" ? "a day" : "a month"}` : "-"],
            ["Platform login", e.user?.email || (can("hr", "edit")
              ? <span key="l" className="inline-flex flex-wrap items-center gap-2">Not linked
                  <Button variant="ghost" className="hit-44 h-8 px-3 text-xs" onClick={() => setLink(e.email || "")}>Link to login</Button></span>
              : "Not linked")]]} />
          {!e.user && <p className="mt-3 text-xs text-white/50">Without a login this person can't clock in, ask for leave or see payslips.</p>}
        </Card>
        <Card title="Government IDs and bank">
          <p className="mb-3 text-xs text-white/45">{e.sensitive_visible ? "Shown in full because you work in People Hub."
            : e.bank_visible ? "Bank details shown for salary payment. Government IDs are masked; only People Hub (HR) can see them in full."
              : "Masked. Only People Hub (HR) can see the full values."}</p>
          <KeyVals narrow items={[...Object.entries(e.gov_ids || {}).map(([k, v]) => [ID_LABEL[k] || k.toUpperCase(), v]),
            ...Object.entries(e.bank || {}).map(([k, v]) => [BANK_LABEL[k] || words(k), v])]} />
        </Card>
      </div>
      {e.reports?.length > 0 && (
        <Card title={`Direct reports (${e.reports.length})`} className="mt-5">
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {e.reports.map((r) => <li key={r.id}><Link className="text-jb-soft hover:underline" to={`/hr/employees/${r.id}`}>{r.name}</Link> <span className="text-xs text-white/50">{r.position}</span></li>)}
          </ul>
        </Card>
      )}
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title={`Edit ${e.name}`} busy={busy === "s"} onSubmit={save} wide>
          <EmployeeForm f={f} setF={setF} />
        </FormDialog>
      )}
      {link !== null && (
        <FormDialog open onOpenChange={() => setLink(null)} title={`Link ${e.name} to a login`} busy={busy === "l"} submitLabel="Link"
          description="Enter the email of their staff login. An admin adds logins in Control Room > Users."
          onSubmit={async () => { if (await run("l", () => api.post(`/hr/employees/${id}/link-login`, { email: link }), "Linked")) { setLink(null); reload(); } }}>
          <Input label="Login email" type="email" required value={link} onChange={(ev) => setLink(ev.target.value)} autoComplete="off" />
        </FormDialog>
      )}
    </>
  );
}

function OrgNode({ n, depth = 0 }) {
  const [open, setOpen] = useState(depth < 2);
  const coName = useCompanyName();
  return (
    <li className="min-w-0">
      <div className="flex min-w-0 items-center gap-2 rounded-xl px-2 py-1.5 hover:bg-white/[0.03]">
        {n.reports.length ? (
          <button type="button" aria-label={open ? `Collapse ${n.name}` : `Expand ${n.name}`} onClick={() => setOpen(!open)} className="rounded p-0.5 text-white/50 hover:text-white">
            <ChevronRight size={15} className={open ? "rotate-90 transition" : "transition"} />
          </button>
        ) : <span className="w-5" />}
        <Link to={`/hr/employees/${n.id}`} className="min-w-0 truncate font-medium text-white hover:text-jb-soft">{n.name}</Link>
        <span className="hidden truncate text-xs text-white/50 sm:inline">{n.position} · {n.department} · {coName(n.company_id)}</span>
        {n.reports.length > 0 && <span className="ml-auto shrink-0 text-xs text-white/40">{n.reports.length}</span>}
      </div>
      {open && n.reports.length > 0 && (
        <ul className="ml-3 border-l border-white/10 pl-2 sm:ml-5 sm:pl-3">{n.reports.map((c) => <OrgNode key={c.id} n={c} depth={depth + 1} />)}</ul>
      )}
    </li>
  );
}

export function OrgChart() {
  const [company, setCompany] = useState("");
  const coName = useCompanyName();
  const { data, error } = useApi("/hr/org/chart", { company_id: company || undefined });
  const { data: deps } = useApi("/hr/departments", { company_id: company || undefined });
  return (
    <>
      <PageHeader title="Organisation" sub="Who reports to whom, and departments by company." />
      <div className="mb-4"><CompanySelect all value={company} onChange={setCompany} /></div>
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <Card title={`Reporting lines (${data?.count ?? 0} people)`} className="lg:col-span-2">
          <ul className="text-sm">{data?.roots.map((n) => <OrgNode key={n.id} n={n} />)}</ul>
        </Card>
        <Card title="Departments">
          <ul className="space-y-2 text-sm">
            {(deps?.items || []).filter((d) => d.headcount > 0 || d.head).map((d) => (
              <li key={d.id} className="flex items-baseline justify-between gap-3">
                <span className="min-w-0"><span className="text-white">{d.name}</span> <span className="text-xs text-white/40">{coName(d.company_id)}</span>
                  {d.head && <span className="block truncate text-xs text-white/50">Head: {d.head.name}</span>}</span>
                <span className="shrink-0 tabular-nums text-white/70">{d.headcount}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

export default function Employees() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const coName = useCompanyName();
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState("active");
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  // P21 C: the Overview's "Contracts and probations ending" opens this list with ?ending=30
  const [sp, setSp] = useSearchParams();
  const ending = /^\d{1,3}$/.test(sp.get("ending") || "") ? sp.get("ending") : null;
  const { data, loading, error, reload } = useApi(id ? null : "/hr/employees", { company_id: company || undefined, status, q: dq || undefined, ending: ending || undefined });
  const balances = useApi(id ? null : "/hr/manager/employee-balances", { company_id: company || undefined });
  const bal = balances.data?.items || {};  // net pay approved but not yet paid, as Manager's Balance
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  if (id) return <EmployeeDetail id={id} />;
  const add = async () => {
    const r = await run("a", () => api.post("/hr/employees", { ...body(f), company_id: f.company_id }), "Employee added");
    if (r) { setF(null); reload(); nav(`/hr/employees/${r.data.id}`); }
  };
  return (
    <>
      <PageHeader title="Employees" sub="Employee records for every company. Government IDs and bank details are encrypted."
        actions={can("hr", "create") && <Button onClick={() => setF({ company_id: company || "JBE-PH", employment_type: "regular", basis: "monthly" })}><Plus size={15} /> Add employee</Button>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <Select label="Show" className="w-40" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }, { value: "all", label: "All" }]} />
        <Input label="Search" className="w-full sm:w-64" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, number, position" />
      </div>
      {ending && (
        <div className="mb-4 flex flex-wrap items-center gap-2 text-[14px] text-white/75">
          <span className="rounded-full bg-jb/15 px-3 py-1.5 font-semibold text-jb-soft">Probation or contract ends in the next {ending} days</span>
          <button type="button" className="inline-flex min-h-11 items-center px-2 font-semibold text-jb-soft hover:underline" onClick={() => setSp({}, { replace: true })}>Show everyone</button>
        </div>
      )}
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="employees" onRowClick={(r) => nav(`/hr/employees/${r.id}`)}
        empty="No employees match."
        columns={[
          // Manager's Employees columns first (Code, Name, Email, Control account, Balance, Status), then the JB Elite extras
          { key: "employee_no", label: "Code", className: "whitespace-nowrap" },
          { key: "name", label: "Name", render: (r) => <span className="font-medium text-white">{r.name}</span> },
          { key: "email", label: "Email address", render: (r) => r.email || "-" },
          { key: "control", label: "Control account", className: "whitespace-nowrap", render: () => <span className="text-white/60">Salaries payable</span> },
          { key: "balance", label: "Balance", className: "whitespace-nowrap text-right tabular-nums", render: (r) => amt(bal[r.id] || 0, { dash: true }) },
          { key: "status", label: "Status", render: (r) => r.status !== "active" ? <Badge>Inactive</Badge>
            : (bal[r.id] || 0) > 0 ? <Badge tone="amber">Unpaid</Badge> : <Badge tone="green">Paid</Badge> },
          { key: "position", label: "Position" }, { key: "department", label: "Department" }, { key: "company_id", label: "Company", className: "whitespace-nowrap", render: (r) => coName(r.company_id) },
          { key: "manager_name", label: "Manager", render: (r) => r.manager_name || "-" },
          ...(ending ? [{ key: "ends", label: "Ends", render: (r) => [r.probation_end && `Probation ${fmtDay(r.probation_end)}`, r.contract_end && `Contract ${fmtDay(r.contract_end)}`].filter(Boolean).join(", ") || "-" }] : []),
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="Add employee" busy={busy === "a"} onSubmit={add} wide submitLabel="Add">
          <EmployeeForm f={f} setF={setF} isNew />
        </FormDialog>
      )}
    </>
  );
}
