/**
 * Finance > Tax forms (BIR) (P14C, P15D): 1601-C, 1604-C, 2316, 0619-E, 1601-EQ, 2307, 2550Q and 1702Q filled from payroll and the
 * books. A form opens drawn on its paper (BirSheet): the official item numbers and boxes, computed values you can type over,
 * the attachments after it, gaps to fix before filing. Save as a draft, mark it filed with the reference number, export PDF
 * or Excel, or print it on 8.5 x 13 paper. The layout follows the official forms; company details stay placeholders until confirmed.
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, Download, FileSpreadsheet, Plus, Printer, RotateCcw, Trash2, X } from "lucide-react";
import { API, api, getToken } from "@/lib/api";
import { localToday } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import InfoTip from "@/components/ui/InfoTip";
import { FormDialog, toMinor, useAction, useConfirm } from "@/components/biz";
import { cn } from "@/lib/utils";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { Panel, amt, useFinance } from "./kit";
import BirSheet, { BirPrint } from "./BirSheet";
import { fmtDay } from "../dayText";
import "./document.css";
import MultiStepLoader, { useSteps } from "@/components/ui/motion/MultiStepLoader";

const BASE = "/accounting/bir";
const STATUS = { not_started: ["Not started", "neutral"], draft: ["Draft", "amber"], filed: ["Filed", "green"] };
const tipText = (f) => `${f.what} Who files: ${f.who} Deadline: ${f.deadline}`;

async function download(path, params, filename) {
  try {
    const res = await fetch(`${API}${path}?${new URLSearchParams(params)}`, { headers: { Authorization: `Bearer ${getToken()}` } });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "The download failed");
    const url = URL.createObjectURL(await res.blob());
    Object.assign(document.createElement("a"), { href: url, download: filename }).click();
    URL.revokeObjectURL(url);
  } catch (e) {
    toast.error(e.message);
  }
}

const dueText = fmtDay;

function StatusBadge({ status, overdue, noData }) {
  const [label, tone] = STATUS[status] || STATUS.not_started;
  if (noData && !overdue) return <Badge>No data</Badge>;  // nothing to report that period, so no red
  return <Badge tone={overdue ? "red" : tone}>{overdue ? "Overdue" : label}</Badge>;
}

/* ---------- the list ---------- */

function FormsList({ companyId, year, setYear }) {
  const nav = useNavigate();
  const [filter, setFilter] = useState("");
  const { data, loading, error } = useApi(companyId ? `${BASE}/catalog` : null, { company_id: companyId, year });
  const tips = useMemo(() => Object.fromEntries((data?.forms || []).map((f) => [f.form, f])), [data]);
  const rows = (data?.items || []).filter((r) => !filter || r.form === filter).map((r) => ({ ...r, id: `${r.form}-${r.period}` }));
  const open = (r) => nav(`/finance/tax-forms/${r.form}/${r.period}`);
  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Input label="Year" type="number" className="w-28" value={year} onChange={(e) => setYear(e.target.value)} />
        <Select label="Form" className="w-56" value={filter} onChange={(e) => setFilter(e.target.value)}
          options={[{ value: "", label: "All forms" }, ...(data?.forms || []).map((f) => ({ value: f.form, label: `${f.form}` }))]} />
      </div>
      <DataTable rows={rows} loading={loading} error={error} onRowClick={open} empty="No forms for this year."
        columns={[
          { key: "form", label: "Form", render: (r) => (
            <span className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-white">{r.form}
              {tips[r.form] && <InfoTip label={r.form} text={tipText(tips[r.form])} />}</span>) },
          { key: "title", label: "What it is", className: "min-w-[15rem]", render: (r) => <span className="text-white/70">{r.title}{r.per ? ` (one per ${r.per})` : ""}</span> },
          { key: "period_label", label: "Period", render: (r) => <span className="whitespace-nowrap">{r.period_label}</span> },
          { key: "due_date", label: "Due", render: (r) => <span className="whitespace-nowrap tabular-nums">{dueText(r.due_date)}</span> },
          { key: "status", label: "Status", render: (r) => (
            <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-1"><StatusBadge status={r.status} overdue={r.overdue} noData={r.no_data} />
              {r.per && r.drafts > 0 && <span className="text-xs text-white/50">{r.filed} of {r.drafts} filed</span>}
              {r.filed_on && <span className="text-xs text-white/50">{fmtDay(r.filed_on)} {r.reference_no}</span>}</span>) },
          { key: "go", label: "", render: (r) => <span className="whitespace-nowrap text-jb-soft">{r.status === "filed" ? "View" : "Open"}</span> },
        ]} />
      {data?.details_placeholder && (
        <p className="mt-3 text-sm text-white/50">Company details are still placeholders; fill them in under Company details.</p>
      )}
    </>
  );
}

/* ---------- company details ---------- */

const DETAIL_FIELDS = [
  ["tin", "TIN (9 digits)"], ["branch_code", "Branch code"], ["rdo_code", "RDO code"], ["registered_name", "Registered name"],
  ["trade_name", "Trade name"], ["address", "Registered address"], ["zip_code", "ZIP code"], ["phone", "Contact number"],
  ["email", "Email address"], ["line_of_business", "Line of business"], ["signatory_name", "Authorized signatory"],
  ["signatory_title", "Signatory title"], ["signatory_tin", "Signatory TIN"],
];

function CompanyDetails({ companyId }) {
  const { can } = useAuth();
  const { data, reload } = useApi(companyId ? `${BASE}/settings` : null, { company_id: companyId });
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  useEffect(() => { if (data) setF({ ...data.settings }); }, [data]);
  if (!f) return null;
  const editable = can("finance", "edit");
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const save = async () => {
    const { income_tax_rate_pct, ...rest } = f;
    if (await run("save", () => api.put(`${BASE}/settings`, { company_id: companyId, ...rest, income_tax_rate_pct: Number(income_tax_rate_pct) }), "Company details saved")) reload();
  };
  return (
    <Panel title="Company details for BIR forms" aside={data.placeholder ? <Badge tone="amber">Placeholder</Badge> : <Badge tone="green">Confirmed</Badge>}>
      <p className="mb-4 text-sm text-white/60">These fill the header of every form. They are placeholders until an accountant confirms them against JB Elite's BIR registration (Certificate of Registration, Form 2303).</p>
      {data.missing.length > 0 && <div className="mb-4"><Alert kind="warning">Still missing: {data.missing.join(", ")}.</Alert></div>}
      <div className="grid gap-4 sm:grid-cols-2">
        {DETAIL_FIELDS.map(([k, label]) => (
          <Input key={k} label={label} value={f[k] ?? ""} disabled={!editable} onChange={(e) => set(k, e.target.value)} />
        ))}
        <Select label="Withholding agent category" value={f.agent_category} disabled={!editable} onChange={(e) => set("agent_category", e.target.value)}
          options={[{ value: "private", label: "Private" }, { value: "government", label: "Government" }]} />
        <Input label="Income tax rate (%) for the 1702Q" type="number" step="0.5" value={f.income_tax_rate_pct ?? 25} disabled={!editable}
          hint="25% regular rate; 20% for qualifying small corporations (placeholder, confirm with the accountant)." onChange={(e) => set("income_tax_rate_pct", e.target.value)} />
      </div>
      <label className="mt-4 flex items-center gap-2.5 text-sm text-white/85">
        <input type="checkbox" className="h-4 w-4 accent-[#1F99DD]" checked={!!f.details_confirmed} disabled={!editable} onChange={(e) => set("details_confirmed", e.target.checked)} />
        An accountant has checked these details
      </label>
      {editable ? <Button className="mt-4" busy={busy === "save"} onClick={save}>Save details</Button>
        : <p className="mt-4 text-sm text-white/50">Finance editors can change these.</p>}
    </Panel>
  );
}

/* ---------- expanded withholding register ---------- */

function Register({ companyId }) {
  const { can } = useAuth();
  const { data, loading, error, reload } = useApi(companyId ? `${BASE}/ewt` : null, { company_id: companyId });
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const blank = () => ({ date: localToday(), payee_name: "", tin: "", address: "", atc: "WC158", nature: "", income: "", rate_pct: "1", tax: "", reference: "" });
  const save = async () => {
    const body = { company_id: companyId, date: f.date, payee_name: f.payee_name, tin: f.tin, address: f.address, atc: f.atc, nature: f.nature || null,
      income_payment_minor: toMinor(f.income), rate_pct: Number(f.rate_pct), reference: f.reference || null,
      ...(f.tax ? { tax_withheld_minor: toMinor(f.tax) } : {}) };
    if (await run("save", () => api.post(`${BASE}/ewt`, body), "Entry added")) { setF(null); reload(); }
  };
  const remove = (r) => ask({ title: `Remove the entry for ${r.payee_name}?`, text: "It drops out of the 0619-E, 1601-EQ and 2307 drafts. Filed forms keep their figures.", action: "Remove", hold: true },
    async () => { if (await run(`del-${r.id}`, () => api.delete(`${BASE}/ewt/${r.id}`), "Entry removed")) reload(); });
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-sm text-white/60">Tax you withheld when paying suppliers and professionals. The books don't keep this yet, so list each payment here; it feeds the 0619-E, 1601-EQ and the 2307 certificates.</p>
        {can("finance", "create") && <Button onClick={() => setF(blank())}><Plus size={15} /> Add entry</Button>}
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} empty="No withholding entries yet."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "payee_name", label: "Payee", render: (r) => <span className="text-white">{r.payee_name}</span> },
          { key: "tin", label: "TIN", className: "whitespace-nowrap", render: (r) => r.tin || <span className="text-amber-300">Missing</span> }, { key: "atc", label: "ATC", className: "whitespace-nowrap" },
          { key: "income_payment_minor", label: "Income payment", className: "whitespace-nowrap text-right tabular-nums", render: (r) => amt(r.income_payment_minor) },
          { key: "rate_pct", label: "Rate", className: "whitespace-nowrap text-right tabular-nums", render: (r) => `${r.rate_pct}%` },
          { key: "tax_withheld_minor", label: "Tax withheld", className: "whitespace-nowrap text-right tabular-nums", render: (r) => amt(r.tax_withheld_minor) },
          { key: "reference", label: "Reference" },
          { key: "x", label: "", render: (r) => can("finance", "edit") && (
            <button type="button" aria-label={`Remove entry for ${r.payee_name}`} disabled={busy === `del-${r.id}`} onClick={() => remove(r)} className="text-white/40 hover:text-red-300"><Trash2 size={15} /></button>) },
        ]} />
      {confirmUi}
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title="Add a withholding entry" busy={busy === "save"} onSubmit={save}
        description="One supplier payment where you withheld tax. The tax is the income payment times the rate unless you type it.">
        {f && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Date" type="date" value={f.date} onChange={(e) => set("date", e.target.value)} required />
            <Input label="Payee" value={f.payee_name} onChange={(e) => set("payee_name", e.target.value)} required />
            <Input label="Payee TIN" value={f.tin} onChange={(e) => set("tin", e.target.value)} />
            <Input label="ATC" value={f.atc} onChange={(e) => set("atc", e.target.value)} required hint="WC158 goods 1%, WC160 services 2%, WI010 professionals 5%" />
            <Input label="Income payment (PHP)" inputMode="decimal" value={f.income} onChange={(e) => set("income", e.target.value)} required />
            <Input label="Rate (%)" type="number" step="0.5" value={f.rate_pct} onChange={(e) => set("rate_pct", e.target.value)} required />
            <Input label="Tax withheld (PHP), if not the rate" inputMode="decimal" value={f.tax} onChange={(e) => set("tax", e.target.value)} />
            <Input label="Invoice or payment no." value={f.reference} onChange={(e) => set("reference", e.target.value)} />
            <Input className="sm:col-span-2" label="Payee address (for the 2307)" value={f.address} onChange={(e) => set("address", e.target.value)} />
            <Input className="sm:col-span-2" label="Nature of income payment" value={f.nature} onChange={(e) => set("nature", e.target.value)} />
          </div>
        )}
      </FormDialog>
    </>
  );
}

/* ---------- list page with tabs ---------- */

export function TaxForms() {
  const { companyId, company } = useFinance();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") || "forms";
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const tabs = [["forms", "Forms"], ["register", "Withholding register"], ["details", "Company details"]];
  return (
    <>
      <PageHeader title="Tax forms (BIR)" sub={`Filled from payroll and the books for ${company?.label || "this company"}. Check each one, fix the gaps, then file it with BIR.`}
        actions={<Link to="/hr/statutory" className="rounded-xl bg-white/5 px-4 py-2 text-sm font-semibold text-white/80 hover:bg-white/10">HR statutory reports</Link>} />
      <TabRow as="div" plain role="tablist" data-tour="tax-forms" className="mb-5 w-fit max-w-full">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} type="button" onClick={() => setSp(k === "forms" ? {} : { tab: k })}
            className={tabClass(tab === k)}>{label}</button>
        ))}
      </TabRow>
      {tab === "forms" && <FormsList companyId={companyId} year={year} setYear={setYear} />}
      {tab === "register" && <Register companyId={companyId} />}
      {tab === "details" && <CompanyDetails companyId={companyId} />}
    </>
  );
}

/* ---------- one form ---------- */

function Subjects({ form, period, companyId }) {
  const nav = useNavigate();
  const { data, loading, error } = useApi(`${BASE}/subjects`, { company_id: companyId, form, period });
  return (
    <DataTable rows={data?.items} loading={loading} error={error} rowKey="subject" onRowClick={(r) => nav(`/finance/tax-forms/${form}/${period}?subject=${encodeURIComponent(r.subject)}`)}
      empty={form === "2307" ? "No withholding entries in this quarter. Add them in the withholding register." : "No paid payslips in this year."}
      columns={[{ key: "name", label: form === "2316" ? "Employee" : "Payee", render: (r) => <span className="text-white">{r.name}</span> },
        { key: "tin", label: "TIN", className: "whitespace-nowrap", render: (r) => r.tin || <span className="text-amber-300">Missing</span> },
        { key: "amount_minor", label: "Tax withheld", className: "whitespace-nowrap text-right tabular-nums", render: (r) => amt(r.amount_minor) },
        { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> }]} />
  );
}

/** Figures the paper form has no box for (totals behind the alphalist, the payor's signatory), kept for Excel and checking. */
function Working({ parts }) {
  const rows = parts.filter((p) => p.title.startsWith("Working")).flatMap((p) => p.fields);
  if (!rows.length) return null;
  return (
    <Panel title="Working figures" className="mb-5 print:hidden" aside={<span className="text-xs text-white/45">Not on the paper form</span>}>
      <dl className="grid gap-x-8 gap-y-1.5 text-sm sm:grid-cols-2">
        {rows.map((f) => (
          <div key={f.key} className="flex justify-between gap-4"><dt className="text-white/60">{f.label}</dt><dd className="tabular-nums text-white">{f.kind === "money" ? amt(f.value) : f.value}</dd></div>
        ))}
      </dl>
    </Panel>
  );
}

/** Lists that go with the return (alphalist, QAP, sales listing) rather than being printed on it. */
function Attachments({ schedules, onCsv }) {
  if (!schedules.length) return null;
  return (
    <div className="space-y-5 print:hidden">
      {schedules.map((s) => (
        <Panel key={s.key} title={s.title} aside={<button type="button" onClick={() => onCsv(s.key)} className="text-xs text-jb-soft hover:underline">Download CSV</button>}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] border-collapse text-[13px]">
              <thead><tr className="text-white/50">{s.columns.map((c) => <th key={c.key} className={cn("px-2 py-1 font-medium", c.kind === "money" ? "text-right" : "text-left")}>{c.label}</th>)}</tr></thead>
              <tbody>
                {s.rows.length === 0 && <tr><td colSpan={s.columns.length} className="px-2 py-3 text-center text-white/45">Nothing to list.</td></tr>}
                {s.rows.map((r, i) => (
                  <tr key={i} className="border-t border-white/[0.06]">{s.columns.map((c) => (
                    <td key={c.key} className={cn("px-2 py-1.5", c.kind === "money" && "text-right tabular-nums")}>
                      {c.kind === "money" ? amt(r[c.key]) : c.kind === "pct" ? `${r[c.key]}%` : r[c.key] ?? ""}</td>))}</tr>
                ))}
                {s.totals && s.rows.length > 0 && (
                  <tr className="border-t border-white/10 font-semibold">{s.columns.map((c, i) => (
                    <td key={c.key} className={cn("px-2 py-1.5", c.kind === "money" && "text-right tabular-nums")}>
                      {i === 0 ? "Total" : c.kind === "money" && s.totals[c.key] !== undefined ? amt(s.totals[c.key]) : ""}</td>))}</tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      ))}
    </div>
  );
}

/** Print on BIR's own paper size (8.5 x 13 inch), then put the browser's default back. */
function printForm() {
  const tag = document.createElement("style");
  tag.textContent = "@page { size: 8.5in 13in; margin: 0 }";
  document.head.appendChild(tag);
  const done = () => { tag.remove(); window.removeEventListener("afterprint", done); };
  window.addEventListener("afterprint", done);
  window.print();
}

function FormPage({ form, period, subject, companyId }) {
  const { can } = useAuth();
  const q = { company_id: companyId, period, ...(subject ? { subject } : {}) };
  const { data: v, loading, error, reload } = useApi(`${BASE}/forms/${form}`, q);
  const [pending, setPending] = useState({});
  const [filing, setFiling] = useState(null);
  const [reopening, setReopening] = useState(null);
  const [run, busy] = useAction();
  const [steps, track] = useSteps();  // rebuilding a form walks through where its figures come from
  useEffect(() => { setPending({}); }, [form, period, subject, companyId]);
  if (error) return <Alert>{error}</Alert>;
  if (loading && !v) return <p className="text-sm text-white/50">Loading the form...</p>;
  if (!v) return null;
  const frozen = v.frozen;
  const canEdit = can("finance", "edit") && !frozen;
  const dirty = Object.keys(pending).length > 0;
  const name = `bir-${form}-${period}${subject ? `-${v.subject_label}` : ""}`;
  const ex = (format, schedule) => download(`${BASE}/forms/${form}/export`, { ...q, format, ...(schedule ? { schedule } : {}) }, `${name}${schedule ? `-${schedule}` : ""}.${format}`);
  const post = (path, body, ok) => run(path, () => api.post(`${BASE}/forms/${form}/${path}`, { company_id: companyId, period, subject: subject || null, ...body }, { params: path === "recalculate" ? { clear_overrides: !!body.clear } : undefined }), ok);
  const save = async () => { if (await post("draft", { overrides: pending }, "Draft saved")) { setPending({}); reload(); } };
  const reset = async (key) => {
    setPending(({ [key]: _, ...rest }) => rest);
    if (v.overrides?.[key] !== undefined && await post("draft", { overrides: { [key]: null } }, "Back to the computed value")) reload();
  };
  const recalc = async (clear) => {
    const ok = await track(["Reading payslips and the books", "Totalling by schedule", "Filling the form lines", "Checking the gaps"],
      () => post("recalculate", { clear }, clear ? "Recalculated, edits cleared" : "Recalculated"), `Rebuilding BIR ${form}`);
    if (ok) { setPending({}); reload(); }
  };
  const markFiled = async () => { if (await post("file", { filed_on: filing.filed_on, reference_no: filing.reference_no }, "Marked as filed")) { setFiling(null); reload(); } };
  const reopen = async () => {
    const reason = reopening?.trim();
    if (reason && await post("reopen", { reason }, "Form reopened")) { setReopening(null); reload(); }
  };
  const hasEdits = Object.keys(v.overrides || {}).length > 0;
  return (
    <>
      <MultiStepLoader {...steps} />
      <div className="mb-3 print:hidden"><Link to={subject ? `/finance/tax-forms/${form}/${period}` : "/finance/tax-forms"} className="inline-flex items-center gap-1.5 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> {subject ? "Back to the list" : "All tax forms"}</Link></div>
      <PageHeader title={<span className="inline-flex items-center gap-2">BIR {form}<InfoTip label={form} text={tipText(v.info)} size={16} /></span>}
        sub={`${v.title}. ${v.period_label}${v.subject_label ? `, ${v.subject_label}` : ""}. Due ${fmtDay(v.due_date)}.`}
        actions={<>
          <Button variant="ghost" onClick={() => ex("pdf")}><Download size={15} /> Export PDF</Button>
          <Button variant="ghost" onClick={() => ex("xlsx")}><FileSpreadsheet size={15} /> Export Excel</Button>
          <Button variant="ghost" onClick={printForm}><Printer size={15} /> Print</Button>
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2 print:hidden">
        <StatusBadge status={v.status} />
        {v.filing && <span className="text-sm text-white/60">Filed {fmtDay(v.filing.filed_on)}, reference {v.filing.reference_no}</span>}
        <span className="flex-1" />
        {canEdit && <>
          <Button variant="ghost" busy={busy === "recalculate"} onClick={() => recalc(false)}><RotateCcw size={15} /> Recalculate</Button>
          {hasEdits && <Button variant="ghost" onClick={() => recalc(true)}><X size={15} /> Clear my edits</Button>}
          <Button busy={busy === "draft"} disabled={!dirty && v.status !== "not_started"} onClick={save}>{v.status === "not_started" ? "Save as draft" : "Save draft"}</Button>
        </>}
        {!frozen && can("finance", "approve") && <Button variant="ghost" onClick={() => setFiling({ filed_on: localToday(), reference_no: "" })}>Mark as filed</Button>}
        {frozen && can("finance", "approve") && <Button variant="ghost" onClick={() => setReopening("")}>Reopen</Button>}
      </div>
      {v.gaps.length > 0 && !frozen && (
        <Panel title="To fix before filing" className="mb-5 print:hidden" aside={<Badge tone="amber">{v.gaps.length}</Badge>}>
          <ul className="space-y-1.5 text-sm text-white/80">
            {v.gaps.map((g) => (
              <li key={g.key} className="flex flex-wrap items-baseline gap-2">{g.message}
                {g.where === "settings" && <Link className="text-jb-soft" to="/finance/tax-forms?tab=details">Open company details</Link>}
                {g.where === "ewt" && <Link className="text-jb-soft" to="/finance/tax-forms?tab=register">Open the register</Link>}
                {g.where === "hr" && <Link className="text-jb-soft" to="/hr/employees">Open HR</Link>}</li>
            ))}
          </ul>
        </Panel>
      )}
      <BirSheet sheet={v.sheet} parts={v.parts} pending={pending} editable={canEdit} onEdit={(k, val) => setPending((p) => ({ ...p, [k]: val }))} onReset={reset} />
      <BirPrint sheet={v.sheet} parts={v.parts} pending={pending} />
      <p className="mb-6 text-center text-[13px] text-white/45 print:hidden">
        {canEdit ? "Click a box to type your own figure over the computed one; Save draft keeps it. " : ""}Sources: {v.sources.map((s) => s.label).join("; ")}.
      </p>
      <Working parts={v.parts} />
      <Attachments schedules={v.schedules.filter((s) => !s.on_sheet)} onCsv={(key) => ex("csv", key)} />
      <FormDialog open={reopening !== null} onOpenChange={(o) => !o && setReopening(null)} title={`Reopen ${form}`} busy={busy === "reopen"} onSubmit={reopen}
        submitLabel="Reopen" submitDisabled={!reopening?.trim()} description="The filed figures unfreeze so you can amend the return. The reason is kept in the audit trail.">
        <Input label="Why reopen it?" value={reopening || ""} onChange={(e) => setReopening(e.target.value)} required autoFocus />
      </FormDialog>
      <FormDialog hold open={!!filing} onOpenChange={(o) => !o && setFiling(null)} title={`Mark ${form} as filed`} busy={busy === "file"} onSubmit={markFiled}
        submitLabel="Mark as filed" description="Enter what BIR gave you. The figures are frozen as filed; reopen the form to amend it.">
        {filing && <div className="space-y-3">
          <Input label="Date filed" type="date" max={localToday()} value={filing.filed_on} onChange={(e) => setFiling({ ...filing, filed_on: e.target.value })} required />
          <Input label="Reference number" value={filing.reference_no} onChange={(e) => setFiling({ ...filing, reference_no: e.target.value })} required hint="The eFPS or eBIRForms confirmation number, or the bank's validation number." />
        </div>}
      </FormDialog>
    </>
  );
}

/** /finance/tax-forms/:form/:period[?subject=]: the form, or for 2316 and 2307 the list of people to pick from first. */
export function TaxForm() {
  const { form, period } = useParams();
  const [sp] = useSearchParams();
  const { companyId } = useFinance();
  const subject = sp.get("subject");
  if (!companyId) return null;
  if ((form === "2316" || form === "2307") && !subject) {
    return (
      <>
        <div className="mb-3"><Link to="/finance/tax-forms" className="inline-flex items-center gap-1.5 text-sm text-white/60 hover:text-white"><ArrowLeft size={14} /> All tax forms</Link></div>
        <PageHeader title={`BIR ${form}`} sub={form === "2316" ? `One certificate per employee for ${period}. Pick an employee.` : `One certificate per supplier for ${period}. Pick a payee.`} />
        <Subjects form={form} period={period} companyId={companyId} />
      </>
    );
  }
  return <FormPage key={`${form}-${period}-${subject}-${companyId}`} form={form} period={period} subject={subject} companyId={companyId} />;
}
