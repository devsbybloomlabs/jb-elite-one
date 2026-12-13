/** HR-08 self-service, now the "My work" half of Account (/account/work), for every signed-in user: overview, attendance,
 *  leave, overtime, payslips, expenses, requests and KPIs. Accounts with no employee record (super admin, CEO) get a plain state instead of a dead page. */
import { lazy, Suspense, useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useSearchParams } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import { ChevronLeft, ChevronRight, Clock, FileText, LogIn, LogOut, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, FormDialog, KeyVals, SectionTabs, Status, TextArea, useAction, useConfirm } from "@/components/biz";
import { Figure, Figures, WaitingOn, cycleLabel, money, thisMonth, timeOf, todayIso, useCompanyName } from "@/pages/hr/common";
import { PayslipDialog } from "@/pages/hr/Payroll";
import { ClockFlags, ClockProof, ST } from "@/pages/hr/Attendance";
import { ClaimList, Figure as ExpFigure, money as expMoney } from "@/pages/expenses/common";
import { fmtMinutes, useClock } from "@/lib/clock";
import { companyYear, fmtDate, localToday } from "@/lib/format";
import { offlineNote } from "@/lib/offline";
import { fmtDay, fmtRange } from "@/pages/dayText";
import { loadGate } from "@/components/ui/LoadOrError";
import RouteFallback from "@/components/ui/RouteFallback";

const MyKpis = lazy(() => import("@/pages/kpi/MyKpis"));

const cap = (s) => (s || "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
const ID_LABELS = { tin: "TIN", sss: "SSS", philhealth: "PhilHealth", pagibig: "Pag-IBIG", account_no: "Account number", bank_name: "Bank" };
const idLabel = (k) => ID_LABELS[k] || cap(k);
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** The next working weekday after today: a sensible first guess for leave. */
function nextWorkday() {
  const d = new Date(`${todayIso()}T00:00:00`);
  do { d.setDate(d.getDate() + 1); } while (d.getDay() === 0 || d.getDay() === 6);
  return iso(d);
}

/** Weekdays from a to b, both included. The server counts the real working days (holidays too) when it files. */
function weekdays(a, b) {
  let n = 0;
  const d = new Date(`${a}T00:00:00`);
  const end = new Date(`${b}T00:00:00`);
  if (Number.isNaN(+d) || Number.isNaN(+end)) return 0;
  for (; d <= end && n < 400; d.setDate(d.getDate() + 1)) if (d.getDay() !== 0 && d.getDay() !== 6) n += 1;
  return n;
}

function Dots({ level }) {
  return (
    <span className="inline-flex items-center gap-1" role="img" aria-label={`Level ${level} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => <span key={i} className={`h-1.5 w-1.5 rounded-full ${i <= level ? "bg-jb" : "bg-white/15"}`} />)}
    </span>
  );
}

function ExpiryBadge({ on }) {
  if (!on) return <span className="text-white/50">No expiry</span>;
  const days = Math.round((new Date(`${on}T00:00:00`) - new Date(`${todayIso()}T00:00:00`)) / 86400000);
  if (days < 0) return <Badge tone="red">Expired {fmtDay(on)}</Badge>;
  if (days <= 60) return <Badge tone="amber">Expires {fmtDay(on)}</Badge>;
  return <span className="text-white/60">Expires {fmtDay(on)}</span>;
}

function Empty({ children, action }) {
  return <div className="text-sm text-white/55">{children}{action && <div className="mt-2">{action}</div>}</div>;
}

/** Super admin, CEO and other accounts with no employee record: say why, and what still works. */
function NoRecord({ me }) {
  const { can } = useAuth();
  const links = [
    { to: "/account/work/kpis", label: "My KPIs", text: "Your own figures and targets for the period." },
    { to: "/account/settings", label: "Account settings", text: "Your name, password, theme and notifications." },
    { to: "/home", label: "Home", text: "The feed, your tasks and what your teams posted." },
    can("hr", "edit") && { to: "/hr/employees", label: "Link an employee record", text: "Create or link one in People Hub if you want leave, payslips and attendance here." },
  ].filter(Boolean);
  return (
    <div className="space-y-5">
      <Card title="Your account has no employee record">
        <p className="max-w-prose text-sm text-white/70">
          Leave, overtime, payslips, attendance and requests belong to an employee record, and {me.name || "this account"} does not have one yet.
          Nothing is broken. {can("hr", "edit") ? "You can link one from HR." : "Ask HR to link one if you need these."}
        </p>
      </Card>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {links.map((l) => (
          <Link key={l.to} to={l.to} className="card block p-4 transition-colors active:opacity-70 hover:bg-white/[0.04]">
            <p className="font-semibold text-white">{l.label}</p>
            <p className="mt-1 text-sm text-white/55">{l.text}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}

function Profile({ me }) {
  const { state, minutesIn } = useClock();
  const coName = useCompanyName();
  const ids = [...Object.entries(me.gov_ids || {}), ...Object.entries(me.bank || {})];
  const asks = [["coe", "Certificate of employment"], ["id_replacement", "ID replacement"], ["other", "Update my details"]];
  const clocked = state?.time_in;
  return (
    <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
      <section className="card flex flex-wrap items-center justify-between gap-4 p-5 lg:col-span-3" aria-label="Today">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-jb/15 text-jb-soft"><Clock size={18} /></span>
          <div>
            <p className="font-semibold text-white">
              {!clocked ? "Not clocked in today" : state.time_out ? `Clocked out at ${timeOf(state.time_out)}` : `Clocked in at ${timeOf(state.time_in)}`}
            </p>
            <p className="text-sm text-white/55">
              {clocked && minutesIn != null ? `${fmtMinutes(minutesIn)} ${state.time_out ? "worked today" : "so far"}` : "Clock in from the top bar or the attendance tab."}
            </p>
          </div>
        </div>
        <Link to="/account/work/attendance" className="inline-flex min-h-11 items-center text-sm font-semibold text-jb-soft active:opacity-60 hover:underline">Open attendance</Link>
      </section>
      <Card title="My record" className="lg:col-span-2">
        <KeyVals items={[["Employee number", me.employee_no], ["Position", me.position], ["Department", me.department], ["Company", coName(me.company_id)],
          ["Manager", me.manager?.name], ["Hire date", fmtDate(me.hire_date)], ["Employment type", cap(me.employment_type)], ["Email", me.email]]} />
        <div className="mt-5 border-t border-white/10 pt-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-white/40">Government IDs and bank (masked)</p>
          {ids.length ? (
            <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
              {ids.map(([k, v]) => <div key={k}><dt className="text-white/50">{idLabel(k)}</dt><dd className="tabular-nums text-white">{v}</dd></div>)}
            </dl>
          ) : <p className="mt-1 text-sm text-white/55">Nothing on file.</p>}
          <p className="mt-3 text-xs text-white/45">These are masked here for your safety. HR changes them: use Update my details below.</p>
        </div>
      </Card>
      <Card title="Need something from HR?">
        <ul className="space-y-1">
          {asks.map(([t, label]) => (
            <li key={t}>
              <Link to={`/account/work/requests?new=${t}`} className="flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm text-white/85 active:bg-white/[0.06] hover:bg-white/[0.04]"><FileText size={15} className="text-jb-soft" /> {label}</Link>
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Company assets I hold">
        {me.assets.length ? (
          <ul className="space-y-2 text-sm">{me.assets.map((a) => (
            <li key={a.tag}><span className="text-white">{a.name}</span>
              <span className="block text-xs text-white/50">{[a.category && cap(a.category), a.tag, a.serial_no && `Serial ${a.serial_no}`].filter(Boolean).join(" · ")}</span></li>))}
          </ul>
        ) : <Empty>Nothing assigned to you. Equipment you are given shows up here.</Empty>}
      </Card>
      <Card title="Skills">
        {me.skills.length ? (
          <ul className="space-y-2 text-sm">{me.skills.map((s) => <li key={s.skill} className="flex items-center justify-between gap-3"><span>{s.skill}</span><Dots level={s.level} /></li>)}</ul>
        ) : <Empty>No skills recorded yet. HR adds them as you train.</Empty>}
      </Card>
      <Card title="Training">
        {me.trainings?.length ? (
          <ul className="space-y-2 text-sm">{me.trainings.map((t) => (
            <li key={t.id}><span className="text-white">{t.title}</span>
              <span className="block text-xs text-white/50">{[fmtDay(t.date), t.hours && `${t.hours} h`, t.provider, cap(t.status)].filter(Boolean).join(" · ")}</span></li>))}
          </ul>
        ) : <Empty>No trainings yet.</Empty>}
      </Card>
      <Card title="Certifications" className="lg:col-span-3">
        {me.certifications.length ? (
          <ul className="divide-y divide-white/10 text-sm">{me.certifications.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-2 first:pt-0 last:pb-0">
              <span className="text-white">{c.name}{c.issuer && <span className="ml-2 text-xs text-white/50">{c.issuer}</span>}</span>
              <ExpiryBadge on={c.expires_on} />
            </li>))}
          </ul>
        ) : <Empty>None on file.</Empty>}
      </Card>
    </div>
  );
}

const shiftMonth = (m, by) => {
  const [y, mo] = m.split("-").map(Number);
  const d = new Date(y, mo - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};
const monthName = (m) => fmtDay(m);

function Attendance() {
  const [month, setMonth] = useState(thisMonth());
  const { data, error, loading, reload } = useApi("/hr/me/attendance", { month });
  const { begin, busy, version, state, minutesIn } = useClock();
  useEffect(() => { if (version) reload(); }, [version]); // eslint-disable-line react-hooks/exhaustive-deps
  const gate = loadGate({ data, error, loading, reload });
  if (gate) return gate;
  const s = data.summary;
  const t = state?.has_employee ? state : data.today;
  const timeIn = t?.time_in;
  const timeOut = t?.time_out;
  const status = t?.status;
  const ask = state?.photo_required ? "Your role clocks in with a photo and your location." : "Clocking in adds your location when your browser shares it.";
  return (
    <>
      <section className="card mb-5 flex flex-wrap items-center justify-between gap-5 p-5 sm:p-6" aria-label="Today">
        <div className="min-w-0">
          <p className="text-sm text-white/60">Today, {fmtDay(data.date)}</p>
          <p className="mt-1 text-4xl font-bold tabular-nums tracking-tight">{timeIn ? timeOf(timeIn) : "--:--"}<span className="text-white/30"> to </span>{timeOut ? timeOf(timeOut) : "--:--"}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-sm text-white/60">
            {timeIn ? <>{status && <ST v={status} />}{minutesIn != null && <span>{fmtMinutes(minutesIn)} {timeOut ? "worked" : "so far"}</span>}</> : status === "leave" ? <ST v="leave" /> : "Not clocked in yet"}
          </div>
          {!timeOut && status !== "leave" && <p className="mt-2 text-xs text-white/45">{ask}</p>}
        </div>
        <div className="flex gap-2 max-sm:w-full [&>button]:max-sm:flex-1">
          {!timeIn && status !== "leave" && <Button busy={busy} onClick={() => begin("in")}><LogIn size={16} /> Clock in</Button>}
          {timeIn && !timeOut && <Button busy={busy} onClick={() => begin("out")}><LogOut size={16} /> Clock out</Button>}
          {timeIn && timeOut && <span className="text-sm text-white/55">Done for today. See you tomorrow.</span>}
        </div>
      </section>
      <div className="mb-4 flex items-center gap-1">
        <button type="button" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))} className="grid h-11 w-11 place-items-center rounded-full text-white/70 active:bg-white/[0.08] hover:bg-white/[0.06]"><ChevronLeft size={18} /></button>
        <span className="min-w-32 text-center text-base font-semibold text-white" aria-live="polite">{monthName(month)}</span>
        <button type="button" aria-label="Next month" disabled={month >= thisMonth()} onClick={() => setMonth(shiftMonth(month, 1))} className="grid h-11 w-11 place-items-center rounded-full text-white/70 active:bg-white/[0.08] enabled:hover:bg-white/[0.06] disabled:opacity-30"><ChevronRight size={18} /></button>
        {month !== thisMonth() && <Button variant="ghost" className="ml-1 px-3 py-2 text-xs" onClick={() => setMonth(thisMonth())}>This month</Button>}
      </div>
      <Figures label={monthName(month)}>
        <Figure label="Days present" value={s.present + s.late} note={`${s.late} late${s.late_minutes ? `, ${fmtMinutes(s.late_minutes)}` : ""}`} />
        <Figure label="Absent" value={s.absent} tone={s.absent ? "red" : undefined} />
        <Figure label="On leave" value={s.leave} tone="blue" />
        <Figure label="Hours worked" value={Math.round(s.hours)} note={s.ot_hours ? `${s.ot_hours} h approved overtime` : undefined} />
      </Figures>
      <DataTable rows={data.items} empty={`No time records in ${monthName(month)}.`}
        columns={[{ key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "status", label: "Status", render: (r) => <ST v={r.status} /> },
          { key: "in", label: "In", className: "whitespace-nowrap", render: (r) => <>{timeOf(r.time_in)}{r.clock_in_offline && <span className="block max-w-[11rem] whitespace-normal text-[11px] text-white/45" data-testid="offline-note">{offlineNote(r, "clock_in_offline")}</span>}</> }, { key: "out", label: "Out", className: "whitespace-nowrap", render: (r) => <>{timeOf(r.time_out)}{r.clock_out_offline && <span className="block max-w-[11rem] whitespace-normal text-[11px] text-white/45" data-testid="offline-note">{offlineNote(r, "clock_out_offline")}</span>}</> },
          { key: "proof", label: "Clock-in place", render: (r) => <span className="flex flex-col gap-1.5"><ClockProof rec={r} name="You" /><ClockFlags rec={r} /></span> },
          { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.hours || "-" }]} />
    </>
  );
}

function ApprovalLink({ id }) {
  return id ? <Link className="inline-flex items-center text-xs text-jb-soft hover:underline max-sm:min-h-11" to={`/approvals/${id}`}>Approval trail</Link> : null;
}

function CancelButton({ r, busy, onAsk, approvedUntil }) {
  // P25 (FLOW2-5): approved leave can be cancelled until it starts (`approvedUntil` is its first day)
  const open = r.status === "pending" || (r.status === "approved" && approvedUntil && approvedUntil > localToday());
  if (!open) return null;
  return <Button variant="ghost" className="px-3 py-2 text-xs max-sm:min-h-11" busy={busy === r.id} onClick={() => onAsk(r)}>Cancel</Button>;
}

function MyLeave() {
  const { data, error, loading, reload } = useApi("/hr/me/leave");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const [f, setF] = useState(null);
  // FIN-17: leave in another year (filed now for January) is checked against that year's balance, as the server does
  const fYear = f?.start ? Number(f.start.slice(0, 4)) : null;
  const other = useApi(fYear && data?.year && fYear !== data.year ? "/hr/me/leave" : null, { year: fYear });
  const gate = loadGate({ data, error, loading, reload });
  if (gate) return gate;
  const start = () => {
    const d = nextWorkday();
    const first = data.balances.find((b) => b.balance == null || b.balance > 0) || data.balances[0];
    setF({ type: first?.type || data.types[0]?.type, start: d, end: d, reason: "" });
  };
  const balances = fYear && data.year && fYear !== data.year ? (other.data?.year === fYear ? other.data.balances : []) : data.balances;
  const balYear = fYear && data.year && fYear !== data.year ? ` for ${fYear}` : "";
  const bal = f && balances.find((b) => b.type === f.type);
  const days = f ? weekdays(f.start, f.end) : 0;
  const over = bal && bal.balance != null && days > bal.balance;
  const file = async () => {
    if (await run("f", () => api.post("/hr/me/leave", { ...f, reason: f.reason.trim() || null }), "Leave filed. Your department head will be asked to approve it.")) { setF(null); reload(); }
  };
  const cancel = async (r) => { if (await run(r.id, () => api.post(`/hr/me/leave/${r.id}/cancel`), "Leave request cancelled")) reload(); };
  const askCancel = (r) => ask({ title: r.status === "approved" ? "Cancel this approved leave?" : "Cancel this leave request?",
    text: `${r.type_label}, ${fmtRange(r.start, r.end)}. ${r.status === "approved" ? "The days go back to your balance and count as working days again." : "Your approver will no longer see it and the days go back to your balance."}`,
    action: r.status === "approved" ? "Cancel the leave" : "Cancel the request" }, () => cancel(r));
  return (
    <>
      {confirmUi}
      <PageHeader title="My leave" sub={`Balances for ${data.year || companyYear()}.`} actions={<Button onClick={start}><Plus size={15} /> File leave</Button>} />
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:p-6 lg:grid-cols-4" aria-label="Leave balances">
        {data.balances.map((b) => (
          <Figure key={b.type} label={b.label} value={b.balance == null ? "-" : b.balance} tone={b.balance === 0 ? "red" : "blue"}
            note={b.entitled == null ? `${b.used} used, no limit` : `of ${b.entitled} · ${b.used} used${b.pending ? `, ${b.pending} pending` : ""}`} />
        ))}
      </section>
      <DataTable rows={data.items} empty="No leave filed yet. Tap File leave to ask for time off."
        columns={[
          { key: "type_label", label: "Type" }, { key: "dates", label: "Dates", render: (r) => fmtRange(r.start, r.end) },
          { key: "days", label: "Days", className: "whitespace-nowrap text-right tabular-nums" }, { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "waiting", label: "Waiting on", render: (r) => <WaitingOn r={r} /> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className="inline-flex gap-2"><ApprovalLink id={r.approval_id} /><CancelButton r={r} busy={busy} onAsk={askCancel} approvedUntil={r.start} /></span>) },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="File leave" busy={busy === "f"} onSubmit={file} submitDisabled={!days}
          submitLabel={days ? `File ${days} day${days === 1 ? "" : "s"}` : "File"} description="Your department head approves it. You can cancel it until then.">
          <Select label="Leave type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}
            options={data.types.map((t) => {
              const b = balances.find((x) => x.type === t.type);
              return { value: t.type, label: `${t.label}${b?.balance != null ? ` (${b.balance} left${balYear})` : ""}` };
            })} />
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="From" type="date" required value={f.start} onChange={(e) => setF({ ...f, start: e.target.value, end: f.end < e.target.value ? e.target.value : f.end })} />
            <Input label="To" type="date" required min={f.start} value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} />
          </div>
          <p className={`text-sm ${over ? "text-red-300" : "text-white/60"}`} aria-live="polite">
            {!days ? "Those dates fall on a weekend. Pick a working day." : over ? `That is ${days} working days and you have ${bal.balance} left${balYear}. The server will not accept it.`
              : `About ${days} working day${days === 1 ? "" : "s"}${bal?.balance != null ? `, ${bal.balance - days} left${balYear} afterwards` : ""}. Holidays are taken off when you file.`}
          </p>
          <TextArea label="Reason (optional)" rows={2} value={f.reason} maxLength={500} onChange={(e) => setF({ ...f, reason: e.target.value })} />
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
  const hours = Number(f?.hours);
  const bad = !f || !(hours > 0 && hours <= 16);
  const file = async () => {
    if (await run("f", () => api.post("/hr/me/overtime", { ...f, hours, reason: f.reason.trim() || null }), "Overtime filed for approval")) { setF(null); reload(); }
  };
  const cancel = async (r) => { if (await run(r.id, () => api.post(`/hr/me/overtime/${r.id}/cancel`), "Overtime request cancelled")) reload(); };
  const askCancel = (r) => ask({ title: "Cancel this overtime request?", text: `${r.hours} h on ${fmtDay(r.date)}. Your approver will no longer see it.`, action: "Cancel the request" }, () => cancel(r));
  return (
    <>
      {confirmUi}
      <PageHeader title="My overtime" sub="Approved overtime is paid on the next payroll."
        actions={<Button onClick={() => setF({ date: todayIso(), hours: "2", kind: "regular", reason: "" })}><Plus size={15} /> File overtime</Button>} />
      <DataTable rows={data?.items} loading={!data} empty="No overtime filed yet. Tap File overtime after a long day."
        columns={[
          { key: "date", label: "Date", className: "whitespace-nowrap", render: (r) => fmtDay(r.date) }, { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums" }, { key: "kind", label: "Day", render: (r) => ({ regular: "Regular day", rest_day: "Rest day", holiday: "Holiday" }[r.kind] || cap(r.kind)) },
          { key: "reason", label: "Reason", render: (r) => r.reason || "-" }, { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "waiting", label: "Waiting on", render: (r) => <WaitingOn r={r} /> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className="inline-flex gap-2"><ApprovalLink id={r.approval_id} /><CancelButton r={r} busy={busy} onAsk={askCancel} /></span>) },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="File overtime" busy={busy === "f"} onSubmit={file} submitDisabled={bad}
          submitLabel={bad ? "File" : `File ${hours} h`} description="Your department head approves it. Approved hours go into your next payroll.">
          <div className="grid gap-3 sm:grid-cols-3">
            <Input label="Date" type="date" required value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
            <Input label="Hours" inputMode="decimal" required hint="Up to 16" value={f.hours} onChange={(e) => setF({ ...f, hours: e.target.value })} />
            <Select label="Day type" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}
              options={[{ value: "regular", label: "Regular day" }, { value: "rest_day", label: "Rest day" }, { value: "holiday", label: "Holiday" }]} />
          </div>
          <TextArea label="Reason" rows={2} value={f.reason} maxLength={500} onChange={(e) => setF({ ...f, reason: e.target.value })} />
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
      <DataTable rows={data?.items} loading={!data} onRowClick={(r) => setOpen(r.id)} empty="No payslips yet. They appear here once a payroll run is approved."
        columns={[
          { key: "period", label: "Period", render: (r) => <>{fmtDay(r.period)}<span className="block text-xs text-white/45">{cycleLabel(r)}</span></> },
          { key: "gross", label: "Gross", className: "whitespace-nowrap text-right tabular-nums", render: (r) => money(r.gross_minor, r.currency) },
          { key: "net", label: "Net", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className="font-semibold text-white">{money(r.net_minor, r.currency)}</span> },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "open", label: "", className: "whitespace-nowrap text-right", render: (r) => <Button variant="ghost" className="px-3 py-2 text-xs max-sm:min-h-11" onClick={(e) => { e.stopPropagation(); setOpen(r.id); }}>Open</Button> },
        ]} />
      {open && <PayslipDialog path={`/hr/me/payslips/${open}`} onClose={() => setOpen(null)} />}
    </>
  );
}

const sumOf = (b) => Object.entries(b?.amounts || {}).map(([c, m]) => expMoney(m, c)).join(" + ") || "0";

function MyExpenses() {
  const { data, error } = useApi("/expenses/claims", { scope: "mine", limit: 8 });
  const { data: sum } = useApi("/expenses/summary");
  const { data: adv } = useApi("/expenses/advances", { scope: "mine", limit: 6 });
  const m = sum?.mine || {};
  const waiting = { amounts: {} };
  ["approved", "in_payroll"].forEach((k) => Object.entries(m[k]?.amounts || {}).forEach(([c, v]) => { waiting.amounts[c] = (waiting.amounts[c] || 0) + v; }));
  const open = (adv?.items || []).filter((a) => !["closed", "cancelled", "rejected", "settled"].includes(a.status));
  return (
    <>
      <PageHeader title="My expenses" sub="Claims you filed and cash advances you hold. Approved claims are paid with your next payroll."
        actions={<Link to="/expenses/new" className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-black active:opacity-80 hover:bg-jb-soft"><Plus size={16} /> New claim</Link>} />
      {error && <Alert>{error}</Alert>}
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:grid-cols-4" aria-label="Expense totals">
        <ExpFigure value={m.submitted?.count || 0} name="Waiting for approval" tone={m.submitted?.count ? "amber" : undefined} />
        <ExpFigure value={sumOf(waiting)} name="Approved, to be paid in payroll" />
        <ExpFigure value={m.draft?.count || 0} name="Drafts" />
        <ExpFigure value={open.length} name="Open cash advances" />
      </section>
      <div className="grid gap-5 lg:grid-cols-3 [&>*]:min-w-0">
        <Card title="Recent claims" className="lg:col-span-2" actions={<Link to="/expenses" className="inline-flex min-h-11 items-center text-sm text-jb-soft hover:underline">All claims</Link>}>
          <ClaimList items={data?.items} empty="No claims yet. Tap New claim and photograph a receipt." />
        </Card>
        <Card title="Cash advances" actions={<Link to="/expenses/advances" className="inline-flex min-h-11 items-center text-sm text-jb-soft hover:underline">Open</Link>}>
          {adv?.items?.length ? (
            <ul className="space-y-3 text-sm">{adv.items.map((a) => (
              <li key={a.id}><Link to={`/expenses/advances/${a.id}`} className="flex items-center justify-between gap-3 active:opacity-60">
                <span className="min-w-0"><span className="block truncate text-white">{a.purpose || a.number}</span>
                  <span className="block text-xs text-white/50">{a.number}</span></span><Status value={a.status} /></Link></li>))}
            </ul>
          ) : <Empty action={<Link to="/expenses/advances" className="text-jb-soft hover:underline">Ask for a cash advance</Link>}>No cash advances.</Empty>}
        </Card>
      </div>
    </>
  );
}

function MyRequests() {
  const { data, error, reload } = useApi("/hr/me/requests");
  const [run, busy] = useAction();
  const [confirmUi, ask] = useConfirm();
  const [params, setParams] = useSearchParams();
  const [f, setF] = useState(null);
  const types = Object.entries(data?.types || {}).map(([value, label]) => ({ value, label }));
  const want = params.get("new");
  useEffect(() => { // Profile links here with ?new=<type>: open the form already filled in for that type
    if (!want || !data) return;
    const t = data.types[want] ? want : Object.keys(data.types)[0];
    setF({ type: t, details: PREFILL[t] || "", needed_by: "" });
    setParams({}, { replace: true });
  }, [want, data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <Alert>{error}</Alert>;
  const file = async () => {
    if (await run("f", () => api.post("/hr/me/requests", { type: f.type, details: f.details.trim(), needed_by: f.needed_by || null }), "Request filed. HR will see it in their queue.")) { setF(null); reload(); }
  };
  const path = { leave: "leave", overtime: "overtime", admin_request: "requests" };
  const cancel = async (r) => { if (await run(r.id, () => api.post(`/hr/me/${path[r.kind]}/${r.id}/cancel`), "Request cancelled")) reload(); };
  const askCancel = (r) => ask({ title: "Cancel this request?", text: `${r.title}. Your approver will no longer see it.`, action: "Cancel the request" }, () => cancel(r));
  return (
    <>
      {confirmUi}
      <PageHeader title="My requests" sub="Leave, overtime and admin requests, with where each approval stands."
        actions={<Button onClick={() => setF({ type: types[0]?.value || "coe", details: PREFILL[types[0]?.value] || "", needed_by: "" })}><Plus size={15} /> New admin request</Button>} />
      <DataTable rows={data?.items} loading={!data} empty="Nothing filed yet. Leave, overtime and admin requests all show up here."
        columns={[
          { key: "title", label: "Request", render: (r) => <><span className="text-white">{r.title}</span><span className="block text-xs text-white/45">{r.number} · {cap(r.kind)}</span></> },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "appr", label: "Approval", render: (r) => r.approval ? (
            <span className="inline-flex flex-wrap items-center gap-2">
              {r.approval.waiting_on && <Badge tone="amber">waiting on {r.approval.waiting_on.replace(/_/g, " ")}</Badge>}
              <Link className="inline-flex items-center text-xs text-jb-soft hover:underline max-sm:min-h-11" to={r.approval.link}>Open</Link>
            </span>) : "-" },
          { key: "act", label: "", className: "whitespace-nowrap text-right", render: (r) => <CancelButton r={r} busy={busy} onAsk={askCancel} /> },
        ]} />
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title="New admin request" busy={busy === "f"} onSubmit={file} submitDisabled={f.details.trim().length < 3}
          submitLabel="File request" description="HR handles it and you can follow it here.">
          <Select label="Request type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value, details: !f.details || Object.values(PREFILL).includes(f.details) ? PREFILL[e.target.value] || "" : f.details })} options={types} />
          <TextArea label="Details" rows={3} required maxLength={1000} value={f.details} onChange={(e) => setF({ ...f, details: e.target.value })} />
          <Input label="Needed by (optional)" type="date" min={todayIso()} value={f.needed_by} onChange={(e) => setF({ ...f, needed_by: e.target.value })} />
        </FormDialog>
      )}
    </>
  );
}

const PREFILL = {
  coe: "Certificate of employment. Purpose: ",
  id_replacement: "Replacement ID. Reason (lost, damaged, new photo): ",
  other: "Please update my details: ",
  equipment: "Equipment needed and why: ",
  travel_booking: "Travel: where, when and why: ",
  facilities: "What and where: ",
};

const TABS = [
  { to: "/account/work", label: "Overview", end: true },
  { to: "/account/work/attendance", label: "Attendance" },
  { to: "/account/work/leave", label: "Leave" },
  { to: "/account/work/overtime", label: "Overtime" },
  { to: "/account/work/payslips", label: "Payslips" },
  { to: "/account/work/expenses", label: "Expenses", module: "expenses" },
  { to: "/account/work/requests", label: "Requests" },
  { to: "/account/work/kpis", label: "My KPIs" },
];

export default function Me() {
  const { data: me, error, reload } = useApi("/hr/me");
  const { can } = useAuth();
  const has = me?.has_employee !== false;
  const tabs = TABS.filter((t) => (has || ["/account/work", "/account/work/kpis"].includes(t.to)) && (!t.module || can(t.module)));
  return (
    <>
      {error && (
        <div className="mb-4"><Alert>{error} <button type="button" className="ml-2 font-semibold underline" onClick={reload}>Try again</button></Alert></div>
      )}
      {(me || error) && <SectionTabs tabs={tabs} />}
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route index element={me ? (has ? <Profile me={me} /> : <NoRecord me={me} />) : null} />
          {has && <Route path="attendance" element={<Attendance />} />}
          {has && <Route path="leave" element={<MyLeave />} />}
          {has && <Route path="overtime" element={<MyOvertime />} />}
          {has && <Route path="payslips" element={<MyPayslips />} />}
          {has && can("expenses") && <Route path="expenses" element={<MyExpenses />} />}
          {has && <Route path="requests" element={<MyRequests />} />}
          <Route path="kpis" element={<MyKpis />} />
          {/* a section this person has no record for goes back to My work; an unknown address says so (PLAT-6) */}
          {["attendance", "leave", "overtime", "payslips", "expenses", "requests"].filter((p) => !has || (p === "expenses" && !can("expenses"))).map((p) => (
            <Route key={p} path={p} element={me ? <Navigate to="/account/work" replace /> : null} />
          ))}
          <Route path="*" element={me ? <NotFound /> : null} />
        </Routes>
      </Suspense>
    </>
  );
}
