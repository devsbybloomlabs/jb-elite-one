import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, PageHeader } from "@/components/ui";
import { Card, Status } from "@/components/biz";
import { Figure, money } from "./common";
import { SkeletonRows } from "@/components/ui/Skeleton";

const days = (n) => `${n} day${n === 1 ? "" : "s"}`;

/** EXP-07: every open advance with its balance and the days to the due date and the hard cutoff. */
export default function Liquidation() {
  const { data, error } = useApi("/expenses/liquidation");
  const items = data?.items || [];
  const overdue = items.filter((a) => a.status === "overdue");
  const dueSoon = items.filter((a) => a.status !== "overdue" && a.days_to_due != null && a.days_to_due <= 5);
  const r = data?.rules;
  return (
    <>
      <PageHeader title="Liquidation" sub={r ? `Due at month end, hard cutoff on day ${r.cutoff_day} of the next month. Reminders ${r.reminder_days_before.join(" and ")} days before.${r.deduct_unliquidated ? " Unliquidated balances go to payroll as deductions." : ""}` : ""} />
      <section className="card mb-5 grid grid-cols-2 gap-6 p-5 sm:grid-cols-3">
        <Figure value={items.length} name="Open advances" />
        <Figure value={dueSoon.length} name="Due within 5 days" tone={dueSoon.length ? "amber" : undefined} />
        <Figure value={overdue.length} name="Past the cutoff" tone={overdue.length ? "red" : undefined} />
      </section>
      {error && <Alert>{error}</Alert>}
      <Card title="Open advances">
        {!items.length && (data ? <p className="text-sm text-white/50">No open advances.</p> : <SkeletonRows rows={3} />)}
        <ul className="divide-y divide-white/[0.06]">
          {items.map((a) => (
            <li key={a.id} className="py-3 first:pt-0 last:pb-0">
              <Link to={`/expenses/advances/${a.id}`} className="flex flex-wrap items-center justify-between gap-3 hover:opacity-90">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-white">{a.employee?.name} · {a.number}</p>
                  <p className="truncate text-xs text-white/50">{a.purpose} · {a.company_id}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-semibold tabular-nums text-white">{money(a.totals.outstanding_minor, a.currency)} <span className="text-xs font-normal text-white/50">of {money(a.amount_minor, a.currency)}</span></p>
                  <div className="mt-0.5 flex justify-end gap-1">
                    {a.status === "overdue" ? <Badge tone="red">{days(-a.days_to_cutoff)} past cutoff</Badge>
                      : <Badge tone={a.days_to_due <= 5 ? "amber" : "neutral"}>{a.days_to_due >= 0 ? `due in ${days(a.days_to_due)}` : `cutoff in ${days(a.days_to_cutoff)}`}</Badge>}
                    {a.deduction && <Badge tone="blue">payroll deduction {a.deduction.status}</Badge>}
                    <Status value={a.status} />
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
