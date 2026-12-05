/** Shared pieces for the HR pages (P5): companies, figures, payslip view and small formatters. */
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { fmtMoney, localToday } from "@/lib/format";
import { Select } from "@/components/ui";
import { Status } from "@/components/biz";
import { cn } from "@/lib/utils";

export const COMPANIES = [
  { value: "JBE-PH", label: "JB Elite Philippines", currency: "PHP" },
  { value: "JBE-TH", label: "JB Elite Thailand", currency: "THB" },
  { value: "JBE-SG", label: "JB Elite Singapore", currency: "SGD" },
  { value: "JBE-US", label: "JB Elite USA", currency: "USD" },
];
export const money = (m, c) => fmtMoney(m, c || "PHP");
export const whole = (m, c) => money(m, c).replace(/\.\d\d$/, "");
// local dates, not toISOString (UTC): in Manila before 08:00 on the 1st, UTC is still last month
export const thisMonth = () => localToday().slice(0, 7);
export const todayIso = () => localToday();
export const lastMonth = () => {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return localToday(d).slice(0, 7);
};
export const timeOf = (iso) => (iso ? new Date(iso).toLocaleTimeString("en-PH", { hour: "2-digit", minute: "2-digit" }) : "-");
export const cycleLabel = (r) => (r.cycle === 1 ? "1st to 15th" : r.cycle === 2 ? "16th to end" : "Monthly");

/** Companies this user can see. */
export function useMyCompanies() {
  const { user } = useAuth();
  const ids = user?.company_ids || [];
  return ids.includes("*") ? COMPANIES : COMPANIES.filter((c) => ids.includes(c.value));
}

export function CompanySelect({ value, onChange, all, className = "w-56", label = "Company" }) {
  const cos = useMyCompanies();
  const opts = [...(all && cos.length > 1 ? [{ value: "", label: "All companies" }] : []), ...cos];
  useEffect(() => {
    if (!all && opts.length && !opts.some((o) => o.value === value)) onChange(opts[0].value);
  }, [opts.length, value, all]); // eslint-disable-line react-hooks/exhaustive-deps
  if (cos.length <= 1 && (all || opts.length <= 1)) return null; // one company: nothing to choose
  return <Select label={label} className={className} value={value} onChange={(e) => onChange(e.target.value)} options={opts} />;
}

export function Figure({ label, value, note, tone }) {
  return (
    <div className="min-w-0">
      <p className={cn("break-words text-xl font-bold tracking-tight tabular-nums sm:text-2xl xl:text-3xl",
        tone === "red" ? "text-red-300" : tone === "blue" ? "text-jb-soft" : "text-white")}>{value}</p>
      <p className="mt-1 text-sm text-white/70">{label}</p>
      {note && <p className="text-xs text-white/45">{note}</p>}
    </div>
  );
}

export function Figures({ children, label }) {
  return <section aria-label={label} className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:p-6 lg:grid-cols-4">{children}</section>;
}

function Lines({ title, lines, cur }) {
  if (!lines.length) return null;
  return (
    <div>
      <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-white/40">{title}</h3>
      {lines.map((ln, i) => (
        <div key={ln.code + i} className="flex items-baseline justify-between gap-4 py-1 text-sm text-white/85">
          <span className="min-w-0 break-words">{ln.label}</span>
          <span className={cn("shrink-0 tabular-nums", ln.amount_minor < 0 && "text-red-300")}>{money(ln.amount_minor, cur)}</span>
        </div>
      ))}
    </div>
  );
}

/** Payslip: earnings, deductions, employer contributions and net pay. */
export function Payslip({ slip }) {
  if (!slip) return null;
  const cur = slip.currency;
  const L = (t) => (slip.lines || []).filter((l) => l.type === t);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <p className="text-lg font-semibold text-white">{slip.employee?.name}</p>
          <p className="text-xs text-white/50">{slip.employee?.employee_no} · {slip.department} · {slip.start} to {slip.end} · paid {slip.paid_on || slip.pay_date}</p>
        </div>
        <Status value={slip.status} />
      </div>
      <div className="rounded-xl bg-white/[0.04] p-4">
        <p className="text-4xl font-bold tracking-tight tabular-nums text-white">{money(slip.net_minor, cur)}</p>
        <p className="mt-1 text-sm text-white/70">Net pay</p>
      </div>
      <Lines title="Earnings" lines={L("earning")} cur={cur} />
      <Lines title="Deductions" lines={L("deduction")} cur={cur} />
      <Lines title="Paid by the company (not deducted)" lines={L("employer")} cur={cur} />
      {slip.attendance && (
        <p className="text-xs text-white/45">
          Attendance in the period: {slip.attendance.present || 0} present, {slip.attendance.late || 0} late ({slip.attendance.late_minutes || 0} min),
          {" "}{slip.attendance.absent || 0} absent, {slip.attendance.leave || 0} on leave{slip.attendance.unpaid_leave_days ? `, ${slip.attendance.unpaid_leave_days} unpaid` : ""}.
        </p>
      )}
    </div>
  );
}

export const LEVEL_TONE = ["text-white/20", "text-white/50", "text-white/70", "text-white", "text-jb-soft", "text-jb"];
