/** Shared pieces for the Expenses pages (P5): roles, claim rows, the AI verdict, the budget check and the approval chain. */
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ChevronRight } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/useApi";
import { fmtMoney, localToday } from "@/lib/format";
import { offlineNote } from "@/lib/offline";
import { Badge } from "@/components/ui";
import { Card, Status, label } from "@/components/biz";
import { cn } from "@/lib/utils";
import { Figure as BizFigure } from "@/components/biz";
import { fmtDay } from "../dayText";
import { useCompanyName } from "../hr/common";
import Timeline from "@/components/ui/motion/Timeline";
import StatusMark from "@/components/ui/motion/StatusMark";
import { SkeletonRows } from "@/components/ui/Skeleton";

export const money = (m, c) => fmtMoney(m, c);
export const today = () => localToday();
export const CURRENCIES = ["PHP", "THB", "SGD", "USD"];

export function useRoles() {
  const { user } = useAuth();
  const roles = user?.role_ids || [];
  const has = (...r) => r.some((x) => roles.includes(x));
  return {
    user, roles, has,
    finance: has("finance_manager", "accountant", "super_admin"),
    seesAll: has("finance_manager", "accountant", "super_admin", "ceo"),
  };
}

export function useCategories() {
  const { data } = useApi("/expenses/categories");
  const items = data?.items || [];
  return { items, label: (k) => items.find((c) => c.key === k)?.label || label(k) };
}

// FIN-21: one wording for "paid with" on the form, the claim and the approval card
const SETTLE = { reimbursement: "Own money, paid back in payroll", advance: "A cash advance", petty_cash: "Petty cash" };
export const settleLabel = (s) => SETTLE[s] || label(s);

/** One claim as a tappable row: merchant and amount on top, number, date and flags below, and "Sent offline, delivered
 * ..." when it was filed offline (P20). Works at 390px. */
export function ClaimRow({ c, showWho }) {
  return (
    <li>
      <Link to={`/expenses/claims/${c.id}`}
        className="flex items-center gap-3 rounded-xl px-3 py-3 transition hover:bg-white/[0.04] focus-visible:bg-white/[0.06] focus-visible:outline-none">
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-3">
            <p className="min-w-0 truncate text-sm font-semibold text-white">{c.merchant || "No merchant"}</p>
            <p className="shrink-0 text-sm font-semibold tabular-nums text-white">{money(c.original?.amount_minor ?? c.amount_minor, c.original?.currency || c.currency)}</p>
          </div>
          <div className="mt-1 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <p className="min-w-0 truncate text-xs text-white/50">{c.number} · {fmtDay(c.date)}{showWho ? ` · ${c.employee?.name}` : ""}{c.waiting_on && c.status === "submitted" ? ` · waiting on ${c.waiting_on === "ceo" ? "President" : label(c.waiting_on).replace(/\b\w/g, (x) => x.toUpperCase())}` : ""}</p>
            <div className="flex flex-wrap justify-end gap-1">
              {c.ai?.status === "unsure" && !c.ai?.verified_by && c.status === "submitted" && <Badge tone="amber">AI unsure</Badge>}
              {c.budget?.over && c.status === "submitted" && <Badge tone="red">over budget</Badge>}
              <Status value={c.status} />
            </div>
          </div>
          {c.offline && <p data-testid="offline-note" className="mt-0.5 text-xs text-white/45">{offlineNote(c)}</p>}
        </div>
        <ChevronRight size={16} className="shrink-0 text-white/30" />
      </Link>
    </li>
  );
}

export function ClaimList({ items, empty, showWho }) {
  if (!items) return <SkeletonRows rows={3} />;
  if (!items.length) return <p className="px-3 py-6 text-sm text-white/50">{empty}</p>;
  return <ul className="-mx-2 divide-y divide-white/[0.05]">{items.map((c) => <ClaimRow key={c.id} c={c} showWho={showWho} />)}</ul>;
}

/** EXP-02: the AI's read of the receipt, with every check it raised. */
export function AiVerdict({ ai, categoryLabel }) {
  if (!ai) return null;
  const verified = ai.verified_by;
  const unsure = ai.status === "unsure" && !verified;
  return (
    <Card title="AI receipt check">
      <div className="flex items-start gap-3">
        {unsure ? <AlertTriangle className="mt-0.5 shrink-0 text-amber-300" size={20} /> : <CheckCircle2 className="mt-0.5 shrink-0 text-emerald-300" size={20} />}
        <div className="min-w-0">
          <p className="font-semibold text-white">
            {verified ? `Checked by ${verified.name}` : unsure ? "Unsure: Finance will check this receipt" : "Looks genuine"}
          </p>
          <p className="text-sm text-white/60">
            Category: {categoryLabel(ai.suggested_category)} · confidence {Math.round((ai.confidence || 0) * 100)}%
          </p>
        </div>
      </div>
      {ai.checks?.length > 0 && (
        <ul className="mt-4 space-y-1.5 text-sm">
          {ai.checks.map((c) => (
            <li key={c.code} className="flex items-start gap-2">
              <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", c.severity === "hard" ? "bg-red-400" : "bg-amber-300")} />
              <span className="text-white/80">{c.message}</span>
            </li>
          ))}
        </ul>
      )}
      {!ai.checks?.length && ai.reasons?.length > 0 && <p className="mt-3 text-sm text-white/60">{ai.reasons.join(" ")}</p>}
    </Card>
  );
}

function BudgetLine({ name, b }) {
  if (!b) return null;
  const pct = b.limit ? Math.min(100, Math.round((b.after / b.limit) * 100)) : 0;
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
        <span className="text-white/80">{name}</span>
        <span className={cn("tabular-nums", b.over ? "font-semibold text-red-300" : "text-white/70")}>
          {b.no_budget ? "No budget set" : `${money(b.after, b.currency)} of ${money(b.limit, b.currency)}`}
        </span>
      </div>
      {!b.no_budget && (
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/10">
          <div className={cn("h-full rounded-full", b.over ? "bg-red-400" : "bg-jb")} style={{ width: `${pct}%` }} />
        </div>
      )}
    </div>
  );
}

/** EXP-04: person, department and business unit, after this claim. */
export function BudgetPanel({ budget }) {
  const coName = useCompanyName();
  if (!budget) return null;
  return (
    <Card title={`Budget check, ${fmtDay(budget.month)}`}
      actions={budget.over ? <Badge tone="red">over budget</Badge> : <Badge tone="green">within budget</Badge>}>
      <div className="space-y-4">
        <BudgetLine name="This person (monthly cap)" b={budget.person} />
        <BudgetLine name={`Department${budget.department?.name ? `: ${budget.department.name}` : ""}`} b={budget.department} />
        <BudgetLine name={`Business unit: ${coName(budget.company?.name)}`} b={budget.company} />
      </div>
      <p className="mt-3 text-xs text-white/40">Account {budget.account}. Amounts include this claim and other claims waiting for approval.</p>
    </Card>
  );
}

/** EXP-05: the approval steps in order, with who decided. */
export function ApprovalChain({ approval }) {
  if (!approval) return null;
  return (
    <Card title="Sign-off">
      {/* a timeline: the rail draws in, each step is a Status Mark (P21 H2): tick, cross, the waiting step's turning arc */}
      <Timeline items={approval.steps.map((s, i) => {
        const current = approval.status === "pending" && i === approval.current;
        const mark = s.status === "approved" ? "done" : s.status === "rejected" ? "failed" : current ? "running" : "pending";
        return {
          key: `${s.role}-${i}`, now: current,
          tone: s.status === "approved" ? "green" : s.status === "rejected" ? "red" : current ? "blue" : "muted",
          mark: <StatusMark status={mark} size={16} label={mark === "done" ? "Approved" : mark === "failed" ? "Rejected" : current ? "Waiting" : "To come"} />,
          content: (
            <div className="min-w-0 text-sm">
              <p className={cn("font-semibold", current ? "text-white" : "text-white/80")}>
                {s.role === "ceo" ? "President" : label(s.role).replace(/\b\w/g, (x) => x.toUpperCase())}
                {s.status === "approved" && <span className="ml-2 text-xs font-normal text-emerald-300">approved</span>}
                {s.status === "rejected" && <span className="ml-2 text-xs font-normal text-red-300">rejected</span>}
                {current && <span className="ml-2 text-xs font-normal text-jb-soft">waiting</span>}
              </p>
              {s.decided_by && <p className="text-xs text-white/50">{s.decided_by.name}{s.comment ? `: ${s.comment}` : ""}</p>}
            </div>
          ),
        };
      })} />
    </Card>
  );
}

/** A large figure with its name underneath. */
export const Figure = ({ name, ...p }) => <BizFigure size="md" label={name} {...p} />;
