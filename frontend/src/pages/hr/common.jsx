/** Shared pieces for the HR pages (P5): companies, figures, payslip view and small formatters. */
import { fmtMoney, fmtWhole, localToday } from "@/lib/format";
import { Status } from "@/components/biz";
import { cn } from "@/lib/utils";
import { fmtDay } from "../dayText";
import { Figure as BizFigure } from "@/components/biz";
import { useCompanies } from "@/lib/companies";

export const money = (m, c) => fmtMoney(m, c || "PHP");
export const whole = fmtWhole;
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

export { default as CompanySelect } from "@/components/CompanySelect";
export { useMyCompanies } from "@/lib/companies";

/** FIN-26: a company's name ("JB Elite Philippines") for its code, wherever HR pages showed "JBE-PH". */
export function useCompanyName() {
  const all = useCompanies();
  return (id) => all.find((c) => c.value === id)?.label || id || "";
}

/** FIN-24: payroll input kinds in words. */
const INPUT_KIND = { reimbursement: "Reimbursement", commission: "Commission", advance_deduction: "Cash advance deduction", adjustment: "Adjustment" };
export const inputKind = (k) => INPUT_KIND[k] || (k ? k[0].toUpperCase() + k.slice(1).replace(/_/g, " ") : "");

export const Figure = (p) => <BizFigure size="md" {...p} />;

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
          <span className={cn("shrink-0 whitespace-nowrap tabular-nums", ln.amount_minor < 0 && "text-red-300")}>{money(ln.amount_minor, cur)}</span>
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
          <p className="text-xs text-white/50">{slip.employee?.employee_no} · {slip.department} · {fmtDay(slip.start)} to {fmtDay(slip.end)} · paid {fmtDay(slip.paid_on || slip.pay_date)}</p>
        </div>
        <Status value={slip.status} />
      </div>
      <div className="rounded-xl bg-white/[0.04] p-4">
        <p className="break-words text-3xl font-bold tracking-tight tabular-nums text-white sm:text-4xl">{money(slip.net_minor, cur)}</p>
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

/** Who a pending leave or overtime request waits on and for how long. Leave and overtime go to the employee's
 * department head by the authority matrix (HR does not approve them), so this says whose desk it sits on. */
export function WaitingOn({ r }) {
  if (r.status !== "pending" || !r.waiting_on) return <span className="text-white/40">-</span>;
  const who = r.waiting_on === "ceo" ? "President" : r.waiting_on.replace(/_/g, " ").replace(/\b\w/g, (x) => x.toUpperCase());
  const days = r.waiting_since ? Math.max(0, Math.floor((Date.now() - new Date(r.waiting_since).getTime()) / 86400000)) : null;
  return <span className="whitespace-nowrap text-white/80">{who}{days != null && <span className="text-white/50">{days === 0 ? ", today" : `, ${days} ${days === 1 ? "day" : "days"}`}</span>}</span>;
}
