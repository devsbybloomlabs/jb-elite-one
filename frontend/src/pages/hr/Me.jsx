/** HR-08 self-service at /me, for every signed-in user: profile, clock, leave, overtime, payslips, requests, KPIs. */
import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { LogIn, LogOut, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, SectionTabs, Status, TextArea, useAction, useConfirm } from "@/components/biz";
import { Figure, Figures, LEVEL_TONE, cycleLabel, money, thisMonth, timeOf, todayIso } from "./common";
import { PayslipDialog } from "./Payroll";
import { ClockProof, ST } from "./Attendance";
import { useClock } from "@/lib/clock";
import { fmtDate } from "@/lib/format";
import { fmtDay, fmtRange } from "../dayText";

const MyKpis = lazy(() => import("@/pages/kpi/MyKpis"));

function Profile({ me }) {
  return (
    <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
      <Card title="My record" className="lg:col-span-2">
        <KeyVals items={[["Employee number", me.employee_no], ["Position", me.position], ["Department", me.department], ["Company", me.company_id],
          ["Manager", me.manager?.name], ["Hire date", fmtDate(me.hire_date)], ["Type", me.employment_type?.replace("_", " ").replace(/^./, (c) => c.toUpperCase())], ["Email", me.email]]} />
        <p className="mt-4 text-xs text-white/45">Government IDs and bank details on file (masked): {[...Object.entries(me.gov_ids || {}), ...Object.entries(me.bank || {})].map(([k, v]) => `${k.replace("_", " ").replace(/^./, (c) => c.toUpperCase())} ${v}`).join(" · ") || "none"}. Ask HR to change them.</p>
      </Card>
      <Card title="Company assets I hold">
        {me.assets.length ? (
          <ul className="space-y-2 text-sm">{me.assets.map((a) => <li key={a.tag}><span className="text-white">{a.name}</span> <span className="text-xs text-white/50">{a.tag} · {a.serial_no}</span></li>)}</ul>
        ) : <p className="text-sm text-white/50">None.</p>}
      </Card>
      <Card title="Skills">
        {me.skills.length ? (
          <ul className="space-y-1 text-sm">{me.skills.map((s) => <li key={s.skill} className="flex justify-between gap-3"><span>{s.skill}</span><span className={`font-bold ${LEVEL_TONE[s.level]}`}>{s.level}</span></li>)}</ul>
        ) : <p className="text-sm text-white/50">No skills recorded yet.</p>}
      </Card>
      <Card title="Certifications" className="lg:col-span-2">
        {me.certifications.length ? (
          <ul className="space-y-1 text-sm">{me.certifications.map((c) => (
            <li key={c.id} className="flex flex-wrap justify-between gap-2"><span>{c.name} <span className="text-xs text-white/50">{c.issuer}</span></span>
              <span className={c.expires_on && c.expires_on < todayIso() ? "text-red-300" : "text-white/70"}>{c.expires_on ? `expires ${c.expires_on}` : "no expiry"}</span></li>))}
          </ul>
        ) : <p className="text-sm text-white/50">None on file.</p>}
      </Card>
    </div>
  );
}

function Clock() {
  const [month, setMonth] = useState(thisMonth());
  const { data, error, reload } = useApi("/hr/me/attendance", { month });
  const { begin, busy, version } = useClock();
  useEffect(() => { if (version) reload(); }, [version]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <Alert>{error}</Alert>;
  if (!data) return null;
  const t = data.today;
  const clock = begin;
  const s = data.summary;
  return (
    <>
      <section className="card mb-5 flex flex-wrap items-center justify-between gap-5 p-5 sm:p-6" aria-label="Today">
        <div className="min-w-0">
          <p className="text-sm text-white/60">Today, {fmtDay(data.date)}</p>
          <p className="mt-1 text-4xl font-bold tabular-nums tracking-tight">{t?.time_in ? timeOf(t.time_in) : "--:--"}<span className="text-white/30"> to </span>{t?.time_out ? timeOf(t.time_out) : "--:--"}</p>
          <div className="mt-1 flex items-center gap-1.5 text-sm text-white/60">{t ? <><ST v={t.status} />{t.late_minutes ? ` ${t.late_minutes} min late` : ""}{t.hours ? ` · ${t.hours} h` : ""}</> : "Not clocked in yet"}</div>
        </div>
        <div className="flex gap-2">
          {!t?.time_in && t?.status !== "leave" && <Button busy={busy} onClick={() => clock("in")}><LogIn size={16} /> Clock in</Button>}
          {t?.time_in && !t?.time_out && <Button busy={busy} onClick={() => clock("out")}><LogOut size={16} /> Clock out</Button>}
        </div>
      </section>
      <div className="mb-4"><Input label="Month" type="month" className="w-44" value={month} onChange={(e) => setMonth(e.target.value)} /></div>
      <Figures label="This month">
        <Figure label="Days present" value={s.present + s.late} note={`${s.late} late, ${s.late_minutes} min`} />
        <Figure label="Absent" value={s.absent} tone={s.absent ? "red" : undefined} />
        <Figure label="On leave" value={s.leave} tone="blue" />
        <Figure label="Hours worked" value={Math.round(s.hours)} note={s.ot_hours ? `${s.ot_hours} h approved overtime` : undefined} />
      </Figures>
      <DataTable rows={data.items} empty="No time records this month."
        columns={[{ key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "status", label: "Status", render: (r) => <ST v={r.status} /> },
          { key: "in", label: "In", className: "whitespace-nowrap", render: (r) => timeOf(r.time_in) }, { key: "out", label: "Out", className: "whitespace-nowrap", render: (r) => timeOf(r.time_out) },
          { key: "proof", label: "Clock-in place", render: (r) => <ClockProof rec={r} name="You" /> },
          { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.hours || "-" }]} />
    </>
  );
}

function ApprovalLink({ id }) {
  return id ? <Link className="inline-flex items-center text-xs text-jb-soft hover:underline max-sm:min-h-11" to={`/approvals/${id}`}>Approval</Link> : null;
}

function MyLeave() {
  const { data, error, reload } = useApi("/hr/me/leave");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const [f, setF] = useState(null);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return null;
  const file = async () => {
    if (await run("f", () => api.post("/hr/me/leave", f), "Leave filed; your department head will be asked to approve")) { setF(null); reload(); }
  };
  const cancel = async (r) => { if (await run(r.id, () => api.post(`/hr/me/leave/${r.id}/cancel`), "Cancelled")) reload(); };
  return (
    <>
      {confirmUi}
      <PageHeader title="My leave" sub={`Balances for ${new Date().getFullYear()}.`} actions={<Button onClick={() => setF({ type: data.types[0]?.type, start: todayIso(), end: todayIso(), reason: "" })}><Plus size={15} /> File leave</Button>} />
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:p-6 lg:grid-cols-4" aria-label="Leave balances">
        {data.balances.map((b) => (
          <Figure key={b.type} label={b.label} value={b.balance == null ? "-" : b.balance} tone={b.balance === 0 ? "red" : "blue"}
            note={b.entitled == null ? `${b.used} used, no limit` : `of ${b.entitled} · ${b.used} used${b.pending ? `, ${b.pending} pending` : ""}`} />
        ))}
      </section>
      <DataTable rows={data.items} empty="No leave filed yet."
        columns={[
          { key: "type_label", label: "Type" }, { key: "dates", label: "Dates", render: (r) => fmtRange(r.start, r.end) },
          { key: "days", label: "Days", className: "whitespace-nowrap text-right tabular-nums" }, { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className="inline-flex gap-2"><ApprovalLink id={r.approval_id} />
              {r.status === "pending" && <Button variant="ghost" className="px-3 py-2 text-xs max-sm:min-h-11" busy={busy === r.id} onClick={() => ask({ title: "Cancel this request?", text: "Your approver will no longer see it.", action: "Cancel the request" }, () => cancel(r))}>Cancel</Button>}</span>) },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="File leave" busy={busy === "f"} onSubmit={file} submitLabel="File">
          <Select label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} options={data.types.map((t) => ({ value: t.type, label: t.label }))} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="From" type="date" required value={f.start} onChange={(e) => setF({ ...f, start: e.target.value, end: f.end < e.target.value ? e.target.value : f.end })} />
            <Input label="To" type="date" required min={f.start} value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} />
          </div>
          <TextArea label="Reason" rows={2} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}

function MyOvertime() {
  const { data, error, reload } = useApi("/hr/me/overtime");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const [f, setF] = useState(null);
  if (error) return <Alert>{error}</Alert>;
  const file = async () => {
    if (await run("f", () => api.post("/hr/me/overtime", { ...f, hours: Number(f.hours) }), "Overtime filed for approval")) { setF(null); reload(); }
  };
  const cancel = async (r) => { if (await run(r.id, () => api.post(`/hr/me/overtime/${r.id}/cancel`), "Cancelled")) reload(); };
  return (
    <>
      {confirmUi}
      <PageHeader title="My overtime" sub="Approved overtime is paid on the next payroll."
        actions={<Button onClick={() => setF({ date: todayIso(), hours: "2", kind: "regular", reason: "" })}><Plus size={15} /> File overtime</Button>} />
      <DataTable rows={data?.items} empty="No overtime filed yet."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums" }, { key: "kind", label: "Kind", render: (r) => r.kind.replace("_", " ") },
          { key: "reason", label: "Reason", render: (r) => r.reason || "-" }, { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className="inline-flex gap-2"><ApprovalLink id={r.approval_id} />
              {r.status === "pending" && <Button variant="ghost" className="px-3 py-2 text-xs max-sm:min-h-11" busy={busy === r.id} onClick={() => ask({ title: "Cancel this request?", text: "Your approver will no longer see it.", action: "Cancel the request" }, () => cancel(r))}>Cancel</Button>}</span>) },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="File overtime" busy={busy === "f"} onSubmit={file} submitLabel="File">
          <div className="grid gap-3 sm:grid-cols-3">
            <Input label="Date" type="date" required value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
            <Input label="Hours" inputMode="decimal" required value={f.hours} onChange={(e) => setF({ ...f, hours: e.target.value })} />
            <Select label="Kind" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}
              options={[{ value: "regular", label: "Regular day" }, { value: "rest_day", label: "Rest day" }, { value: "holiday", label: "Holiday" }]} />
          </div>
          <TextArea label="Reason" rows={2} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}

function MyPayslips() {
  const { data, error } = useApi("/hr/me/payslips");
  const [open, setOpen] = useState(null);
  if (error) return <Alert>{error}</Alert>;
  const latest = data?.items?.[0];
  return (
    <>
      {latest && (
        <Figures label="Latest payslip">
          <Figure label={`Net pay, ${fmtDay(latest.period)} ${cycleLabel(latest).toLowerCase()}`} value={money(latest.net_minor, latest.currency)} tone="blue" note={`Paid ${fmtDay(latest.paid_on || latest.pay_date)}`} />
          <Figure label="Gross pay" value={money(latest.gross_minor, latest.currency)} />
          <Figure label="Contributions and tax" value={money(latest.employee_contrib_minor + latest.withholding_minor, latest.currency)} />
          <Figure label="Reimbursements and commissions" value={money(latest.reimbursement_minor + latest.commission_minor, latest.currency)} />
        </Figures>
      )}
      <DataTable rows={data?.items} onRowClick={(r) => setOpen(r.id)} empty="No payslips yet. They appear here once a payroll run is approved."
        columns={[
          { key: "period", label: "Period", render: (r) => <>{fmtDay(r.period)}<span className="block text-xs text-white/45">{cycleLabel(r)}</span></> },
          { key: "gross", label: "Gross", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.gross_minor, r.currency) },
          { key: "net", label: "Net", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="font-semibold text-white">{money(r.net_minor, r.currency)}</span> },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
        ]} />
      {open && <PayslipDialog path={`/hr/me/payslips/${open}`} onClose={() => setOpen(null)} />}
    </>
  );
}

function MyRequests() {
  const { data, error, reload } = useApi("/hr/me/requests");
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  if (error) return <Alert>{error}</Alert>;
  const types = Object.entries(data?.types || {}).map(([value, label]) => ({ value, label }));
  const file = async () => { if (await run("f", () => api.post("/hr/me/requests", f), "Request filed")) { setF(null); reload(); } };
  return (
    <>
      <PageHeader title="My requests" sub="Leave, overtime and admin requests, with where each approval stands."
        actions={<Button onClick={() => setF({ type: types[0]?.value || "coe", details: "" })}>New admin request</Button>} />
      <DataTable rows={data?.items} empty="Nothing filed yet."
        columns={[
          { key: "title", label: "Request", render: (r) => <><span className="text-white">{r.title}</span><span className="block text-xs text-white/45">{r.number} · {r.kind.replace("_", " ")}</span></> },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "appr", label: "Approval", render: (r) => r.approval ? (
            <span className="inline-flex flex-wrap items-center gap-2">
              {r.approval.waiting_on && <Badge tone="amber">waiting on {r.approval.waiting_on.replace(/_/g, " ")}</Badge>}
              <Link className="text-xs text-jb-soft hover:underline" to={r.approval.link}>Open</Link>
            </span>) : "-" },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="New admin request" busy={busy === "f"} onSubmit={file} submitLabel="File">
          <Select label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} options={types} />
          <TextArea label="Details" rows={3} required value={f.details} onChange={(e) => setF({ ...f, details: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}

export default function Me() {
  const { data: me, error } = useApi("/hr/me");
  return (
    <>
      <PageHeader title={me ? `My Space · ${me.name}` : "My Space"} plain="My HR" sub={me ? `${me.position || ""} · ${me.department} · ${me.company_id}` : undefined} />
      {error && <div className="mb-4"><Alert kind="info">{error}</Alert></div>}
      <SectionTabs tabs={[
        { to: "/me", label: "Profile", end: true },
        { to: "/me/attendance", label: "Attendance clock" },
        { to: "/me/leave", label: "Leave" },
        { to: "/me/overtime", label: "Overtime" },
        { to: "/me/payslips", label: "Payslips" },
        { to: "/me/requests", label: "Requests" },
        { to: "/me/kpis", label: "My KPIs" },
      ]} />
      <Suspense fallback={null}>
        <Routes>
          <Route index element={me ? <Profile me={me} /> : null} />
          <Route path="attendance" element={<Clock />} />
          <Route path="leave" element={<MyLeave />} />
          <Route path="overtime" element={<MyOvertime />} />
          <Route path="payslips" element={<MyPayslips />} />
          <Route path="requests" element={<MyRequests />} />
          <Route path="kpis" element={<MyKpis />} />
          <Route path="*" element={<Navigate to="/me" replace />} />
        </Routes>
      </Suspense>
    </>
  );
}
